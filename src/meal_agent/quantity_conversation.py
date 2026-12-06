"""Partial quantity-slot edits with explicit input-basis confirmation."""
import copy

from .intent import empty_quantity, validate_intent
from .quantified import (food_id, grams, number, plan_quantified, replace_quantified,
                         text_number, validate_request)

ENGLISH_FOODS = {"chicken breast":"chicken_breast_raw", "chicken thigh":"chicken_thigh_raw",
                 "brown rice":"brown_rice_dry", "white rice":"white_rice_dry", "broccoli":"broccoli_raw",
                 "carrot":"carrot_raw", "carrots":"carrot_raw", "grape tomatoes":"tomato_grape_raw",
                 "yellow onion":"onion_raw", "dry lentils":"lentils_dry", "dry spaghetti":"pasta_dry"}
MEAT_REQUIREMENTS = {"每餐都要有肉","每餐有肉","each meal must have meat","meat in every meal","every meal must include meat"}


def resolve_food(name, catalog):
    try:
        return food_id(name, catalog)
    except ValueError:
        value = ENGLISH_FOODS.get(name.strip().casefold(), name)
        return food_id(value, catalog)


def _slots(state, catalog):
    if state.get("quantity_pending"):
        return copy.deepcopy(state["quantity_pending"])
    plan = state.get("quantity_plan")
    request = plan["request"] if plan else {}
    legacy = state.get("plan")
    items = [{"ingredient":item["ingredient"],"quantity":item["quantity"],"unit":"g",
              "state":catalog["foods"][item["ingredient"]]["state"],"basis_confirmed":True}
             for item in request.get("inventory", [])]
    confirmed = plan is not None
    if not plan and legacy and legacy.get("inventory_status") != "unconfirmed":
        items = [{"ingredient":name,"quantity":None,"unit":None,"state":None,"basis_confirmed":False}
                 for name in legacy["inventory_ingredients"]]
        confirmed = True
    return {"action":"plan", "items":items,"inventory_confirmed":confirmed,
            "preference_amount":False,
            "days":request.get("days", legacy["requested_days"] if legacy else None),
            "targets":copy.deepcopy(request.get("targets",{})),"target_scope":"per_meal" if request.get("targets") else None,
            "target_units":{macro:{bound:"kcal" if macro=="energy_kcal" else "g" for bound in bounds} for macro,bounds in request.get("targets",{}).items()},
            "require_meat":request.get("require_meat",False),"excluded":request.get("excluded",[])[:],
            "allow_portion_adjustment":request.get("allow_portion_adjustment",False),
            "catalog_options":{k:copy.deepcopy(request[k]) for k in ["protein_groups","side_recipe_id","required_ingredients","complete_lunch","staple_component_id","prefer_simple"] if k in request},
            "unsupported_constraints":[] if plan else copy.deepcopy((state.get("pending") or {}).get("unsupported_constraints",[])),
            "people":1,"meal_type":"lunch","max_minutes":legacy.get("max_minutes") if legacy and not plan else None,
            "awaiting_basis":[],"questions":[]}


def _identify(name, catalog):
    try:
        return resolve_food(name,catalog)
    except ValueError:
        return name.strip()


def handle_quantity_intent(state, intent, catalog):
    validate_intent(intent)
    if catalog.get('language')=='en':
        from .western_conversation import handle_western_intent
        return handle_western_intent(state,intent,catalog)
    qnew = intent['quantity']
    if qnew and (qnew.get('prefer_simple') is not None or qnew['protein_groups'] is not None or qnew['side_action']!='keep' or qnew['required_add'] or qnew['required_remove'] or qnew['addition_use'] is not None or qnew['replacement_groups'] or qnew['replacement_ingredients'] or qnew['cancel_pending'] or qnew['complete_lunch'] is not None or qnew['staple_action']!='keep' or qnew['replacement_component'] is not None):
        raise ValueError('These chat controls require the Western catalog. Start a Western conversation; the original plan is retained.')
    updated = copy.deepcopy(state)
    updated["active_mode"] = "quantified"
    q = intent["quantity"] or empty_quantity()
    slots = _slots(state,catalog)

    def result(status,message,changed=False,change=None):
        return {"status":status,"message":message,"state":updated,"plan_changed":False,
                "quantity_changed":changed,"change":change}

    if intent["intent"] == "show" and intent["quantity"] is None and not intent["unsupported_constraints"]:
        return result("shown" if state.get("quantity_plan") else "clarification",
                      "这是当前数量计划、每餐营养估算与采购克数。" if state.get("quantity_plan") else "还没有数量计划，请先提供库存数量、单位和午餐天数。")
    if intent["intent"] == "clarify" and intent["quantity"] is None and intent["days"] is None:
        return result("clarification",intent["question"] or "请补充库存克数或说明要修改哪一天。")

    if intent["drop_unsupported_constraints"]:
        slots["unsupported_constraints"] = []
        slots["preference_amount"]=False
    slots["unsupported_constraints"] = list(dict.fromkeys([*slots.get("unsupported_constraints",[]),*intent["unsupported_constraints"]]))
    # A previously blocked meat requirement becomes enforceable here; unknown
    # requirements remain blocked, never discarded just because mode changed.
    for condition in slots["unsupported_constraints"][:]:
        if condition.strip().casefold() in MEAT_REQUIREMENTS:
            slots["require_meat"] = True
            slots["unsupported_constraints"].remove(condition)
    if q["require_meat"] is not None:
        slots["require_meat"] = q["require_meat"]
    for key in ["days","people","meal_type","max_minutes"]:
        if intent[key] is not None:
            slots[key] = intent[key]
    if intent["clear_time_limit"]:
        slots["max_minutes"] = None

    changes = (q["inventory_mode"] != "keep" or q["items"] or q["confirm_requested_basis"] or q["target_updates"]
               or q["clear_targets"] or q["target_scope"] is not None or q["require_meat"] is not None
               or q["excluded_add"] or q["excluded_remove"] or q["allow_portion_adjustment"] is not None
               or intent["days"] is not None or intent["max_minutes"] is not None)
    if intent["intent"] == "replace":
        if not state.get("quantity_plan"):
            updated["quantity_pending"] = slots
            return result("clarification","还没有完成数量计划。请先补齐库存、单位和重量口径，再换菜。")
        if changes or state.get("quantity_pending") and slots.get("action") != "replace":
            updated["quantity_pending"] = slots
            return result("clarification","还有待确认的新条件，或这次同时修改了条件。请先完成重新计算，再单独指定换菜日期；原数量计划保留。")
        day = intent["replace_day"] if intent["replace_day"] is not None else slots.get("replace_day")
        slots.update(action="replace",replace_day=day)
        blockers = _blockers(slots)
        if blockers:
            updated["quantity_pending"] = slots
            return result("unsupported","暂不能换菜："+"；".join(blockers)+"。原数量计划保留。")
        if day is None or not any(meal["day"]==day for meal in state["quantity_plan"]["meals"]):
            updated["quantity_pending"] = slots
            return result("clarification","想替换数量计划中的第几天午餐？请指定已有的日期。")
        outcome = replace_quantified(catalog,state["quantity_plan"],day)
        updated["quantity_pending"] = None
        if outcome["status"]=="replaced":
            updated["quantity_plan"] = outcome["plan"]
            return result("replaced",f"已换第{day}天；其他天菜品与份量不变，营养、采购克数与原库存分配已重算。",True,outcome["change"])
        return result("no_alternative",outcome["message"])

    slots["action"] = "plan"
    if q["confirm_requested_basis"]:
        for item in slots["items"]:
            if item["ingredient"] in slots.get("awaiting_basis",[]) and item["ingredient"] in catalog["foods"]:
                item.update(state=catalog["foods"][item["ingredient"]]["state"],basis_confirmed=True)
    if q["inventory_mode"] in ["set","clear"]:
        slots["items"] = []
        slots["inventory_confirmed"] = q["inventory_mode"]=="clear" or intent["ingredient_context"]=="inventory"
    if intent["ingredient_context"]=="inventory" and (q["items"] or slots["items"]):
        slots["inventory_confirmed"] = True
        slots["preference_amount"]=False
    if intent["ingredient_context"]=="preference" and (q["items"] or slots["items"]):
        slots["inventory_confirmed"] = False
        slots["preference_amount"]=True
    by_name = {item["ingredient"]:copy.deepcopy(item) for item in slots["items"]}
    for edit in q["items"]:
        key = _identify(edit["ingredient"],catalog)
        source = _identify(edit["replaces"],catalog) if edit["replaces"] else None
        if source and source!=key and source in by_name and key not in by_name:
            transferred=by_name.pop(source)
            transferred.update(ingredient=key,basis_confirmed=False)
            by_name[key]=transferred
        previous = by_name.get(key,{"ingredient":key,"quantity":None,"unit":None,"state":None,"basis_confirmed":False})
        if edit["operation"]=="remove":
            by_name.pop(key,None)
            continue
        item = copy.deepcopy(previous)
        if edit["quantity"] is not None:
            if edit["operation"]=="add":
                try:
                    total = grams(previous["quantity"],previous["unit"]) + grams(edit["quantity"],edit["unit"])
                    item.update(quantity=text_number(total),unit="g")
                    item.pop("needs_total",None)
                except ValueError:
                    item["needs_total"] = True
            else:
                # A newly stated number without a unit is not assumed to be g.
                item.update(quantity=edit["quantity"],unit=edit["unit"])
                item.pop("needs_total",None)
        elif edit["unit"] is not None:
            item["unit"] = edit["unit"]
        if edit["state"] is not None:
            if edit["state"]!=item.get("state"):
                item["basis_confirmed"] = False
            item["state"] = edit["state"]
        if edit["basis_confirmed"]:
            item["basis_confirmed"] = True
        by_name[key] = item
    slots["items"] = list(by_name.values())
    for name in q["excluded_add"]:
        key = _identify(name,catalog)
        if key not in slots["excluded"]: slots["excluded"].append(key)
    for name in q["excluded_remove"]:
        key = _identify(name,catalog)
        slots["excluded"] = [item for item in slots["excluded"] if item!=key]
    if q["clear_targets"]:
        slots["targets"] = {}
        slots["target_units"] = {}
        slots["target_scope"] = None
    for edit in q["target_updates"]:
        bounds = slots["targets"].setdefault(edit["nutrient"],{})
        units = slots.setdefault("target_units",{}).setdefault(edit["nutrient"],{})
        if edit["value"] is None:
            if edit["unit"] is not None and edit["bound"] in bounds:
                units[edit["bound"]]=edit["unit"]
            else:
                bounds.pop(edit["bound"],None)
                units.pop(edit["bound"],None)
        else:
            bounds[edit["bound"]] = edit["value"]
            units[edit["bound"]] = edit["unit"]
        if not bounds:
            slots["targets"].pop(edit["nutrient"],None)
    if q["target_scope"] is not None:
        slots["target_scope"] = q["target_scope"]
    if q["allow_portion_adjustment"] is not None:
        slots["allow_portion_adjustment"] = q["allow_portion_adjustment"]
    blockers = _blockers(slots)
    if blockers:
        slots["questions"] = blockers
        updated["quantity_pending"] = slots
        return result("unsupported","数量规划暂不能满足："+"；".join(blockers)+"。原计划保留，请明确调整这些要求。")
    questions, basis = [], []
    if slots["days"] is None or not 1<=slots["days"]<=3:
        questions.append("想安排几天一人午餐？数量版当前支持1–3天")
    if not slots["inventory_confirmed"]:
        questions.append("这些数量是你已经有的库存吗？如果没有库存，可以说“没有库存，都需要购买”")
    entries = []
    ready_units = True
    for item in slots["items"]:
        key = item["ingredient"]
        if key not in catalog["foods"]:
            questions.append(f"“{key}”还不能对应唯一的标准食材，请说明具体类型，例如去皮去骨鸡胸肉、干糙米；不把熟饭当干米")
            ready_units = False
            continue
        food = catalog["foods"][key]
        if item.get("needs_total"):
            questions.append(f"请明确{food['label']}现在总共多少、什么单位，暂不猜测新增量与原库存的关系")
            ready_units = False
            continue
        if item["quantity"] is None or item["unit"] is None:
            questions.append(f"{food['label']}有多少？请给出数量和单位，如500克或0.5千克")
            ready_units = False
            continue
        try:
            amount = grams(item["quantity"],item["unit"])
        except ValueError as exc:
            questions.append(food["label"]+"："+str(exc))
            ready_units = False
            continue
        entries.append({"ingredient":key,"quantity":text_number(amount),"unit":"g"})
        if item["state"] is not None and item["state"]!=food["state"]:
            questions.append(f"{food['label']}需要目录指定的生/干/原包装可食重量，不能把熟重或其他状态直接换算；请提供对应重量或从库存中移除")
        elif not item["basis_confirmed"] or item["state"] is None:
            basis.append(key)
    slots["awaiting_basis"] = basis if ready_units else []
    if basis and ready_units:
        questions.append("请确认这些数量都按对应口径称量："+"、".join(catalog["foods"][key]["label"] for key in basis)+"；肉去皮去骨，蔬菜用可食部分，米面豆用干重。对吗")
    if slots["targets"] and slots["target_scope"]!="per_meal":
        questions.append("这些能量/营养目标是每餐还是全天？当前只计算午餐，不能把全天目标直接套到一餐")
    for macro,bounds in slots["targets"].items():
        allowed={"kcal","千卡","大卡"} if macro=="energy_kcal" else {"g","克"}
        for bound in bounds:
            unit=slots.get("target_units",{}).get(macro,{}).get(bound)
            if unit is None or unit.strip().casefold() not in allowed:
                questions.append(("能量目标请明确用kcal/千卡" if macro=="energy_kcal" else "营养目标请明确用g/克")+"，当前不猜测或自动换算目标单位")
    slots["questions"] = questions
    updated["quantity_pending"] = slots
    if questions:
        return result("clarification","已保留其他条件。"+"；".join(questions)+"？")
    request = {"days":slots["days"],"inventory":entries,"targets":slots["targets"],"require_meat":slots["require_meat"],
               "excluded":slots["excluded"],"allow_portion_adjustment":slots["allow_portion_adjustment"]}
    request.update(slots.get("catalog_options",{}))
    try:
        request = validate_request(request,catalog)
    except ValueError as exc:
        return result("clarification",str(exc)+" 原数量计划保留，请更正这一项。")
    plan = plan_quantified(catalog,request)
    if plan["status"]!="estimated":
        return result("infeasible",plan["message"]+" 原数量计划保留，未自动放宽条件。")
    updated["quantity_plan"] = plan
    updated["quantity_pending"] = None
    return result("planned",f"已计算{request['days']}天一人午餐：每餐原料克数、营养估算、库存预留、采购与剩余量已更新。"
                  +( "每餐都满足你填写的目标。" if request["targets"] else "没有设置营养目标，本次只做估算。"),True)


def _blockers(slots):
    blockers = slots.get("unsupported_constraints",[])[:]
    if slots["people"]!=1: blockers.append("当前只支持一人份")
    if slots["meal_type"]!="lunch": blockers.append("当前只计算午餐")
    if slots["max_minutes"] is not None: blockers.append("数量版尚未核验烹饪时间；请明确撤回时间上限，不能默默忽略")
    if slots.get("preference_amount"):
        blockers.append("你给的是想吃的克数而非已有库存；目前不支持指定食用某食材总克数，请明确改为库存信息或撤回这个食用量要求")
    return blockers
