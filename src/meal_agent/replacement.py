"""Replace one lunch without regenerating other days or relaxing constraints."""
import copy
import math

from .data_prep import normalized_text
from .planning import ingredient_types, make_meal, summarize_meals, validate_request, preference_coverage
from .retrieval import canonical, search
from .menu_quality import POLICY_VERSION, non_meal_reason, preference_key, substantive_types, exceeds_time_evidence


def validate_saved_plan(plan, aliases):
    """Reject unsupported or inconsistent saved plans before making changes."""
    try:
        if not isinstance(plan, dict) or plan["schema_version"] != "1.0":
            raise ValueError("Expected a MealPlan schema 1.0 JSON plan")
        validate_request(plan["requested_days"], plan["max_minutes"])
        if plan["target_people"] != 1 or plan["meal_type"] != "lunch":
            raise ValueError("Only single-person lunch plans are currently supported")
        inventory = plan["inventory_ingredients"]
        preference_mode = plan.get("planning_mode") == "preference"
        if not isinstance(inventory, list) or not (0 if preference_mode else 1) <= len(inventory) <= 50 or any(
                not isinstance(x, str) or not normalized_text(x) for x in inventory):
            raise ValueError("Plan must contain a nonempty ingredient inventory")
        if inventory != list(dict.fromkeys(canonical(x, aliases) for x in inventory)):
            raise ValueError("Saved ingredient names no longer match the alias rules; regenerate the plan")
        if preference_mode:
            preferred = plan["preferred_ingredients"]
            if (plan.get("inventory_status") not in ["unconfirmed", "confirmed"]
                    or inventory and plan.get("inventory_status") == "unconfirmed" or not isinstance(preferred, list)
                    or not 1 <= len(preferred) <= 50 or any(not isinstance(x, str) or not x for x in preferred)
                    or preferred != list(dict.fromkeys(canonical(x, aliases) for x in preferred))):
                raise ValueError("Preference plan must retain explicit preferences and unconfirmed inventory")
        if not isinstance(plan["meals"], list):
            raise ValueError("Plan meals must be a list")
        if not isinstance(plan["warnings"], list) or any(not isinstance(x, str) for x in plan["warnings"]):
            raise ValueError("Plan warnings must be a list of strings")
        days, ids = set(), set()
        for meal in plan["meals"]:
            day = meal["day"]
            if type(day) is not int or not 1 <= day <= plan["requested_days"] or day in days:
                raise ValueError("Saved meal days are invalid or duplicated")
            if not isinstance(meal["recipe_id"], str) or not meal["recipe_id"] or meal["recipe_id"] in ids:
                raise ValueError("Saved recipe IDs are invalid or duplicated")
            if not isinstance(meal["title"], str) or not normalized_text(meal["title"]):
                raise ValueError("Saved meal title is missing")
            if not isinstance(meal["source_url"], str):
                raise ValueError("Saved source URL must be a string")
            servings = meal["servings"]
            if servings is not None and (type(servings) is not int or servings <= 0):
                raise ValueError("Saved servings must be a positive integer or null")
            for field in ["ingredient_names", "instructions"]:
                if not isinstance(meal[field], list) or not meal[field] or any(
                        not isinstance(x, str) or not normalized_text(x) for x in meal[field]):
                    raise ValueError(f"Saved meal {field} is invalid")
            minutes = meal["total_minutes"]
            if minutes is not None and (isinstance(minutes, bool) or not math.isfinite(minutes) or minutes < 0):
                raise ValueError("Saved recipe time is invalid")
            if plan["max_minutes"] is not None and (minutes is None or minutes > plan["max_minutes"]):
                raise ValueError("Existing menu violates its saved time constraint; regenerate the plan")
            days.add(day)
            ids.add(meal["recipe_id"])
        if plan["planned_days"] != len(days) or plan["unfilled_days"] != sorted(set(range(1, plan["requested_days"]+1)) - days):
            raise ValueError("Saved plan day totals are inconsistent")
        history = plan.get("replacement_history", [])
        if not isinstance(history, list):
            raise ValueError("Replacement history must be a list")
        for item in history:
            if any(not isinstance(item[key], str) or not item[key] for key in
                   ["old_recipe_id", "new_recipe_id", "old_title", "new_title"]):
                raise ValueError("Replacement history recipe details are invalid")
            if type(item["day"]) is not int or not 1 <= item["day"] <= plan["requested_days"]:
                raise ValueError("Replacement history day is invalid")
            for key in ["shopping_added", "shopping_removed", "shopping_retained"]:
                if not isinstance(item[key], list) or any(not isinstance(x, str) for x in item[key]):
                    raise ValueError("Replacement history shopping details are invalid")
    except (KeyError, TypeError, OverflowError) as exc:
        raise ValueError("Saved plan is missing required fields or has invalid field types") from exc


def replace_from_candidates(plan, day, candidates, aliases):
    """Return an operation result; on failure the returned plan equals the original."""
    validate_saved_plan(plan, aliases)
    if type(day) is not int or not 1 <= day <= plan["requested_days"]:
        raise ValueError("Replacement day must be within the saved plan's day range")
    old = next((meal for meal in plan["meals"] if meal["day"] == day), None)
    if old is None:
        raise ValueError("That day has no existing meal to replace")
    inventory = plan["inventory_ingredients"]
    preferred = plan.get("preferred_ingredients") if plan.get("planning_mode") == "preference" else None
    selection_ingredients = preferred if preferred is not None else inventory
    available = set(selection_ingredients)
    other_meals = [meal for meal in plan["meals"] if meal["day"] != day]
    banned_ids = {meal["recipe_id"] for meal in plan["meals"]}
    for item in plan.get("replacement_history", []):
        banned_ids.update([item["old_recipe_id"], item["new_recipe_id"]])
    banned_titles = {normalized_text(meal["title"]) for meal in plan["meals"]}
    banned_sets = {frozenset(ingredient_types(meal, aliases)) for meal in plan["meals"]}
    options, seen = [], set()
    for candidate in candidates:
        identifier = candidate["recipe_id"]
        if identifier in banned_ids or identifier in seen:
            continue
        seen.add(identifier)
        types = ingredient_types(candidate, aliases)
        minutes = candidate["total_minutes"]
        if (not types & substantive_types(available) or non_meal_reason(candidate)
                or normalized_text(candidate["title"]) in banned_titles or frozenset(types) in banned_sets):
            continue
        if minutes is not None and (not math.isfinite(minutes) or minutes < 0):
            continue
        if plan["max_minutes"] is not None and (minutes is None or minutes > plan["max_minutes"]):
            continue
        if exceeds_time_evidence(candidate, plan["max_minutes"]):
            continue
        score = preference_key(candidate, selection_ingredients, other_meals, aliases)
        options.append((score, candidate))
    if not options:
        return {"status": "no_alternative", "day": day, "plan": copy.deepcopy(plan), "change": None,
                "candidate_pool_size": len(candidates),
                "message": "本次候选中没有符合原条件的新菜，原菜单和购物清单保持不变。"}
    chosen = min(options, key=lambda item: item[0])[1]
    updated = copy.deepcopy(plan)
    updated["selection_policy"] = POLICY_VERSION
    for position, meal in enumerate(updated["meals"]):
        if meal["day"] == day:
            updated["meals"][position] = make_meal(chosen, day, inventory, aliases, preferred=preferred)
            break
    before = {item["ingredient"] for item in summarize_meals(plan["meals"], inventory, aliases)["shopping_list"]}
    updated.update(summarize_meals(updated["meals"], inventory, aliases))
    if preferred is not None:
        updated.update(preference_coverage(updated["meals"], preferred, aliases))
    after = {item["ingredient"] for item in updated["shopping_list"]}
    change = {"day": day, "old_recipe_id": old["recipe_id"], "old_title": old["title"],
              "new_recipe_id": chosen["recipe_id"], "new_title": chosen["title"],
              "shopping_added": sorted(after - before), "shopping_removed": sorted(before - after),
              "shopping_retained": sorted(after & before)}
    updated.setdefault("replacement_history", []).append(copy.deepcopy(change))
    return {"status": "replaced", "day": day, "plan": updated, "change": change,
            "candidate_pool_size": len(candidates), "message": f"已替换第 {day} 天，其他餐次和原条件保持不变。"}


def replace_lunch(connection, plan, day, aliases):
    validate_saved_plan(plan, aliases)
    seeds = plan["preferred_ingredients"] if plan.get("planning_mode") == "preference" else plan["inventory_ingredients"]
    retrieved = search(connection, seeds, aliases, limit=50,
                       max_minutes=plan["max_minutes"])
    return replace_from_candidates(plan, day, retrieved["results"], aliases)
