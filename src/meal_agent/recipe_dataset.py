"""Reproducible project-adapted recipe fixtures with source-backed macro math.

This dataset is for functional testing. Authored grams and methods are never
represented as recovered source quantities or kitchen-validated formulations.
"""
from collections import Counter
import copy
from decimal import Decimal, InvalidOperation
import hashlib
import json
import re

from .source_standardization import nutrient_profile

QUOTA = {"chicken": 6, "pork": 6, "beef": 6, "lamb": 3, "duck": 3,
         "fish": 6, "shrimp": 4, "vegetable": 6}
MACROS = ("energy_kcal", "protein_g", "fat_g", "carbohydrate_g")
QUANTITY_ORIGIN = "project_authored_test_formulation_not_recovered_source_amounts"
SAFETY_URL = "https://www.foodsafety.gov/food-safety-charts/safe-minimum-internal-temperatures"


def numeric(value, positive=False):
    if value is None or isinstance(value, bool):
        raise ValueError("Missing or boolean quantity")
    try:
        result = Decimal(str(value))
    except InvalidOperation as exc:
        raise ValueError("Invalid numeric value") from exc
    if not result.is_finite() or result < 0 or (positive and result == 0):
        raise ValueError("Quantity must be finite and nonnegative/positive")
    return result


def text(value):
    return format(value.normalize(), "f") if value else "0"


def content_digest(value):
    payload = {k: v for k, v in value.items() if k != "dataset_sha256"}
    return hashlib.sha256(json.dumps(payload, ensure_ascii=False, sort_keys=True).encode()).hexdigest()


def calculate_nutrition(ingredients, foods, servings=1):
    portions = numeric(servings, positive=True)
    total = {key: Decimal(0) for key in MACROS}
    for key, grams in ingredients.items():
        if key not in foods:
            raise ValueError("Unknown ingredient: " + key)
        amount = numeric(grams, positive=True)
        for macro in MACROS:
            total[macro] += amount * numeric(foods[key]["per_100g"][macro]) / 100
    return {key: text(value / portions) for key, value in total.items()}


def safety_for(recipe, foods):
    group = recipe["group"]
    if group == "vegetable":
        return {"source_url": SAFETY_URL, "project_target_celsius": None,
                "instruction": "清洗蔬菜；凉拌菜使用清洁器具，其他配菜按步骤加热。"}
    if group == "shrimp":
        return {"source_url": SAFETY_URL, "project_target_celsius": None,
                "instruction": "虾肉加热至珠白且不透明；不能仅按计时推断已熟。"}
    if group == "fish":
        return {"source_url": SAFETY_URL, "official_minimum_celsius": 63,
                "project_target_celsius": 63,
                "instruction": "用食物温度计确认鱼肉中心至少63°C；微波烹饪需翻动或转向并检查多个位置。"}
    if group in ("chicken", "duck"):
        return {"source_url": SAFETY_URL, "official_minimum_celsius": 74,
                "project_target_celsius": 74,
                "instruction": "用食物温度计确认禽肉中心至少74°C。"}
    ground = bool(set(recipe["ingredients_g"]) & {"pork_ground", "beef_ground", "lamb_ground"})
    return {"source_url": SAFETY_URL, "official_minimum_celsius": 71 if ground else 63,
            "official_rest_minutes": 0 if ground else 3, "project_target_celsius": 74,
            "instruction": "本测试版本统一将肉类中心加热到至少74°C；这是项目采用的较高终点，不是把官方整块肉63°C加静置3分钟的最低要求改写成74°C。"}


def build_method(recipe, foods, safety):
    """Author simple methods for the explicitly declared fixture ingredients."""
    ids = list(recipe["ingredients_g"])
    protein = [k for k in ids if foods[k]["group"] == recipe["group"] and recipe["group"] != "vegetable"]
    vegetables = [k for k in ids if foods[k]["group"] == "vegetable"]
    fats = [k for k in ids if foods[k]["group"] == "oil"]
    other = [k for k in ids if k not in protein + vegetables + fats]
    names = lambda keys: "、".join(foods[k]["label"] for k in keys) or "无"
    steps = [{"text": "按配料表逐项称量；肉、鱼、虾和蔬菜均使用指定可食生重，生熟器具分开。配方克数为项目测试指定值。", "ingredient_ids": ids}]
    technique = recipe["technique"]
    water = recipe["process_water_g"]
    sauce = "按配料表将其余已称量材料（" + names(other) + "）备好；不额外加入未列出的油或调味料。"
    if technique == "cold_toss":
        steps += [{"text": "黄瓜流水洗净、去不可食部分后拍碎切块，蒜切末；所有配料按表称重。", "ingredient_ids": ids},
                  {"text": "将表中全部配料拌匀后食用；计算假设料汁全部食用，实际剩余料汁未另行扣除。", "ingredient_ids": ids}]
    elif technique == "steam_vegetable":
        steps.append({"text": "南瓜去皮去籽后称取表中重量，切块放入蒸盘；蒸锅另备水并防止烧干，蒸至熟软。蒸锅用水不计采购或熟食产量。", "ingredient_ids": vegetables})
    elif technique in ("poach_and_toss", "poach_and_dip"):
        steps += [{"text": "将" + names(protein) + "单独放入清洁锅中，加过程水烹熟；水不足以覆盖时另补饮用水，补水不用于推算熟重。" + safety["instruction"], "ingredient_ids": protein},
                  {"text": "其余材料分别洗净、切好；" + sauce, "ingredient_ids": vegetables + other + fats},
                  {"text": "鸡肉熟后用清洁器具撕丝，与其余配料拌匀；虾仁版本则与已称量蘸汁一同食用。食材及蘸汁按表全部计入营养估算。", "ingredient_ids": ids}]
    elif technique == "steam":
        steps += [{"text": "将主食材切小块或使用已指定肉末，和表中调料拌匀；蛋液或米粉版本拌入" + water + "g饮用水。蒸锅另备水并避免烧干。", "ingredient_ids": ids},
                  {"text": "放入蒸盘蒸制；不依赖固定时长判断熟度。" + safety["instruction"] + "收集盘中可食汁液一同食用。", "ingredient_ids": ids}]
    elif technique == "microwave":
        steps += [{"text": "鱼肉和切小块的蔬菜、调味料、表中全部油及" + water + "g饮用水放入微波适用的带透气盖容器；容器不得密封。", "ingredient_ids": ids},
                  {"text": "分段微波加热，过程中翻动蔬菜并转动鱼肉位置。" + safety["instruction"] + "盘中可食汁液随菜食用。", "ingredient_ids": ids}]
    elif technique == "roast":
        steps += [{"text": "烤箱预热至180°C；将主食材与蔬菜放入烤盘，拌入表中全部油和调味料。" + sauce, "ingredient_ids": ids},
                  {"text": "烤制过程中检查中心温度，不以来源原配方的时间推断本改编版已熟。" + safety["instruction"] + "盘中可食汁液一同食用。", "ingredient_ids": ids}]
    else:
        steps.append({"text": "蔬菜切成易熟小块，主食材切片或切小块；土豆、胡萝卜等较硬蔬菜先加热至接近熟透。" + sauce, "ingredient_ids": vegetables + other})
        if recipe["group"] == "vegetable":
            steps.append({"text": "锅中加入表中全部油，炒香蒜后加入蔬菜与剩余配料，必要时加入表中过程水并加热至熟；不额外加油。", "ingredient_ids": ids})
        else:
            action = "焖煮至食材熟软" if technique == "braise" else "煎制并翻动至熟" if technique in ("sear", "sear_sauce") else "翻炒至熟"
            steps.append({"text": "锅中加入表中全部油或黄油，加入主食材和蔬菜；再加入剩余调味料及" + water + "g过程水，" + action + "。" + safety["instruction"], "ingredient_ids": ids})
            if technique == "egg_simmer":
                steps.append({"text": "蛋液也需完全凝固，不采用来源半熟蛋版本；淀粉和表中水调匀后加入并充分加热。", "ingredient_ids": [k for k in ["egg", "cornstarch"] if k in ids]})
        steps.append({"text": "全部列入配方的食材和可食汁液作为一份菜食用；若有油、酱汁或食材剩余，实际摄入会与输入估算不同。", "ingredient_ids": ids})
    return steps


def compile_dataset(spec, food_specs, source_specs, references, snapshots):
    if spec.get("quota") != QUOTA or len(spec["recipes"]) != 40:
        raise ValueError("The agreed 40-recipe quotas must be preserved")
    sources = {s["key"]: s for s in source_specs["sources"]}
    foods = {}
    for key, entry in food_specs.items():
        source = references[(entry["source"], entry["fdc_id"])]
        if source["description"] != entry["expected_description"]:
            raise ValueError("USDA food identity changed: " + key)
        profile = nutrient_profile(source)
        if profile["missing_macros"]:
            raise ValueError("Source macros missing, negative or incompatible: " + key)
        foods[key] = {**entry, **profile, "source_description": source["description"],
                      "source_url": f"https://fdc.nal.usda.gov/food-details/{entry['fdc_id']}/nutrients",
                      "publication_date": source.get("publicationDate")}
    output, seen, formulations = [], set(), set()
    for original in spec["recipes"]:
        recipe = copy.deepcopy(original)
        if recipe["id"] in seen or recipe["quantity_origin"] != QUANTITY_ORIGIN or not recipe["adaptation_notes"]:
            raise ValueError("Duplicate ID or undisclosed adaptation")
        seen.add(recipe["id"])
        if recipe["group"] not in QUOTA or recipe["base_servings"] != 1:
            raise ValueError("Unknown group or unconfirmed serving count")
        if not recipe["ingredients_g"]:
            raise ValueError("Empty formulation")
        for key, amount in recipe["ingredients_g"].items():
            if key not in foods or numeric(amount, positive=True) > 2000:
                raise ValueError("Unknown food or out-of-range fixture amount")
        numeric(recipe["process_water_g"])
        formulation = json.dumps(recipe["ingredients_g"], sort_keys=True)
        if formulation in formulations:
            raise ValueError("Same formulation duplicated under different titles")
        formulations.add(formulation)
        groups = {foods[k]["group"] for k in recipe["ingredients_g"]}
        if recipe["group"] == "vegetable":
            if groups & {"chicken", "pork", "beef", "lamb", "duck", "fish", "shrimp", "egg"} or recipe["role"] != "vegetable_side":
                raise ValueError("Vegetable side contains an undeclared animal ingredient")
        elif recipe["group"] not in groups or recipe["role"] != "protein_dish":
            raise ValueError("Recipe does not contain its declared main protein")
        source = sources[recipe["reference_key"]]
        raw = snapshots[recipe["reference_key"]]
        if hashlib.sha256(raw.encode()).hexdigest() != source["sha256"]:
            raise ValueError("Reference snapshot hash differs from frozen manifest")
        recipe["reference"] = {k: source[k] for k in ("key", "url", "raw_url", "commit", "sha256", "local_file")}
        recipe["reference"]["license"] = source.get("license", source_specs["license"])
        for field in ("title", "attribution", "history_url", "license_url", "upstream_record", "snapshot_date"):
            if field in source:
                recipe["reference"][field] = source[field]
        recipe["nutrition_per_base_serving"] = calculate_nutrition(recipe["ingredients_g"], foods)
        recipe["edible_input_mass_g_excluding_process_water"] = text(sum((numeric(x) for x in recipe["ingredients_g"].values()), Decimal(0)))
        recipe["declared_allergens"] = sorted({a for k in recipe["ingredients_g"] for a in foods[k]["declared_allergens"]})
        recipe["allergen_review"] = "ingredient_declarations_only_not_cross_contact_certification"
        recipe["safety"] = safety_for(recipe, foods)
        if spec.get("language") == "en":
            from .western_recipe_data import english_steps_and_safety
            recipe["steps"], recipe["safety"] = english_steps_and_safety(recipe, foods, recipe["safety"])
        else:
            recipe["steps"] = build_method(recipe, foods, recipe["safety"])
        recipe["is_complete_lunch"] = False
        recipe["pairing_requirement"] = "protein_and_staple" if recipe["role"] == "vegetable_side" else "staple_and_vegetables_as_needed"
        recipe["review_status"] = "source_identity_units_and_arithmetic_checked; kitchen_and_dietitian_review_pending"
        recipe["use_status"] = "functional_testing_only"
        recipe["cooking_duration_minutes"] = None
        output.append(recipe)
    if dict(Counter(r["group"] for r in output)) != QUOTA:
        raise ValueError("Category quota mismatch")
    fish = Counter(k for r in output if r["group"] == "fish" for k in r["ingredients_g"] if foods[k]["group"] == "fish")
    if fish != {"salmon": 3, "cod": 3}:
        raise ValueError("Fish fixtures must include three salmon and three cod dishes")
    if set(foods) != {k for r in output for k in r["ingredients_g"]}:
        raise ValueError("Unused or missing curated food identity")
    result = {"schema_version": "mealplan-test-recipes-1", "dataset_id": spec["dataset_id"],
              "purpose": spec["purpose"], "quota": QUOTA,
              "quantity_policy": spec["quantity_policy"], "review_status": spec["review_status"],
              "nutrition_basis": "sum of selected USDA per-100g profiles times raw/dry/as-sold edible input grams; all listed oil and sauce included; no cooking yield, retention or discard adjustment",
              "source_recipe_nutrition_used": False, "held_out_model_accuracy_benchmark": False,
              "production_catalog_replaced": False, "foods": foods, "recipes": output}
    if spec.get("language") == "en":
        result.update(language="en", cuisine_focus=spec["cuisine_focus"], recipe_content_license=spec["recipe_content_license"],
                      recipe_license_url=spec["recipe_license_url"], upstream_snapshot=source_specs["source"])
        if re.search(r"[\u3400-\u9fff]", json.dumps(result, ensure_ascii=False)):
            raise ValueError("English release contains untranslated CJK text")
    result["dataset_sha256"] = content_digest(result)
    return result


def inventory_balance(dataset, selections, inventory):
    """Test-only gram accounting; no solver, unit inference or physical mutation."""
    foods = dataset["foods"]
    recipes = {r["id"]: r for r in dataset["recipes"]}
    required = {}
    for selection in selections:
        recipe = recipes[selection["recipe_id"]]
        factor = numeric(selection["servings"], positive=True) / numeric(recipe["base_servings"], positive=True)
        for key, value in recipe["ingredients_g"].items():
            required[key] = required.get(key, Decimal(0)) + numeric(value) * factor
    stock = {}
    for key, value in inventory.items():
        if key not in foods:
            raise ValueError("Unknown inventory identity")
        stock[key] = numeric(value)
    return [{"ingredient": key, "required_g": text(required.get(key, Decimal(0))),
             "available_g": text(stock.get(key, Decimal(0))),
             "from_stock_g": text(min(required.get(key, Decimal(0)), stock.get(key, Decimal(0)))),
             "purchase_g": text(max(required.get(key, Decimal(0)) - stock.get(key, Decimal(0)), Decimal(0))),
             "remaining_g": text(max(stock.get(key, Decimal(0)) - required.get(key, Decimal(0)), Decimal(0)))}
            for key in sorted(set(required) | set(stock))]
