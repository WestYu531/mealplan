"""Source-backed gram calculations and a bounded, exhaustive lunch planner.

All arithmetic uses Decimal. Nutrition is a raw/dry input estimate, not an
analysis of the cooked meal. No unit, cooking yield, target or stock is guessed.
"""
import copy
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
import hashlib
import itertools
import json
from pathlib import Path
import re

MACROS = ("energy_kcal", "protein_g", "fat_g", "carbohydrate_g")
MEAT_GROUPS = {"poultry", "chicken", "pork", "beef", "lamb", "duck", "fish", "shrimp"}
FACTORS = ("0.75", "1", "1.25", "1.5")


def number(value):
    if isinstance(value, bool) or value is None:
        raise ValueError("数量必须是有限数字，不能用缺失值或布尔值。")
    try:
        result = Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError) as exc:
        raise ValueError("数量或营养目标不是有效数字。") from exc
    if not result.is_finite():
        raise ValueError("不支持 NaN 或无穷数量。")
    return result


def text_number(value):
    return format(value.normalize(), "f") if value else "0"


DISPLAY_STEP = Decimal("0.01")


def display_number(value):
    """Round a stored number to two decimal places (half up) for display only.

    Stored plans and calculations keep full Decimal precision; only text shown to
    the user or written to Markdown exports goes through here. Non-numeric values
    are returned unchanged as text.
    """
    if isinstance(value, bool) or value is None:
        return str(value)
    try:
        result = Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError):
        return str(value)
    if not result.is_finite():
        return str(value)
    rounded = result.quantize(DISPLAY_STEP, rounding=ROUND_HALF_UP)
    return format(rounded + 0, "f")  # "+ 0" turns -0.00 into 0.00


def display_amounts(mapping):
    """Copy a {name: number} mapping with every value rounded for display."""
    return {key: display_number(value) for key, value in mapping.items()}


GRAM_FIELDS = ("required_g", "available_g", "from_stock_g", "purchase_g", "remaining_g")


def display_row(row):
    """Copy an ingredient-balance row with its gram fields rounded for display."""
    return {key: display_number(value) if key in GRAM_FIELDS else value for key, value in row.items()}


def catalog_digest(catalog):
    payload = {key: value for key, value in catalog.items() if key != "catalog_sha256"}
    return hashlib.sha256(json.dumps(payload, ensure_ascii=False, sort_keys=True).encode()).hexdigest()


def validate_catalog(catalog):
    if catalog.get("schema_version") != "quantified-1" or catalog.get("catalog_sha256") != catalog_digest(catalog):
        raise ValueError("可计算食谱库的版本或校验值不一致，请重新构建。")
    foods = catalog["foods"]
    if not foods:
        raise ValueError("食材库为空。")
    names = {}
    for identifier, food in foods.items():
        if food["state"] not in ["raw", "dry", "as_sold"] or food["fdc_id"] <= 0:
            raise ValueError("食材状态或来源编号不明确。")
        for macro in MACROS:
            if number(food["per_100g"][macro]) < 0:
                raise ValueError("来源营养值不能为负。")
        for name in [identifier, food["label"], *food.get("aliases", [])]:
            key = name.strip().casefold()
            if key in names and names[key] != identifier:
                raise ValueError("食材别名存在歧义。")
            names[key] = identifier
    seen = set()
    for recipe in catalog["recipes"]:
        if recipe["id"] in seen or not recipe["title"] or not recipe["steps"] or not recipe["ingredients"]:
            raise ValueError("食谱编号重复或内容不完整。")
        seen.add(recipe["id"])
        if number(recipe["base_servings"]) <= 0:
            raise ValueError("食谱基础份数必须大于零。")
        for identifier, grams in recipe["ingredients"].items():
            if identifier not in foods or number(grams) <= 0:
                raise ValueError("食谱含未知食材或无效克数。")
    if "lunch_composition" in catalog:
        from .complete_lunch import validate_composition
        validate_composition(catalog)
    return catalog


def load_active_catalog(root, plan=None):
    """New requests use Western; saved plans retain their original catalog."""
    root = Path(root)
    from .planning_repository import available, load_runtime_catalog, runtime, bind
    if plan is None and available(root):
        return load_runtime_catalog(root)
    candidates = [root / "data/verified/western_catalog.json", root / "data/verified/quantified_catalog.json"]
    if plan is not None:
        digest = plan.get("catalog_sha256", "")
        if not isinstance(digest, str) or not re.fullmatch(r"[0-9a-f]{64}", digest):
            raise ValueError("Invalid saved catalog checksum.")
        candidates.insert(0, root / "data/verified/catalog-archive" / (digest + ".json"))
    for path in candidates:
        if not path.exists():
            continue
        try:
            catalog = json.loads(path.read_text(encoding="utf-8"))
        except ValueError:
            if plan is not None:
                continue  # Another release's broken file cannot invalidate this saved plan.
            raise
        if not isinstance(catalog, dict) or 'catalog_sha256' not in catalog:
            if plan is not None:
                continue
            raise ValueError("Invalid recipe catalog object.")
        if plan is None or plan.get("catalog_sha256") == catalog["catalog_sha256"]:
            validated=validate_catalog(catalog)
            return bind(validated,root) if runtime(validated) else validated
    raise ValueError("No matching recipe catalog. Build the Western catalog, or retain the original catalog for saved plans.")


def load_catalog(path):
    return validate_catalog(json.loads(Path(path).read_text(encoding="utf-8")))


def food_id(name, catalog):
    key = str(name).strip().casefold()
    for identifier, food in catalog["foods"].items():
        if key in [str(item).strip().casefold() for item in [identifier, food["label"], *food.get("aliases", [])]]:
            return identifier
    raise ValueError(f"尚未核对这个具体食材：{name}。请使用食材目录中的生/干食材，不能把熟饭或整只带骨鸡腿直接换算。")


def grams(quantity, unit):
    multipliers = {"g": Decimal(1), "克": Decimal(1), "kg": Decimal(1000), "千克": Decimal(1000), "公斤": Decimal(1000)}
    factor = multipliers.get(str(unit).strip().casefold())
    if factor is None:
        raise ValueError("目前仅支持 g、kg、克、千克；个、杯、汤匙、毫升没有可靠换算，不能猜成克。")
    amount = number(quantity) * factor
    if amount < 0:
        raise ValueError("库存数量不能为负。")
    return amount


def parse_inventory_lines(text, catalog):
    entries = []
    for line in text.splitlines():
        if not line.strip():
            continue
        match = re.fullmatch(r"(.+?)\s*([0-9]+(?:\.[0-9]+)?)\s*(kg|g|千克|公斤|克)", line.strip(), re.IGNORECASE)
        if not match:
            raise ValueError("库存请每行填写“食材名称 数量 单位”，例如“鸡胸肉 500 g”；不支持按个数猜重量。")
        entries.append({"ingredient": food_id(match.group(1), catalog), "quantity": match.group(2), "unit": match.group(3)})
    return entries


def validate_request(request, catalog):
    if not isinstance(request, dict) or set(request) - {"days", "inventory", "targets", "require_meat", "excluded", "allow_portion_adjustment", "protein_groups", "side_recipe_id", "required_ingredients", "complete_lunch", "staple_component_id", "prefer_simple"}:
        raise ValueError("包含未知规划条件，不能静默忽略。")
    days = request.get("days", 3)
    if type(days) is not int or not 1 <= days <= 3:
        raise ValueError("本轮数量规划支持 1–3 天、每天一人午餐。")
    for key in ["require_meat", "allow_portion_adjustment"]:
        if type(request.get(key, False)) is not bool:
            raise ValueError("筛选条件必须为明确布尔值。")
    inventory = {}
    if not isinstance(request.get("inventory", []), list):
        raise ValueError("库存必须是食材数量列表。")
    for item in request.get("inventory", []):
        if not isinstance(item, dict) or set(item) != {"ingredient", "quantity", "unit"}:
            raise ValueError("每条库存必须明确包含食材、数量和单位，不能附带未支持的生熟换算。")
        identifier = food_id(item["ingredient"], catalog)
        inventory[identifier] = inventory.get(identifier, Decimal(0)) + grams(item["quantity"], item["unit"])
    targets = {}
    if not isinstance(request.get("targets", {}), dict):
        raise ValueError("每餐营养目标必须是明确的上下限对象。")
    for macro, bounds in request.get("targets", {}).items():
        if macro not in MACROS or not isinstance(bounds, dict) or not bounds or set(bounds) - {"min", "max"}:
            raise ValueError("只支持明确的每餐能量、蛋白质、脂肪、碳水上下限。")
        clean = {key: number(value) for key, value in bounds.items()}
        if any(value < 0 for value in clean.values()) or clean.get("min", Decimal(0)) > clean.get("max", Decimal("Infinity")):
            raise ValueError("营养上下限必须非负，且下限不能大于上限。")
        targets[macro] = {key: text_number(value) for key, value in clean.items()}
    excluded = request.get("excluded", [])
    if not isinstance(excluded, list):
        raise ValueError("排除食材必须是列表。")
    normalized = {"days": days, "inventory": [{"ingredient": identifier, "quantity": text_number(amount), "unit": "g"}
                  for identifier, amount in sorted(inventory.items())], "targets": targets,
                  "require_meat": request.get("require_meat", False), "excluded": sorted({food_id(x, catalog) for x in excluded}),
                  "allow_portion_adjustment": request.get("allow_portion_adjustment", False)}
    if 'prefer_simple' in request:
        if type(request['prefer_simple']) is not bool:
            raise ValueError('Simplicity must be an explicit boolean preference.')
        normalized['prefer_simple']=request['prefer_simple']
    if "protein_groups" in request:
        groups = request["protein_groups"]
        allowed = {r.get("group") for r in catalog["recipes"] if r.get("role") == "protein_dish"}
        if catalog.get("catalog_family")=="source_runtime_en_v1":allowed |= MEAT_GROUPS | {"egg","legume"}
        if not isinstance(groups, list) or any(not isinstance(g, str) or g not in allowed for g in groups):
            raise ValueError("Select protein groups available in this catalog.")
        normalized["protein_groups"] = sorted(set(groups))
    if "side_recipe_id" in request:
        side = request["side_recipe_id"]
        if side is not None and (not isinstance(side, str) or not any(r["id"] == side and r.get("role") == "vegetable_side" for r in catalog["recipes"])):
            raise ValueError("Select a vegetable side from this catalog.")
        normalized["side_recipe_id"] = side
    if 'required_ingredients' in request:
        required = request['required_ingredients']
        if not isinstance(required,list) or len(required)>20 or any(not isinstance(k,str) for k in required):
            raise ValueError('Required ingredients must be a bounded food-name list.')
        normalized['required_ingredients'] = sorted({food_id(k,catalog) for k in required})
    if "complete_lunch" in request:
        if type(request['complete_lunch']) is not bool or request['complete_lunch'] and 'lunch_composition' not in catalog:
            raise ValueError('Complete lunches require a composition-enabled catalog.')
        normalized['complete_lunch'] = request['complete_lunch']
    if 'staple_component_id' in request:
        staple=request['staple_component_id']
        if not normalized.get('complete_lunch') or staple is not None and (not isinstance(staple,str) or not any(c['id']==staple for c in catalog['lunch_composition']['staples'])):
            raise ValueError('Select a supported staple in complete-lunch mode.')
        normalized['staple_component_id']=staple
    return normalized


def scale_recipe(recipe, portion_factor, catalog):
    factor = number(portion_factor)
    if factor <= 0:
        raise ValueError("份量倍率必须大于零。")
    per_person = factor / number(recipe["base_servings"])
    quantities = {identifier: number(value) * per_person for identifier, value in recipe["ingredients"].items()}
    nutrition = {macro: sum((amount * number(catalog["foods"][identifier]["per_100g"][macro]) / 100
                            for identifier, amount in quantities.items()), Decimal(0)) for macro in MACROS}
    result = {"recipe_id": recipe["id"], "title": recipe["title"], "portion_factor": text_number(factor),
            "ingredients_g": {key: text_number(value) for key, value in quantities.items()},
            "nutrition": {key: text_number(value) for key, value in nutrition.items()},
            "steps": recipe["steps"][:], "contains_meat": any(catalog["foods"][key]["group"] in MEAT_GROUPS for key in quantities)}
    if recipe.get("source_dataset"):
        result["steps"]=["Use the scaled ingredient table for this project portion. Original source methods below refer to the original batch; times and yields are not scaled.",*result["steps"]]
    if catalog.get("language") == "en":
        from .western_catalog import scale_english_steps
        if not recipe.get("source_dataset"):result["steps"] = scale_english_steps(result["steps"], per_person)
        result["components"] = [{"recipe_id": recipe["id"], "title": recipe["title"], "role": recipe["role"],
                                 "reference": copy.deepcopy(recipe["reference"]), "adaptation_notes": recipe["adaptation_notes"][:]}]
        result["declared_allergens"] = recipe["declared_allergens"][:]
        if recipe.get("source_dataset"):
            result["components"][0]["source_normalization"]={k:copy.deepcopy(recipe.get(k)) for k in ["source_dataset","source_annotation_sha256","source_original_servings","runtime_portion_basis","runtime_reference_changes","source_batch_nutrients","original_ingredients"]}
    return result


def compose_meal(recipe, portion_factor, catalog, request):
    if request.get('complete_lunch'):
        from .complete_lunch import meal_options
        meal=next(meal_options(recipe,portion_factor,catalog,request),None)
        if meal is None: raise ValueError('No complete lunch matches this main and portion.')
        return meal
    meal = scale_recipe(recipe, portion_factor, catalog)
    side_id = request.get("side_recipe_id")
    if side_id:
        side = next(r for r in catalog["recipes"] if r["id"] == side_id)
        extra = scale_recipe(side, portion_factor, catalog)
        meal["title"] += " + " + extra["title"]
        for key, value in extra["ingredients_g"].items():
            meal["ingredients_g"][key] = text_number(number(meal["ingredients_g"].get(key, 0)) + number(value))
        for key in MACROS:
            meal["nutrition"][key] = text_number(number(meal["nutrition"][key]) + number(extra["nutrition"][key]))
        meal["steps"] += ["Vegetable side: " + extra["title"], *extra["steps"]]
        meal["components"] += extra["components"]
        meal["declared_allergens"] = sorted(set(meal["declared_allergens"]) | set(extra["declared_allergens"]))
    return meal


def meets_targets(meal, targets):
    return all(("min" not in bounds or number(meal["nutrition"][macro]) >= number(bounds["min"]))
               and ("max" not in bounds or number(meal["nutrition"][macro]) <= number(bounds["max"]))
               for macro, bounds in targets.items())


def variants(catalog, request):
    output = {}
    for recipe in catalog["recipes"]:
        from .source_quality import planning_source_check
        if not planning_source_check(recipe,request,catalog):
            continue
        if catalog.get("supports_dish_roles") and recipe.get("role") != "protein_dish":
            continue
        if request.get("protein_groups") and recipe.get("group") not in request["protein_groups"]:
            continue
        if set(recipe["ingredients"]) & set(request["excluded"]):
            continue
        for factor in FACTORS if request["allow_portion_adjustment"] else ("1",):
            if request.get('complete_lunch'):
                from .complete_lunch import meal_options
                output.setdefault(recipe['id'],[]).extend(meal_options(recipe,factor,catalog,request))
                if not output[recipe['id']]: output.pop(recipe['id'])
                continue
            meal = compose_meal(recipe, factor, catalog, request)
            if ((not request["require_meat"] or meal["contains_meat"]) and meets_targets(meal, request["targets"])
                    and not set(meal["ingredients_g"]) & set(request["excluded"])):
                output.setdefault(recipe["id"], []).append(meal)
    return output


def summarize(meals, request, catalog):
    inventory = {item["ingredient"]: number(item["quantity"]) for item in request["inventory"]}
    required, days = {}, {}
    for meal in meals:
        for identifier, value in meal["ingredients_g"].items():
            required[identifier] = required.get(identifier, Decimal(0)) + number(value)
            days.setdefault(identifier, []).append(meal["day"])
    balance = []
    for identifier in sorted(set(required) | set(inventory)):
        need, have = required.get(identifier, Decimal(0)), inventory.get(identifier, Decimal(0))
        balance.append({"ingredient": identifier, "label": catalog["foods"][identifier]["label"],
                        "required_g": text_number(need), "available_g": text_number(have),
                        "from_stock_g": text_number(min(need, have)), "purchase_g": text_number(max(need-have, Decimal(0))),
                        "remaining_g": text_number(max(have-need, Decimal(0))), "needed_on_days": days.get(identifier, [])})
    nutrition = {macro: text_number(sum((number(meal["nutrition"][macro]) for meal in meals), Decimal(0))) for macro in MACROS}
    return {"ingredient_balance": balance, "shopping_list": [item for item in balance if number(item["purchase_g"]) > 0],
            "remaining_inventory": [item for item in balance if number(item["remaining_g"]) > 0], "total_nutrition": nutrition}


def make_plan(meals, request, catalog):
    result = {"schema_version": "quantified-plan-1", "status": "estimated", "catalog_sha256": catalog["catalog_sha256"],
              "request": copy.deepcopy(request), "meals": copy.deepcopy(meals),
              "review_status": catalog["review_status"], "calculation_basis": catalog["calculation_basis"],
              "safety_source": catalog["safety_source"], "inventory_effect": "reservation_only_not_physical_stock_deduction"}
    if catalog.get("runtime_repository"):
        from .source_quality import VERSION, planning_source_check
        by_id={r['id']:r for r in catalog['recipes']}
        if any(not planning_source_check(by_id[m['recipe_id']],request,catalog) for m in meals):
            raise ValueError('Selected source recipe fails the quality/exclusion checks; saved menu is retained.')
        result['source_quality_policy']=VERSION
        result["source_dataset_sha256"]=catalog["runtime_repository"]["dataset_sha256"]
        result["candidate_search"]=copy.deepcopy(catalog.get("runtime_candidate_search"))
    result.update(summarize(result["meals"], request, catalog))
    # Allocate the original stock once, chronologically; purchases fill shortages.
    remaining = {item["ingredient"]: number(item["quantity"]) for item in request["inventory"]}
    for meal in sorted(result["meals"], key=lambda item: item["day"]):
        allocations = []
        for identifier, value in meal["ingredients_g"].items():
            need, have = number(value), remaining.get(identifier, Decimal(0))
            used = min(need, have)
            remaining[identifier] = have-used
            allocations.append({"ingredient": identifier, "from_stock_g": text_number(used), "purchase_g": text_number(need-used)})
        meal["allocation"] = allocations
    return result


def plan_quantified(catalog, request):
    # Candidate retrieval is transactional: a failed replan must leave the
    # displayed/saved plan's catalog snapshot usable in the same UI run.
    before=copy.deepcopy(catalog) if catalog.get('runtime_repository') else None
    try:
        result=_plan_quantified(catalog,request)
        if result.get('status')=='estimated': validate_plan(result,catalog)
    except Exception:
        if before is not None:catalog.clear();catalog.update(before)
        raise
    if before is not None and result.get('status')!='estimated':
        catalog.clear();catalog.update(before)
    return result


def _plan_quantified(catalog, request):
    validate_catalog(catalog)
    request = validate_request(request, catalog)
    from .planning_repository import prepare_candidates
    prepare_candidates(catalog,request)
    groups = variants(catalog, request)
    if request.get('complete_lunch'):
        from .complete_lunch import select_menu
        outcome=select_menu(groups,request,catalog)
        if catalog.get("runtime_repository") and outcome.get("status")=="infeasible":
            outcome.update(status="search_limited",message="No menu was found in the bounded candidate pool from the 100,000-recipe source library. Conditions were not relaxed; this is not proof that the full library has no solution.")
        return outcome
    if len(groups) < request["days"]:
        message = ("Not enough distinct main dishes satisfy your filters and combined main/side nutrient targets. No constraints were relaxed."
                   if catalog.get("language") == "en" else "当前食谱及允许份量范围内，符合所有条件的不同食谱不足；没有放宽目标或排除条件。")
        return {"status": "search_limited" if catalog.get("runtime_repository") else "infeasible", "message": message+ (" The candidate pool is bounded; the full repository may contain other solutions." if catalog.get("runtime_repository") else ""),
                "eligible_recipes": len(groups), "requested_days": request["days"]}
    inventory = {item["ingredient"]: number(item["quantity"]) for item in request["inventory"]}
    from .inventory_priority import inventory_priority
    stock_priority=inventory_priority(catalog,request['inventory']) if catalog.get('language')=='en' else lambda need: ()
    best, best_key = None, None
    # Portion distance is the first objective. Larger distances cannot improve
    # the result, regardless of shopping cost. Prune them exactly, before the
    # combinatorial search (34 mains x 4 factors otherwise gives ~380k options).
    distances = {key: min(abs(number(m["portion_factor"])-1) for m in values) for key, values in groups.items()}
    minimum_distance = sum(sorted(distances.values())[:request["days"]], Decimal(0))
    groups = {key: [m for m in values if abs(number(m["portion_factor"])-1) == distances[key]] for key, values in groups.items()}
    for chosen_ids in itertools.combinations(sorted(groups), request["days"]):
        if not request.get("required_ingredients") and sum((distances[key] for key in chosen_ids), Decimal(0)) != minimum_distance:
            continue
        for chosen in itertools.product(*(groups[key] for key in chosen_ids)):
            need = {}
            for meal in chosen:
                for key, value in meal["ingredients_g"].items():
                    need[key] = need.get(key, Decimal(0))+number(value)
            if not set(request.get('required_ingredients',[])) <= set(need):
                continue
            shortages = [max(value-inventory.get(key, Decimal(0)), Decimal(0)) for key, value in need.items()]
            distance = sum((abs(number(meal["portion_factor"])-1) for meal in chosen), Decimal(0))
            # Prefer a base portion, then existing stock in the English planner,
            # then purchase types/mass. Mass is NOT price or dietary adequacy.
            from .meal_preferences import menu_preference_score
            score = (distance, *stock_priority(need), *menu_preference_score(chosen,request), sum(value > 0 for value in shortages), sum(shortages), chosen_ids,
                     tuple(meal["portion_factor"] for meal in chosen))
            if best_key is None or score < best_key:
                best_key, best = score, chosen
    if best is None:
        return {'status':'search_limited' if catalog.get('runtime_repository') else 'infeasible','message':'No menu was found in the searched candidates under the current filters, targets and day count. No constraints were relaxed.'}
    meals = [{**copy.deepcopy(meal), "day": day} for day, meal in enumerate(best, 1)]
    return with_inventory_feedback(make_plan(meals, request, catalog), catalog)


def replace_quantified(catalog, plan, day, *, protein_groups=None, required_ingredients=None, prefer_simple=None):
    before=copy.deepcopy(catalog)
    try:
        result=_replace_quantified(catalog,plan,day,protein_groups=protein_groups,required_ingredients=required_ingredients,prefer_simple=prefer_simple)
        if result.get('status')=='replaced': validate_plan(result['plan'],catalog)
        return result
    except Exception:
        catalog.clear();catalog.update(before)
        raise


def _replace_quantified(catalog, plan, day, *, protein_groups=None, required_ingredients=None, prefer_simple=None):
    validate_catalog(catalog)
    validate_plan(plan, catalog)
    if plan.get("schema_version") != "quantified-plan-1" or plan.get("catalog_sha256") != catalog["catalog_sha256"]:
        raise ValueError("计划与当前营养数据版本不一致，请重新规划，不能混算。")
    if type(day) is not int or day not in [meal["day"] for meal in plan["meals"]]:
        raise ValueError("请选择计划中已有的日期。")
    request = validate_request(plan["request"], catalog)
    from .planning_repository import prepare_candidates
    allowed_groups = {r.get('group') for r in catalog['recipes']}
    if catalog.get('catalog_family')=='source_runtime_en_v1':allowed_groups |= MEAT_GROUPS | {'egg','legume'}
    if protein_groups is not None and (not isinstance(protein_groups,list) or any(g not in allowed_groups for g in protein_groups)):
        raise ValueError('Unknown replacement protein group.')
    required_ingredients = {food_id(k,catalog) for k in (required_ingredients or [])}
    original_catalog=copy.deepcopy(catalog)
    candidate_request=copy.deepcopy(request)
    if prefer_simple is not None:
        if type(prefer_simple) is not bool:raise ValueError('Invalid replacement style')
        candidate_request['prefer_simple']=prefer_simple
    if protein_groups is not None:candidate_request["protein_groups"]=protein_groups
    candidate_request["required_ingredients"]=list(dict.fromkeys([*request.get("required_ingredients",[]),*(required_ingredients or [])]))
    banned = {meal["recipe_id"] for meal in plan["meals"]}
    for change in plan.get("history", []):
        banned.update([change["old_recipe_id"], change["new_recipe_id"]])
    # Exclude used mains BEFORE retrieval limits, then retain the current menu
    # snapshot. Repeated swaps must get fresh candidates for every stocked protein.
    prepare_candidates(catalog,candidate_request,plan,exclude_ids=banned)
    groups = variants(catalog, request)
    from .inventory_priority import inventory_priority,stocked_main_coverage
    stock_priority=inventory_priority(catalog,request["inventory"])
    coverage=stocked_main_coverage(catalog,request["inventory"])
    old = next(meal for meal in plan["meals"] if meal["day"] == day)
    recipe_groups = {r['id']:r.get('group') for r in catalog['recipes']}
    candidates = []
    for identifier, choices in groups.items():
        if protein_groups and recipe_groups[identifier] not in protein_groups:
            continue
        if identifier in banned:
            continue
        for choice in choices:
            if not required_ingredients <= set(choice['ingredients_g']):
                continue
            meals = [{**copy.deepcopy(choice), "day": day} if meal["day"] == day else copy.deepcopy(meal) for meal in plan["meals"]]
            if not set(request.get('required_ingredients',[])) <= {key for m in meals for key in m['ingredients_g']}:
                continue
            revised = make_plan(meals, request, catalog)
            from .meal_preferences import menu_preference_score
            from .inventory_priority import inventory_priority
            stock_score=()
            if catalog.get('language')=='en':
                need={}
                for m in revised['meals']:
                    for k,v in m['ingredients_g'].items():need[k]=need.get(k,Decimal(0))+number(v)
                stock_score=(*coverage(revised['meals']),*stock_priority(need))
            score = (abs(number(choice["portion_factor"])-1), *stock_score, *menu_preference_score([choice],candidate_request), len(revised["shopping_list"]),
                     sum((number(item["purchase_g"]) for item in revised["shopping_list"]), Decimal(0)), identifier)
            candidates.append((score, revised))
    if not candidates:
        catalog.clear();catalog.update(original_catalog)
        message = ("No unused main dish satisfies the current conditions. Your plan is retained."
                   if catalog.get("language") == "en" else "当前条件下没有未用过的替代食谱，原计划保留。")
        return {"status": "no_alternative", "plan": copy.deepcopy(plan), "message": message}
    updated = min(candidates, key=lambda item: item[0])[1]
    new = next(meal for meal in updated["meals"] if meal["day"] == day)
    before = {item["ingredient"]: item["purchase_g"] for item in plan["shopping_list"]}
    after = {item["ingredient"]: item["purchase_g"] for item in updated["shopping_list"]}
    change = {"day": day, "old_recipe_id": old["recipe_id"], "old_title": old["title"], "new_recipe_id": new["recipe_id"], "new_title": new["title"],
              "purchase_delta_g": {key: text_number(number(after.get(key, 0))-number(before.get(key, 0))) for key in sorted(set(before)|set(after))
                                   if number(after.get(key, 0)) != number(before.get(key, 0))}}
    updated["history"] = [*copy.deepcopy(plan.get("history", [])), change]
    return {"status": "replaced", "plan": with_inventory_feedback(updated,catalog), "change": change}


def validate_plan(plan, catalog):
    if (not isinstance(plan, dict) or plan.get("status") != "estimated"
            or plan.get("schema_version") != "quantified-plan-1" or plan.get("catalog_sha256") != catalog["catalog_sha256"]):
        raise ValueError("计划与当前营养数据版本不一致，请重新规划。")
    if catalog.get("runtime_repository") and plan.get("source_dataset_sha256")!=catalog["runtime_repository"]["dataset_sha256"]:
        raise ValueError("Saved plan source-dataset version differs.")
    request = validate_request(plan["request"], catalog)
    meals = plan["meals"]
    if (len(meals) != request["days"] or sorted(meal["day"] for meal in meals) != list(range(1, request["days"]+1))
            or len({meal["recipe_id"] for meal in meals}) != len(meals)):
        raise ValueError("计划日期或食谱重复/缺失。")
    recipes = {recipe["id"]: recipe for recipe in catalog["recipes"]}
    for meal in meals:
        if meal["recipe_id"] not in recipes or meal["portion_factor"] not in (FACTORS if request["allow_portion_adjustment"] else ("1",)):
            raise ValueError("计划含未知食谱或不允许的份量。")
        recipe = recipes[meal["recipe_id"]]
        # Older saved snapshots keep their historical contract. Newly generated
        # source plans carry an explicit quality-policy marker and are checked
        # independently of candidate retrieval before display/save.
        if plan.get('source_quality_policy'):
            from .source_quality import VERSION, HISTORICAL_POLICIES, planning_source_check
            policy=plan['source_quality_policy']
            if policy not in HISTORICAL_POLICIES|{VERSION} or policy==VERSION and not planning_source_check(recipe,request,catalog):
                raise ValueError('Selected source recipe fails the versioned quality/exclusion checks.')
        if (catalog.get("supports_dish_roles") and recipe.get("role") != "protein_dish"
                or request.get("protein_groups") and recipe.get("group") not in request["protein_groups"]):
            raise ValueError("Saved plan contains a side as its main or violates the selected protein groups.")
        if request.get('complete_lunch'):
            from .complete_lunch import compose_complete
            expected=compose_complete(recipe,meal['portion_factor'],catalog,request,meal.get('component_selection',{}))
        else:
            expected = compose_meal(recipe, meal["portion_factor"], catalog, request)
        if any(meal.get(key) != value for key, value in expected.items()):
            raise ValueError("计划中的食材、营养或步骤已与来源不一致。")
        if (not meets_targets(meal, request["targets"]) or set(meal["ingredients_g"]) & set(request["excluded"])
                or request["require_meat"] and not meal["contains_meat"]):
            raise ValueError("保存计划违反了已确认条件。")
    if not set(request.get('required_ingredients',[])) <= {key for meal in meals for key in meal['ingredients_g']}:
        raise ValueError('Saved plan omits an ingredient required by the user.')
    if 'inventory_feedback' in plan and plan['inventory_feedback'] != inventory_feedback(plan,catalog):
        raise ValueError('Saved ingredient-use feedback is inconsistent.')
    expected = make_plan(meals, request, catalog)
    for key in ["ingredient_balance", "shopping_list", "remaining_inventory", "total_nutrition", "meals"]:
        if expected[key] != plan[key]:
            raise ValueError("保存计划的库存分配或汇总不一致。")
    return plan


def render_quantified(plan, catalog):
    if plan["status"] != "estimated":
        return plan["message"]
    if catalog.get("language") == "en":
        from .western_catalog import render_western_plan
        return render_western_plan(plan, catalog)
    lines = ["# 三天内午餐：份量与营养计算原型", "", "本项目自编配方；未完成厨房实测或营养师审核。营养为生/干投入估算，不是熟食实测值。",
             "购买量是可食部分需求克数，不是带皮带骨毛重或包装购买规格；库存仅做计划预留。", ""]
    for meal in plan["meals"]:
        lines += [f"## 第 {meal['day']} 天：{meal['title']}", "", f"基础份量倍率：{display_number(meal['portion_factor'])}；每餐营养估算：" +
                  "，".join(f"{key}={display_number(value)}" for key, value in meal["nutrition"].items()), ""]
        lines += [f"- {catalog['foods'][key]['label']}：{display_number(value)} g" for key, value in meal["ingredients_g"].items()]
        lines += [""] + [f"{i}. {step}" for i, step in enumerate(meal["steps"], 1)] + [""]
    lines += ["## 采购与库存", "", "| 食材 | 所需g | 已有g | 使用库存g | 待补g | 剩余g |", "| --- | --- | --- | --- | --- | --- |"]
    for item in plan["ingredient_balance"]:
        lines.append("| " + " | ".join([item["label"], *[display_number(item[key]) for key in GRAM_FIELDS]]) + " |")
    lines += ["", "## 数据来源", "", catalog["source"]["documentation"], ""]
    for key in sorted({identifier for meal in plan["meals"] for identifier in meal["ingredients_g"]}):
        food = catalog["foods"][key]
        lines.append(f"- {food['label']}：FDC {food['fdc_id']}，{food['source_description']}；{food['source_url']}")
    lines += ["", "安全温度来源：" + catalog["safety_source"], "", "用量和宏量营养计算不代表临床饮食建议，也不保证微量营养均衡；五天备餐、储存、熟重换算和自然语言数量抽取尚未实现。", ""]
    return "\n".join(lines)


def inventory_feedback(plan,catalog):
    choices = variants(catalog,validate_request(plan['request'],catalog))
    eligible = [meal for values in choices.values() for meal in values]
    feedback=[]
    for item in plan['request']['inventory']:
        key=item['ingredient']
        days=[m['day'] for m in plan['meals'] if key in m['ingredients_g']]
        all_count=sum(key in r['ingredients'] for r in catalog['recipes'])
        if catalog.get('runtime_repository'):
            from .planning_repository import open_db,db_root
            with open_db(db_root(catalog)) as connection:
                all_count=connection.execute('SELECT COUNT(*) FROM ingredients WHERE food_id=?',(key,)).fetchone()[0]+sum(key in r['ingredients'] for r in catalog['recipes'] if r['role']=='vegetable_side')
        if plan['request'].get('complete_lunch'):
            all_count += sum(key in r['ingredients_g'] for r in catalog['lunch_composition']['staples'])
        eligible_count=len({m['recipe_id'] for m in eligible if key in m['ingredients_g']})
        reason = ('zero_stock' if number(item['quantity'])==0 else 'used' if days else
                  'no_catalog_recipe' if not all_count else 'filtered_out' if not eligible_count else 'not_selected')
        feedback.append({'ingredient':key,'available_g':item['quantity'],'scheduled_days':days,
                         'catalog_recipe_count':all_count,'eligible_main_count':eligible_count,
                         'required_by_user':key in plan['request'].get('required_ingredients',[]),'reason':reason,**({'eligible_count_scope':'bounded_request_candidates'} if catalog.get('runtime_repository') else {})})
    return feedback


def with_inventory_feedback(plan,catalog):
    if catalog.get('language')=='en':
        plan['inventory_feedback']=inventory_feedback(plan,catalog)
    return plan
