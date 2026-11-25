"""Deterministic draft menus and ingredient-type shopping lists.

Source portions are never scaled and quantities are never inferred.
"""
import copy
import math

from .data_prep import normalized_text
from .retrieval import canonical, search
from .menu_quality import (POLICY_VERSION, dish_family, non_meal_reason, preference_key,
                           substantive_types, possible_unlisted_ingredients,
                           exceeds_time_evidence, instruction_time_floor)


def validate_request(days, max_minutes):
    if isinstance(days, bool) or not isinstance(days, int) or not 1 <= days <= 7:
        raise ValueError("days must be an integer between 1 and 7")
    if max_minutes is not None and (not math.isfinite(max_minutes) or max_minutes <= 0):
        raise ValueError("max_minutes must be a finite positive number")


def ingredient_types(record, aliases):
    return {canonical(x, aliases) for x in record["ingredient_names"] if normalized_text(x)}


def make_meal(record, day, inventory, aliases, preferred=None):
    available = set(inventory)
    types = ingredient_types(record, aliases)
    names = {}
    for name in record["ingredient_names"]:
        key = canonical(name, aliases)
        if key:
            names.setdefault(key, name)
    meal = copy.deepcopy(record)
    meal.update(day=day, meal="lunch", target_people=1,
                matched_ingredients=[name for key, name in names.items() if key in available],
                missing_ingredients=[name for key, name in names.items() if key not in available],
                matched_type_count=len(types & available), missing_type_count=len(types - available),
                unused_query_ingredients=[name for name in inventory if name not in types],
                portions_scaled=False, dish_family=dish_family(record),
                possible_unlisted_ingredients=possible_unlisted_ingredients(record),
                instruction_time_floor=instruction_time_floor(record))
    if preferred is not None:
        meal["matched_preferred_ingredients"] = [name for key, name in names.items() if key in set(preferred)]
    return meal


def summarize_meals(meals, inventory, aliases):
    """Recompute shopping and coverage from raw ingredient lists, not old annotations."""
    shopping, covered = {}, set()
    available = set(inventory)
    for meal in sorted(meals, key=lambda meal: meal["day"]):
        covered |= ingredient_types(meal, aliases) & available
        names = {}
        for name in meal["ingredient_names"]:
            key = canonical(name, aliases)
            if key and key not in available:
                names.setdefault(key, name)
        for key, name in names.items():
            item = shopping.setdefault(key, {"ingredient": key, "source_names": [],
                                             "needed_on_days": [], "recipe_ids": [],
                                             "quantity": None, "unit": None})
            if name not in item["source_names"]:
                item["source_names"].append(name)
            item["needed_on_days"].append(meal["day"])
            item["recipe_ids"].append(meal["recipe_id"])
    return {
        "shopping_list": [shopping[key] for key in sorted(shopping)],
        "used_inventory_ingredients": [x for x in inventory if x in covered],
        "unused_inventory_ingredients": [x for x in inventory if x not in covered],
    }


def assemble_plan(candidates, ingredients, aliases, days=3, max_minutes=None):
    """Select from a finite retrieved pool; return shortages instead of repeats.

    Soft preferences balance coverage, shopping effort and dish similarity.
    Explicit side/condiment titles and pantry-only matches are excluded.
    """
    validate_request(days, max_minutes)
    inventory = list(dict.fromkeys(canonical(x, aliases) for x in ingredients if normalized_text(x)))
    if not inventory or len(inventory) > 50:
        raise ValueError("Provide between 1 and 50 ingredients")
    available = set(inventory)
    meaningful_inventory = substantive_types(available)
    eligible = []
    seen_ids = set()
    for record in candidates:
        if record["recipe_id"] in seen_ids:
            continue
        seen_ids.add(record["recipe_id"])
        types = ingredient_types(record, aliases)
        minutes = record["total_minutes"]
        if not types & meaningful_inventory or non_meal_reason(record):
            continue
        if max_minutes is not None and (minutes is None or minutes > max_minutes):
            continue
        if exceeds_time_evidence(record, max_minutes):
            continue
        eligible.append((record, types))

    meals = []
    selected_titles, selected_sets = set(), set()
    while len(meals) < days:
        options = [(record, types) for record, types in eligible
                   if normalized_text(record["title"]) not in selected_titles
                   and frozenset(types) not in selected_sets]
        if not options:
            break

        record, types = min(options, key=lambda item: preference_key(item[0], inventory, meals, aliases))
        meal = make_meal(record, len(meals) + 1, inventory, aliases)
        meals.append(meal)
        selected_titles.add(normalized_text(record["title"]))
        selected_sets.add(frozenset(types))

    complete = len(meals) == days
    return {
        "schema_version": "1.0", "status": "draft" if complete else "insufficient_candidates",
        "requested_days": days, "planned_days": len(meals), "unfilled_days": list(range(len(meals)+1, days+1)),
        "target_people": 1, "meal_type": "lunch", "inventory_ingredients": inventory,
        "max_minutes": max_minutes, "candidate_pool_size": len(candidates),
        "eligible_candidate_count": len(eligible), "meals": meals,
        "selection_policy": POLICY_VERSION,
        **summarize_meals(meals, inventory, aliases),
        "inventory_quantities_checked": False, "nutrition_checked": False,
        "warnings": [
            "这是候选菜单草案；食谱可能只是配菜，尚未核验为完整午餐或营养均衡。",
            "仅按食材种类匹配，不检查库存量；购物清单列种类，不包含购买克数。",
            "规划对象为一人，但做法与份数保持来源原文，尚未缩放为单人份。",
            "来源食材表可能漏项，步骤可能另含配料；来源总时间可能漏算等待时间。",
            "中文只支持显式别名词表；尚未核验忌口、过敏、储存或集中备餐适宜性。",
            "菜单来自有限的检索候选；相同标题或完全相同食材组合不重复安排，但仍可能有相似菜。",
        ] + ([] if meaningful_inventory else ["目前只有调料或基础烹饪用品，请补充至少一种主要食材后再规划。"])
          + ([] if complete else ["候选不足以填满所有天数；请增加食材、放宽时间或扩大后续检索范围。未自动重复菜谱或放宽条件。"]),
    }


def plan_lunches(connection, ingredients, aliases, days=3, max_minutes=None):
    validate_request(days, max_minutes)
    retrieved = search(connection, ingredients, aliases, limit=50, max_minutes=max_minutes)
    # Keep broad-query matches while giving every substantive stock type a
    # retrieval opportunity; a newly added food cannot be crowded out by top-50.
    candidates={r['recipe_id']:r for r in retrieved['results']}
    coverage={}
    for ingredient in sorted(substantive_types(set(retrieved['query_ingredients']))):
        individual=search(connection,[ingredient],aliases,limit=10,max_minutes=max_minutes)
        coverage[ingredient]=len(individual['results'])
        for record in individual['results']: candidates.setdefault(record['recipe_id'],record)
    plan = assemble_plan(list(candidates.values()), retrieved["query_ingredients"], aliases, days, max_minutes)
    plan['retrieval_strategy']='broad-plus-per-ingredient-1'
    plan['ingredient_candidate_coverage']=coverage
    plan["unrecognized_ingredients"] = retrieved["unrecognized_ingredients"]
    plan["retrieval_limit"] = 50
    return plan


def preference_coverage(meals, preferred, aliases):
    used = set().union(*(ingredient_types(meal, aliases) for meal in meals))
    return {"used_preferred_ingredients": [name for name in preferred if name in used],
            "unused_preferred_ingredients": [name for name in preferred if name not in used]}


def plan_preferred_lunches(connection, preferred, aliases, days=3, max_minutes=None, inventory=None):
    """Use desired food as retrieval seeds without claiming any is owned."""
    plan = plan_lunches(connection, preferred, aliases, days, max_minutes)
    preferred = plan["inventory_ingredients"][:]
    owned = list(dict.fromkeys(canonical(x, aliases) for x in inventory)) if inventory is not None else []
    plan.update(planning_mode="preference", inventory_status="unconfirmed" if inventory is None else "confirmed",
                preferred_ingredients=preferred, inventory_ingredients=owned)
    plan["meals"] = [make_meal(meal, meal["day"], owned, aliases, preferred=preferred) for meal in plan["meals"]]
    plan.update(summarize_meals(plan["meals"], owned, aliases))
    plan.update(preference_coverage(plan["meals"], preferred, aliases))
    plan["warnings"].append("这是按想吃的食材推荐，库存尚未确认；清单列出全部所需种类供核对，不代表全部都要购买。" if inventory is None
                            else "这是按想吃的食材推荐，并沿用已确认的库存种类；仍未核对库存数量。")
    return plan


def render_plan(plan):
    """Readable Markdown, retaining original source instructions."""
    lines = [f"# {plan['requested_days']} 天午餐候选计划", "",
             f"已安排 {plan['planned_days']}/{plan['requested_days']} 天；对象：1 人；份量尚未缩放。",
             "", "已有食材：" + (", ".join(plan["inventory_ingredients"]) or "尚未确认")]
    preference_mode = plan.get("planning_mode") == "preference"
    unconfirmed = preference_mode and plan.get("inventory_status") == "unconfirmed"
    if preference_mode:
        lines.append("想吃的食材：" + ", ".join(plan["preferred_ingredients"]))
    if plan["max_minutes"] is not None:
        lines.append(f"来源标注总时间上限：{plan['max_minutes']:g} 分钟（时间未核验）。")
    if plan.get("unrecognized_ingredients"):
        lines.append("未识别的食材名称：" + ", ".join(plan["unrecognized_ingredients"]))
    if plan.get("replacement_history"):
        change = plan["replacement_history"][-1]
        lines.extend(["", "## 最近一次换菜", "",
                      f"第 {change['day']} 天：{change['old_title']} → {change['new_title']}", "",
                      "购物新增：" + (", ".join(change["shopping_added"]) or "无"), "",
                      "购物移除：" + (", ".join(change["shopping_removed"]) or "无")])
    lines.extend(["", "## 使用范围", ""])
    lines.extend("- " + warning for warning in plan["warnings"])
    for meal in plan["meals"]:
        minutes = meal["total_minutes"]
        lines.extend(["", f"## 第 {meal['day']} 天午餐：{meal['title']}", "",
                      f"食谱 ID：{meal['recipe_id']}；来源份数：{meal['servings'] or '未知'}；"
                      f"来源总时间：{str(minutes) + ' 分钟' if minutes is not None else '未知'}。",
                      "", ("符合偏好的食材：" + ", ".join(meal.get("matched_preferred_ingredients", [])) if preference_mode
                             else "可使用的已有食材：" + ", ".join(meal["matched_ingredients"])), "",
                      ("所需食材（请核对库存）：" if unconfirmed else "需要补充：") + (", ".join(meal["missing_ingredients"]) or "无（仅按名称）"),
                      "", "做法（来源原文，尚未按单人份调整）：", ""])
        if meal.get("possible_unlisted_ingredients"):
            lines.extend(["步骤中疑似提到未列出的食材（仅提示，未自动加入购物清单）："
                          + ", ".join(meal["possible_unlisted_ingredients"]), ""])
        lines.extend(f"{step}. {instruction}" for step, instruction in enumerate(meal["instructions"], 1))
        lines.extend(["", "来源链接（构造地址，未逐条核验）：" + meal["source_url"]])
    if plan["unfilled_days"]:
        lines.extend(["", "未安排的天数：" + ", ".join(map(str, plan["unfilled_days"]))])
    lines.extend(["", "## " + ("所需食材核对清单（库存未确认）" if unconfirmed else "合并购物清单（仅食材种类，用量待确认）"), ""])
    for item in plan["shopping_list"]:
        lines.append(f"- {item['ingredient']} — 第 {', '.join(map(str, item['needed_on_days']))} 天使用；" + ("请核对是否已有，用量未计算" if unconfirmed else "购买量未计算"))
    if not plan["shopping_list"]:
        lines.append("已选食谱的食材表未列出需要补充的种类；这不代表库存量足够或配料表完整。")
    lines.extend(["", "计划未用到的已有食材：" + (", ".join(plan["unused_inventory_ingredients"]) or "无"), ""])
    if preference_mode:
        lines.extend(["这次未用到的偏好食材：" + (", ".join(plan["unused_preferred_ingredients"]) or "无"), ""])
    return "\n".join(lines)
