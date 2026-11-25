"""Deterministic conversation state and dispatch to existing planning tools."""
import copy

from .intent import validate_intent
from .planning import plan_lunches, plan_preferred_lunches
from .replacement import replace_lunch
from .retrieval import canonical
from .menu_quality import substantive_types

GENERIC_FOODS = {"vegetables": "蔬菜", "vegetable": "蔬菜", "veggies": "蔬菜", "蔬菜": "蔬菜",
                 "meat": "肉类", "肉类": "肉类", "seafood": "海鲜", "海鲜": "海鲜", "protein": "蛋白质食材"}
FOOD_LABELS = {"chicken": "鸡肉", "beef": "牛肉", "chicken breast": "鸡胸肉", "chicken thigh": "鸡腿肉",
               "egg": "鸡蛋", "tofu": "豆腐", "broccoli": "西兰花", "tomato": "番茄",
               "spinach": "菠菜", "carrot": "胡萝卜", "potato": "土豆", "mushroom": "蘑菇"}


def unsupported_labels(constraints):
    labels = {"each meal must have meat": "每餐都要有肉", "meat in every meal": "每餐都要有肉",
              "every meal must include meat": "每餐都要有肉"}
    return [labels.get(item.strip().casefold(), item) for item in constraints]


def new_state():
    return {"schema_version": "1.0", "plan": None, "pending": None, "messages": [], "plan_path": None,
            "active_mode":"types","quantity_plan":None,"quantity_pending":None,"quantity_plan_path":None}


def handle_intent(connection, state, intent, aliases):
    validate_intent(intent)
    updated = copy.deepcopy(state)

    def result(status, message, changed=False, change=None):
        return {"status": status, "message": message, "state": updated, "plan_changed": changed, "change": change}

    action = intent["intent"]
    if action == "show" and not intent["unsupported_constraints"]:
        return result("shown" if state["plan"] else "clarification",
                      "这是当前菜单和购物清单。" if state["plan"] else "还没有菜单。你有哪些食材，想安排几天午餐？")
    has_slots = any(intent[key] is not None for key in ["ingredients", "days", "max_minutes", "ingredient_context", "ingredient_categories"])
    if action == "clarify" and not intent["unsupported_constraints"] and not has_slots:
        return result("clarification", intent["question"] or "请说明要规划午餐、替换哪一天，还是查看购物清单。")
    if action in ["unsupported", "show", "clarify"]:
        # Keep the unsupported request pending so a short follow-up cannot discard it.
        action = (state.get("pending") or {}).get("action", "plan")
    pending = state.get("pending") or {}
    carried = pending if pending.get("action") == action else {}
    constraints = [] if intent["drop_unsupported_constraints"] else pending.get("unsupported_constraints", [])[:]
    constraints = list(dict.fromkeys([*constraints, *intent["unsupported_constraints"]]))
    if action == "replace":
        updated["pending"] = {"action": "replace", "day": intent["replace_day"] if intent["replace_day"] is not None else carried.get("day"),
                              "unsupported_constraints": constraints}
        if state["plan"] is None:
            return result("clarification", "还没有可替换的菜单。请先告诉我已有食材和要安排的天数。")
        plan = state["plan"]
        if (intent["ingredients"] is not None or intent["days"] is not None or intent["max_minutes"] is not None
                or intent["ingredient_categories"] or intent["ingredient_context"] is not None
                or intent["clear_time_limit"] or intent["people"] not in [None, 1] or intent["meal_type"] not in [None, "lunch"]):
            return result("clarification", "换菜会保留原食材、天数和时间上限。若要修改这些条件，请说“重新规划”并说明新条件。")
        if constraints:
            return result("unsupported", "当前还不能可靠满足这些要求：" + "、".join(unsupported_labels(constraints)) + "。原菜单保持不变；如愿意暂时不考虑这些条件，请明确说明。")
        day = updated["pending"]["day"]
        if day is None:
            return result("clarification", "想替换第几天的午餐？")
        if not 1 <= day <= plan["requested_days"] or not any(meal["day"] == day for meal in plan["meals"]):
            updated["pending"]["day"] = None
            return result("clarification", "这一天没有已安排的午餐，请指定菜单中已有的天数。")
        outcome = replace_lunch(connection, plan, day, aliases)
        updated["pending"] = None
        if outcome["status"] == "replaced":
            updated["plan"] = outcome["plan"]
        return result(outcome["status"], outcome["message"], outcome["status"] == "replaced", outcome["change"])

    plan = state["plan"]
    slots = copy.deepcopy(carried.get("slots") or {
        "ingredients": (plan.get("preferred_ingredients", [])[:] if plan.get("planning_mode") == "preference"
                         else plan["inventory_ingredients"][:]) if plan else [],
        "days": plan["requested_days"] if plan else None,
        "max_minutes": plan["max_minutes"] if plan else None,
        "people": 1, "meal_type": "lunch", "ingredient_context": plan.get("planning_mode", "inventory") if plan else "inventory",
        "ingredient_categories": [],
        "known_inventory": (plan["inventory_ingredients"][:] if plan and plan.get("inventory_status") != "unconfirmed" else None),
    })
    slots.setdefault("ingredient_context", "inventory")
    slots.setdefault("ingredient_categories", [])
    slots.setdefault("known_inventory", None)
    if intent["ingredient_context"] == "preference" and slots["ingredient_context"] == "inventory" and slots["ingredients"]:
        slots["known_inventory"] = slots["ingredients"][:]
    if intent["ingredient_context"] == "inventory" and intent["ingredients"] is not None:
        slots["ingredient_categories"] = []
    for key in ["ingredients", "days", "max_minutes", "people", "meal_type"]:
        if intent[key] is not None:
            slots[key] = copy.deepcopy(intent[key])
    for key in ["ingredient_context", "ingredient_categories"]:
        if intent[key] is not None:
            slots[key] = copy.deepcopy(intent[key])
    if intent["clear_time_limit"]:
        slots["max_minutes"] = None
    slots["ingredients"] = list(dict.fromkeys(canonical(x, aliases) for x in slots["ingredients"]))
    # Also repair broad category tokens retained in older saved pending slots.
    broad = [name for name in slots["ingredients"] if name in GENERIC_FOODS]
    slots["ingredients"] = [name for name in slots["ingredients"] if name not in GENERIC_FOODS]
    slots["ingredient_categories"] = list(dict.fromkeys([*slots["ingredient_categories"], *broad]))
    updated["pending"] = {"action": "plan", "slots": slots, "unsupported_constraints": constraints}
    unsupported = constraints[:]
    if slots["people"] != 1:
        unsupported.append("多人份量规划")
    if slots["meal_type"] != "lunch":
        unsupported.append("午餐以外的餐次")
    if unsupported:
        return result("unsupported", "当前还不能可靠满足这些要求：" + "、".join(unsupported_labels(unsupported)) + "。尚未生成或修改菜单；如先只做一人午餐的食材种类规划，请明确说明。")
    missing = []
    preference_mode = slots["ingredient_context"] == "preference"
    if not slots["ingredients"] and not slots["ingredient_categories"]:
        missing.append("你想吃哪些食材" if preference_mode else "你目前有哪些食材")
    if slots["ingredient_categories"]:
        labels = [GENERIC_FOODS.get(canonical(name, aliases), name) for name in slots["ingredient_categories"]]
        missing.append("你想选哪些" + "、".join(labels) + ("（例如西兰花、番茄、菠菜；也可以让我搭配）" if preference_mode else "（例如西兰花、番茄、菠菜）"))
    if slots["days"] is None:
        missing.append("想安排几天午餐（1–7 天）")
    elif not 1 <= slots["days"] <= 7:
        missing.append("当前支持 1–7 天，请选择天数")
    if slots["max_minutes"] is not None and slots["max_minutes"] <= 0:
        missing.append("请给出大于 0 的时间上限，或说明不限时间")
    if missing:
        lead = "已记下你想吃的食材：" + "、".join(FOOD_LABELS.get(name, name) for name in slots["ingredients"]) + "。" if preference_mode and slots["ingredients"] else ""
        return result("clarification", lead + "；".join(missing) + "？当前按一人午餐草案处理。")
    if not substantive_types(slots["ingredients"]):
        return result("clarification", "目前只有调料或基础烹饪用品。请补充至少一种主要食材，例如鸡蛋、豆腐或蔬菜，再安排午餐。")
    unknown = [name for name in slots["ingredients"] if not connection.execute("SELECT 1 FROM ingredients WHERE name=?", (name,)).fetchone()]
    if unknown:
        return result("clarification", "以下食材名称暂时没有精确匹配：" + "、".join(unknown) + "。请换一种具体名称，或明确说从库存列表中移除这些项；我不会自动忽略。")
    if preference_mode:
        generated = plan_preferred_lunches(connection, slots["ingredients"], aliases, slots["days"], slots["max_minutes"],
                                          inventory=slots["known_inventory"])
    else:
        generated = plan_lunches(connection, slots["ingredients"], aliases, slots["days"], slots["max_minutes"])
    updated["plan"] = generated
    updated["pending"] = None
    message = f"已生成 {generated['planned_days']}/{generated['requested_days']} 天的一人午餐候选草案，购物清单已合并。"
    if preference_mode:
        message += ("这是按想吃的食材推荐；库存尚未确认，清单列出全部所需种类供你核对。" if generated["inventory_status"] == "unconfirmed"
                    else "这是按想吃的食材推荐，并保留了之前确认的库存种类。")
    unused=generated.get('unused_preferred_ingredients',[]) if preference_mode else generated['unused_inventory_ingredients']
    if unused:
        message += ' 本轮未选用：'+ '、'.join(unused)+'。已有/偏好食材不保证全部进入有限天数的菜单；可明确要求使用某食材，当前旧版流程会先确认该要求能否支持。'
    return result("planned", message, True)
