"""English stateful Western chat: conservative identities and explicit inclusion."""
import copy
from pathlib import Path
import json

from .intent import empty_quantity, validate_intent
from .quantified import (food_id, grams, number, plan_quantified, replace_quantified,
                         text_number, validate_request)
from .quantity_conversation import _slots, MEAT_REQUIREMENTS
from .western_data_quality import classify_ingredient
from .western_pending import queue_swap, swap_questions, retain_current_mains, apply_queued_swap
from .western_validation import target_questions, explain_conflict
from .food_identity import refresh_pending_foods,deduplicate_questions

LEXICON = json.loads((Path(__file__).resolve().parents[2]/'config/western_recipes_en_v1/ingredient_lexicon.json').read_text())


def get_lexicon(catalog):
    return catalog.get('ingredient_lexicon',LEXICON)


def _mention(name,catalog,slots):
    known = {i['ingredient'] for i in slots['items'] if i.get('state') and i.get('basis_confirmed') and not i.get('identity_question')}
    known.update(slots.get('catalog_options',{}).get('required_ingredients',[]))
    classified = classify_ingredient(name,get_lexicon(catalog),catalog["foods"])
    if classified['status']=='exact':
        key=classified['food_id']
        return (key,None) if key in catalog['foods'] else (name,'This food is unavailable in the saved catalog.')
    candidates=classified.get('candidate_food_ids',[])
    if len(candidates)==1 and candidates[0] in known:
        return candidates[0],None
    if name in catalog['foods'] and name in known:
        return name,None
    return name.strip(), classified.get('question',f'Which exact supported food is "{name}"? I cannot guess a food profile.')


def _settings(slots,q,catalog):
    options=slots.setdefault('catalog_options',{})
    if q.get('prefer_simple') is not None:
        options['prefer_simple']=q['prefer_simple']
    if q['complete_lunch'] is not None:
        options['complete_lunch']=q['complete_lunch']
        if not q['complete_lunch']:
            options.pop('staple_component_id',None)
            slots.pop('invalid_staple',None)
    if q['staple_action']=='clear':
        options.pop('staple_component_id',None)
        slots.pop('invalid_staple',None)
    elif q['staple_action']=='set':
        from .complete_lunch import resolve_component
        identity=resolve_component(catalog,'staple',q['staple_component_id'])
        if identity:
            options.update(complete_lunch=True,staple_component_id=identity)
            slots.pop('invalid_staple',None)
        else: slots['invalid_staple']='Choose a supported staple: '+', '.join(c['title'] for c in catalog.get('lunch_composition',{}).get('staples',[]))
    slots.setdefault('required_mentions',options.get('required_ingredients',[])[:])
    if q['protein_groups'] is not None: options['protein_groups']=q['protein_groups'][:]
    if q['side_action']=='clear':
        options['side_recipe_id']=None
        slots.pop('invalid_side',None)
    elif q['side_action']=='set':
        side=next((r['id'] for r in catalog['recipes'] if r['role']=='vegetable_side' and q['side_recipe_id'].casefold() in [r['id'].casefold(),r['title'].casefold()]),None)
        if side:
            options['side_recipe_id']=side
            slots.pop('invalid_side',None)
        else: slots['invalid_side']='Select an existing vegetable-side name or clear the side.'
    for name in q['required_add']:
        if name not in slots['required_mentions']: slots['required_mentions'].append(name)
    for name in q['required_remove']:
        key,_=_mention(name,catalog,slots)
        slots['required_mentions']=[r for r in slots['required_mentions'] if r!=name and _mention(r,catalog,slots)[0]!=key]


def _requirements(slots,catalog):
    questions=[]; required=[]
    for name in slots['required_mentions']:
        key,question=_mention(name,catalog,slots)
        if question: questions.append('For the ingredient you require: '+question)
        else: required.append(key)
    if slots.get('invalid_side'): questions.append(slots['invalid_side'])
    if slots.get('invalid_staple'): questions.append(slots['invalid_staple'])
    slots['catalog_options']['required_ingredients']=sorted(set(required))
    return questions


def handle_western_intent(state, intent, catalog):
    validate_intent(intent)
    from .food_lookup import verify_intent_claims,verified_claims,lookup_foods
    intent=verify_intent_claims(intent,catalog)
    validate_intent(intent)
    updated = copy.deepcopy(state)
    updated["active_mode"] = "quantified"
    q = {**empty_quantity(), **copy.deepcopy(intent["quantity"] or {})}
    if q['cancel_pending']:
        clean=copy.deepcopy(state)
        had_pending=bool(clean.get('quantity_pending'))
        clean['quantity_pending']=None
        q['cancel_pending']=False
        other_fields=any(intent[k] is not None for k in ['ingredients','ingredient_categories','days','replace_day','people','meal_type','max_minutes','ingredient_context'])
        if q!=empty_quantity() or other_fields or intent['intent'] in ['replace','show'] or intent['clear_time_limit'] or intent['unsupported_constraints']:
            followup=copy.deepcopy(intent)
            followup['quantity']=q
            outcome=handle_western_intent(clean,followup,catalog)
            outcome['message']='Previous pending edits were cancelled. '+outcome['message']
            return outcome
        clean.update(active_mode='quantified',conversation_family='western_en_v2',language='en')
        return {'status':'cancelled','message':('Pending edits and queued swaps were cancelled. The saved menu, stock and confirmed conditions are unchanged.' if had_pending else 'There are no pending edits. The saved menu and confirmed conditions are unchanged.'),
                'state':clean,'plan_changed':False,'quantity_changed':False,'change':None}
    slots = _slots(state,catalog)
    slots['items'],identity_updates=refresh_pending_foods(slots['items'],catalog,get_lexicon(catalog))
    for key in ['new_inventory_ids','awaiting_inclusion','required_mentions','awaiting_basis']:
        if key in slots:slots[key]=list(dict.fromkeys(identity_updates.get(n,n) for n in slots[key]))
    if not state.get('quantity_plan') and 'lunch_composition' in catalog:
        slots.setdefault('catalog_options',{}).setdefault('complete_lunch',True)
    updated.update(conversation_family='western_en_v2',language='en')
    slots.setdefault('new_inventory_ids',[])
    slots.setdefault('awaiting_inclusion',[])
    if q['addition_use'] is True and not slots['new_inventory_ids'] and not slots['awaiting_inclusion']:
        stock_names={i['ingredient'] for i in slots['items']}
        slots.setdefault('required_mentions',[])
        slots['required_mentions']=list(dict.fromkeys([*slots['required_mentions'],
            *[k for k in state.get('recent_inventory_ids',[]) if k in stock_names and k in catalog['foods']]]))
    if intent['ingredient_context']=='inventory' and not q['items'] and (intent['ingredients'] or intent['ingredient_categories']):
        q['inventory_mode']='patch' if slots['items'] else 'set'
        q['items']=[{'ingredient':name,'operation':'set','quantity':None,'unit':None,'state':None,'basis_confirmed':False,'replaces':None}
                    for name in [*(intent['ingredients'] or []),*(intent['ingredient_categories'] or [])]]
    # Migrate only exact previously unsupported labels for this now-supported
    # preference. Other restrictions, time caps and unknown labels stay intact.
    from .meal_preferences import SIMPLE_LABELS
    old_labels=[*slots.get('unsupported_constraints',[]),*intent['unsupported_constraints']]
    if intent['intent']!='show' and any(label.strip().casefold() in SIMPLE_LABELS for label in old_labels):
        intent=copy.deepcopy(intent)
        intent['unsupported_constraints']=[x for x in intent['unsupported_constraints'] if x.strip().casefold() not in SIMPLE_LABELS]
        slots['unsupported_constraints']=[x for x in slots.get('unsupported_constraints',[]) if x.strip().casefold() not in SIMPLE_LABELS]
        if q['prefer_simple'] is None:q['prefer_simple']=True
    # A saved false-absence blocker can be removed only when a new explicit
    # mention retains that food. Unrelated actions cannot silently lose it.
    represented=[i['ingredient'] for i in q['items']]+q['required_add']+(intent['ingredients'] or [])
    from .western_data_quality import normalize_name
    for check in verified_claims(slots.get('unsupported_constraints',[]),catalog):
        if any(normalize_name(n)==normalize_name(check['name']) or set(lookup_foods(n,catalog['foods'])) & set(check['candidate_food_ids']) for n in represented):
            slots['unsupported_constraints'].remove(check['label'])
    # A day-scoped simplicity edit ranks that replacement only. It must not
    # change the whole menu's retained preference.
    _settings(slots,{**q,'prefer_simple':None} if intent['intent']=='replace' else q,catalog)
    preference_resolved=bool(q['required_add'] or q['required_remove'] or q['protein_groups'] is not None or q['side_action']!='keep')
    if preference_resolved:
        slots.pop('preference_pending',None)
    elif intent['ingredient_context']=='preference' and (intent['ingredients'] or intent['ingredient_categories']) and not q['items']:
        slots['preference_pending']={'names':[*(intent['ingredients'] or []),*(intent['ingredient_categories'] or [])],
            'question':intent['question'] or 'Should these desired foods appear at least once, or should they restrict every main dish? Desired foods are not owned inventory.'}
    has_slot_edits=(q!=empty_quantity() or any(intent[k] is not None for k in ['days','replace_day','people','meal_type','max_minutes'])
                    or intent['clear_time_limit'] or intent['drop_unsupported_constraints'] or bool(intent['unsupported_constraints']))

    def result(status,message,changed=False,change=None):
        if q.get('prefer_simple') is True:
            message += ' Simpler recipes are preferred; cooking time is not verified.'
        return {"status":status,"message":message,"state":updated,"plan_changed":False,
                "quantity_changed":changed,"change":change}

    if intent["intent"] == "show" and not has_slot_edits:
        return result("shown" if state.get("quantity_plan") else "clarification",
                      "Here is your current lunch plan, input nutrition and shopping quantities." if state.get("quantity_plan") else "No lunch plan yet. Tell me your inventory amounts and lunch days.")
    if intent["intent"] == "clarify" and not has_slot_edits and not identity_updates:
        question=intent['question'] or 'Tell me an inventory amount in g/kg or which lunch you want to edit.'
        if slots.get('preference_pending'):
            slots['questions']=[slots['preference_pending']['question']]
            updated['quantity_pending']=slots
            question=slots['questions'][0]
        return result('clarification',question)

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
               or intent["days"] is not None or intent["max_minutes"] is not None
               or q['protein_groups'] is not None or q['side_action']!='keep' or q['required_add'] or q['required_remove'] or q['addition_use'] is not None or q['complete_lunch'] is not None or q['staple_action']!='keep' or q['prefer_simple'] is not None and intent['intent']!='replace')
    # Keep mixed edits and their requested swap together across clarification turns.
    if slots.get('queued_swap') or intent['intent']=='replace' and (changes or state.get('quantity_pending') and slots.get('action')!='replace'):
        queue_swap(slots,intent,q)
        intent=copy.deepcopy(intent)
        intent['intent']='plan'
    if intent["intent"] == "replace":
        if q['prefer_simple'] is not None: slots['swap_prefer_simple']=q['prefer_simple']
        # Store the target before asking which day; a short day answer must not
        # discard an already-requested fish group or ingredient.
        if q['replacement_groups'] or q['replacement_ingredients']: slots.pop('replacement_component',None)
        if q['replacement_component'] is not None: slots['replacement_component']=copy.deepcopy(q['replacement_component'])
        if q['replacement_groups']: slots['replacement_groups']=q['replacement_groups'][:]
        if q['replacement_ingredients']: slots['replacement_ingredients']=q['replacement_ingredients'][:]
        if not state.get("quantity_plan"):
            slots.update(action='replace',replace_day=intent['replace_day'])
            slots['questions']=['Please create and confirm a lunch plan before requesting a day swap.']
            updated["quantity_pending"] = slots
            return result("clarification",slots['questions'][0])
        if state.get('quantity_pending') and slots.get('action')!='replace':
            return result('clarification','Finish the pending questions before swapping a day. Your previous menu is retained.')
        day = intent["replace_day"] if intent["replace_day"] is not None else slots.get("replace_day")
        slots.update(action="replace",replace_day=day)
        blockers = _blockers(slots)
        if blockers:
            updated["quantity_pending"] = slots
            return result("unsupported","Cannot swap yet: "+"; ".join(blockers)+". Your saved plan is retained.")
        if day is None or not any(meal["day"]==day for meal in state["quantity_plan"]["meals"]):
            updated["quantity_pending"] = slots
            slots['questions']=['Which existing lunch day should I replace? Your requested replacement conditions are retained.']
            return result("clarification",slots['questions'][0])
        if q['replacement_groups']: slots['replacement_groups']=q['replacement_groups']
        if q['replacement_ingredients']: slots['replacement_ingredients']=q['replacement_ingredients']
        if slots.get('replacement_component'):
            from .complete_lunch import resolve_component,replace_component
            component=slots['replacement_component']
            identity=resolve_component(catalog,component['role'],component['id']) if component['id'] else None
            if component['id'] and identity is None:
                slots['questions']=['Choose an exact supported component from the lunch planner. The requested day is retained.']
                updated['quantity_pending']=slots
                return result('clarification',slots['questions'][0])
            if not state['quantity_plan']['request'].get('complete_lunch'):
                return result('unsupported','Create a complete-lunch plan before replacing an individual component. Your saved menu is retained.')
            outcome=replace_component(catalog,state['quantity_plan'],day,component['role'],identity)
            updated['quantity_pending']=None
            if outcome['status']=='replaced':
                updated['quantity_plan']=outcome['plan']
                return result('replaced',f'Replaced the {component["role"]} on day {day}. The main, other components and other days are retained; nutrition and shopping were recalculated.',True,outcome['change'])
            return result('no_alternative',outcome['message'])
        required=[]
        for name in slots.get('replacement_ingredients',[]):
            key,question=_mention(name,catalog,slots)
            if question:
                slots['questions']=[question]
                updated['quantity_pending']=slots
                return result('clarification',question+' Your saved plan is retained.')
            required.append(key)
        outcome = replace_quantified(catalog,state["quantity_plan"],day,
            protein_groups=slots.get('replacement_groups'),required_ingredients=required,
            prefer_simple=slots.get('swap_prefer_simple'))
        updated["quantity_pending"] = None
        if outcome["status"]=="replaced":
            updated["quantity_plan"] = outcome["plan"]
            return result("replaced",f"Replaced day {day}. Other dishes and portions are unchanged; stock and purchases were recalculated.",True,outcome["change"])
        return result("no_alternative",outcome["message"])

    slots["action"] = "plan"
    if q['addition_use'] is not None and slots['awaiting_inclusion']:
        if q['addition_use']:
            for key in slots['awaiting_inclusion']:
                if key not in slots['required_mentions']: slots['required_mentions'].append(key)
        slots['new_inventory_ids']=[key for key in slots['new_inventory_ids'] if key not in slots['awaiting_inclusion']]
        slots['awaiting_inclusion']=[]
    if q["confirm_requested_basis"]:
        for item in slots["items"]:
            if item["ingredient"] in slots.get("awaiting_basis",[]) and item["ingredient"] in catalog["foods"]:
                item.update(state=catalog["foods"][item["ingredient"]]["state"],basis_confirmed=True)
    if q["inventory_mode"] in ["set","clear"]:
        slots["items"] = []
        slots["new_inventory_ids"]=[]
        slots["awaiting_inclusion"]=[]
        slots["inventory_confirmed"] = q["inventory_mode"]=="clear" or intent["ingredient_context"]=="inventory"
    if intent["ingredient_context"]=="inventory" and (q["items"] or slots["items"]):
        slots["inventory_confirmed"] = True
        slots["preference_amount"]=False
    if intent["ingredient_context"]=="preference" and q["items"]:
        slots["inventory_confirmed"] = False
        slots["preference_amount"]=True
    confirmed_stock={i['ingredient'] for i in (state.get('quantity_plan') or {}).get('request',{}).get('inventory',[])}
    by_name = {item["ingredient"]:copy.deepcopy(item) for item in slots["items"]}
    for edit in q["items"]:
        key,identity_question = _mention(edit['ingredient'],catalog,slots)
        source = _mention(edit['replaces'],catalog,slots)[0] if edit['replaces'] else None
        if source and source in slots['new_inventory_ids']:
            slots['new_inventory_ids']=[key if x==source else x for x in slots['new_inventory_ids']]
        if source:
            slots['required_mentions']=[key if x==source else x for x in slots['required_mentions']]
        is_new=key not in by_name and not(source and source in by_name)
        if source and source!=key and source in by_name and key not in by_name:
            transferred=by_name.pop(source)
            transferred.update(ingredient=key,basis_confirmed=False)
            by_name[key]=transferred
        previous = by_name.get(key,{"ingredient":key,"quantity":None,"unit":None,"state":None,"basis_confirmed":False})
        if edit["operation"]=="remove":
            classification=classify_ingredient(edit['ingredient'],get_lexicon(catalog),catalog['foods'])
            removed={key}
            if classification['status']=='clarification_required':
                removed.update(k for k in classification['candidate_food_ids'] if k in by_name)
            for removed_key in removed: by_name.pop(removed_key,None)
            slots['new_inventory_ids']=[k for k in slots['new_inventory_ids'] if k not in removed]
            slots['awaiting_inclusion']=[k for k in slots['awaiting_inclusion'] if k not in removed]
            slots['new_inventory_ids']=[k for k in slots['new_inventory_ids'] if k!=key]
            slots['awaiting_inclusion']=[k for k in slots['awaiting_inclusion'] if k!=key]
            continue
        item = copy.deepcopy(previous)
        if identity_question: item['identity_question']=identity_question
        else: item.pop('identity_question',None)
        if is_new and state.get('quantity_plan') and key not in confirmed_stock and key not in slots['new_inventory_ids']:
            slots['new_inventory_ids'].append(key)
        if edit["quantity"] is not None:
            if edit["operation"]=="add":
                try:
                    total = (number(0) if is_new else grams(previous["quantity"],previous["unit"])) + grams(edit["quantity"],edit["unit"])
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
        if edit["state"]=="cooked" and catalog["foods"].get(key,{}).get("source_form")=="cooked":edit["state"]="as_sold"
        if edit["state"] is not None:
            if edit["state"]!=item.get("state"):
                item["basis_confirmed"] = False
            item["state"] = edit["state"]
        if edit["basis_confirmed"]:
            item["basis_confirmed"] = True
        by_name[key] = item
    slots["items"] = list(by_name.values())
    # A user can explicitly say "stock only" or "include it" in the same
    # message as the addition; do not ask the already-answered question again.
    if q['addition_use'] is not None and slots['new_inventory_ids']:
        if q['addition_use']:
            slots['required_mentions']=list(dict.fromkeys([*slots['required_mentions'],*slots['new_inventory_ids']]))
        slots['new_inventory_ids']=[]
        slots['awaiting_inclusion']=[]
    for name in q["excluded_add"]:
        key = _mention(name,catalog,slots)[0]
        if key not in slots["excluded"]: slots["excluded"].append(key)
    for name in q["excluded_remove"]:
        key = _mention(name,catalog,slots)[0]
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
        return result("unsupported","Cannot apply these conditions yet: "+"; ".join(blockers)+". Your saved plan is retained. Please explicitly adjust or withdraw these conditions.")
    questions, basis = _requirements(slots,catalog)+target_questions(slots["targets"]), []
    if slots.get('preference_pending'):
        questions.append(slots['preference_pending']['question'])
    if q['replacement_groups'] or q['replacement_ingredients'] or q['replacement_component']:
        queue_swap(slots,intent,q)
    questions.extend(swap_questions(slots,catalog,_mention))
    if slots["days"] is None or not 1<=slots["days"]<=3:
        questions.append("How many single-person lunches? Currently 1–3 days are supported.")
    if not slots["inventory_confirmed"]:
        questions.append("Are these foods you own? If not, say you have no stock and will buy everything.")
    entries = []
    ready_units = True
    for item in slots["items"]:
        key = item["ingredient"]
        if item.get('identity_question'):
            questions.append(item['identity_question'])
            ready_units=False
            continue
        if key not in catalog["foods"]:
            questions.append(f"Please specify the exact food and form for {key}; I will not substitute an unverified food profile.")
            ready_units = False
            continue
        food = catalog["foods"][key]
        if item.get("needs_total"):
            questions.append(f"What is the current total for {food['label']} in g/kg? I cannot safely combine the previous and newly stated amounts.")
            ready_units = False
            continue
        if item["quantity"] is None or item["unit"] is None:
            questions.append(f"How much {food['label']} do you have? Give g or kg, for example 500 g.")
            ready_units = False
            continue
        try:
            amount = grams(item["quantity"],item["unit"])
        except ValueError as exc:
            questions.append(food["label"]+": Please use a nonnegative amount in g or kg; no piece/cup/ml conversion is available.")
            ready_units = False
            continue
        entries.append({"ingredient":key,"quantity":text_number(amount),"unit":"g"})
        if item["state"] is not None and item["state"]!=food["state"]:
            questions.append(f"For {food['label']}, provide the listed raw/dry/as-sold edible weight or remove it from stock. Cooked weights cannot be converted without verified yield data.")
        elif not item["basis_confirmed"] or item["state"] is None:
            basis.append(key)
    slots["awaiting_basis"] = basis if ready_units else []
    if basis and ready_units:
        questions.append("Please confirm the listed weighing forms for: "+", ".join(catalog["foods"][key]["label"] for key in basis)+". Use the exact food reference: edible raw meat/produce, dry grains, and as-sold dairy/oils. Is that correct?")
    if slots["targets"] and slots["target_scope"]!="per_meal":
        questions.append("Are these targets per lunch or per day? Daily targets cannot be applied to one lunch.")
    for macro,bounds in slots["targets"].items():
        allowed={"kcal","千卡","大卡"} if macro=="energy_kcal" else {"g","克"}
        for bound in bounds:
            unit=slots.get("target_units",{}).get(macro,{}).get(bound)
            if unit is None or unit.strip().casefold() not in allowed:
                questions.append(("Specify the energy target in kcal" if macro=="energy_kcal" else "Specify the macro target in g")+"; target units are not guessed or silently converted.")
    if not questions:
        # Owned stock is a soft preference by default, not a mandatory question.
        # Explicit "use at least once" / addition_use=True still sets a hard rule.
        if slots['new_inventory_ids']:updated['recent_inventory_ids']=slots['new_inventory_ids'][:]
        slots['new_inventory_ids']=[]
        slots['awaiting_inclusion']=[]
    slots["questions"] = deduplicate_questions(questions)
    updated["quantity_pending"] = slots
    if slots["questions"]:
        return result("clarification","Your other conditions are retained. "+"; ".join(slots["questions"])+"")
    request = {"days":slots["days"],"inventory":entries,"targets":slots["targets"],"require_meat":slots["require_meat"],
               "excluded":slots["excluded"],"allow_portion_adjustment":slots["allow_portion_adjustment"]}
    request.update(slots.get("catalog_options",{}))
    try:
        request = validate_request(request,catalog)
    except ValueError:
        return result('clarification','Check ingredient identities, nonnegative g/kg amounts, exclusions and nutrient bounds. Your saved plan is retained.')
    retained=retain_current_mains(state.get('quantity_plan'),request,catalog) if slots.get('queued_swap') else None
    plan = retained if retained is not None else plan_quantified(catalog,request)
    if plan["status"]!="estimated":
        message=(plan['message'] if plan['status']=='search_limited' else explain_conflict(request,catalog))+' Your saved plan is retained; no conditions were relaxed.'
        slots['questions']=[message]
        return result(plan['status'],message)
    if slots.get('queued_swap'):
        outcome=apply_queued_swap(plan,slots,catalog,_mention)
        if outcome['status']!='replaced':
            message=outcome['message']+' The combined edits and swap remain pending; the saved menu and stock are unchanged. Adjust the requested swap or cancel pending edits.'
            slots['questions']=[message]
            return result('no_alternative',message)
        updated['quantity_plan']=outcome['plan']
        updated['quantity_pending']=None
        day=outcome['change']['day']
        message=(f'Updated the confirmed conditions and replaced day {day}. Other main dishes are unchanged; nutrition, stock and purchases were recalculated.' if retained is not None else f'Replanned for the updated conditions and then replaced day {day}. Nutrition, stock and purchases were recalculated.')
        return result('replaced',message,True,outcome['change'])
    updated["quantity_plan"] = plan
    updated["quantity_pending"] = None
    unused=[f for f in plan.get('inventory_feedback',[]) if f['reason']!='used']
    feedback=' Unused stock: '+ '; '.join(catalog['foods'][f['ingredient']]['aliases'][0]+': '+usage_reason(f) for f in unused)+'.' if unused else ''
    return result("planned",f"Planned {request['days']} single-person lunches. Input amounts, estimated nutrition, stock reservation and purchases are updated. "
                  +( "Each lunch meets your confirmed targets." if request["targets"] else "No nutrient targets were set; these are estimates only.")+feedback,True)


def _blockers(slots):
    blockers = slots.get("unsupported_constraints",[])[:]
    if slots["people"]!=1: blockers.append("Only one person is supported")
    if slots["meal_type"]!="lunch": blockers.append("Only lunch is supported")
    if slots["max_minutes"] is not None: blockers.append("Cooking times have not been verified; explicitly withdraw the time cap to proceed")
    if slots.get("preference_amount"):
        blockers.append("Desired intake grams are not owned inventory. Confirm stock or explicitly withdraw the desired-amount condition")
    return blockers


def usage_reason(row):
    if row.get('eligible_count_scope')=='bounded_request_candidates' and row['reason']=='filtered_out':
        return 'no main in this bounded search passed the conditions; other repository recipes may exist'
    return {'zero_stock':'available quantity is zero','no_catalog_recipe':'no recipe in this catalog uses this food',
            'filtered_out':'no main/selected-side combination passes the current filters and targets',
            'not_selected':'eligible recipes exist but another combination ranked higher; request inclusion to require its use',
            'used':'scheduled in the plan'}[row['reason']]
