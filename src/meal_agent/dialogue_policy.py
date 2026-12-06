"""Complete conversational edits and stage-aware questions; never infer food weights.

Rules consume whole utterances. Unrecognized/compound requests continue to the
native model. This is application routing, not a claim of model-only accuracy.
"""
import copy
import re

from .intent import empty_intent, empty_quantity
from .meal_preferences import simple_utterance

DAY = {'one':1,'first':1,'two':2,'second':2,'three':3,'third':3,'一':1,'二':2,'两':2,'三':3,'1':1,'2':2,'3':3}


def ownership_items(text):
    value = text.strip().rstrip('.!。！')
    match = re.fullmatch(r"(?:i (?:also |just )?(?:have|found|bought)|i (?:have|found) also|my pantry contains)\s+(.+)", value, re.I)
    if not match:
        match = re.fullmatch(r'(?:我(?:现在|突然发现|刚发现|家里)?(?:还)?有|家里还有|又找到)(.+)', value)
    if not match:return None
    names=re.split(r'[,，、;；]|\band\b',match[1],flags=re.I)
    if not 1 <= len(names) <= 20:return None
    items=[]
    for name in names:
        name=re.sub(r'^(?:some|a little|a piece of|a|an)\s+','',name.strip(),flags=re.I)
        name=re.sub(r'^(?:一些|一点|一块)','',name)
        weight=re.fullmatch(r'(\d+(?:\.\d+)?)\s*(kg|g|grams?|kilograms?)\s+(?:of\s+)?(.+)',name,re.I)
        if not weight:weight=re.fullmatch(r'(.+?)\s+(\d+(?:\.\d+)?)\s*(kg|g|grams?|kilograms?)',name,re.I)
        amount=unit=None
        if weight:
            if re.match(r'^\d',name):amount,unit,name=weight.groups()
            else:name,amount,unit=weight.groups()
            unit='kg' if unit.casefold().startswith(('kg','kilo')) else 'g'
        # Qualified weighing descriptions need the full native adapter, rather
        # than a shortcut that might discard a raw/cooked form or confirmation.
        if re.search(r'\b(?:raw|edible|dry|cooked|canned|frozen|boneless|skinless)\b|生重|熟重|干重',name,re.I):return None
        # Avoid swallowing another instruction, negation, quantities with unknown
        # units, pronouns, or an incomplete conditional into a food name.
        if (not re.fullmatch(r'[A-Za-z\u4e00-\u9fff][A-Za-z\u4e00-\u9fff _-]{0,99}',name)
                or re.search(r'\b(?:but|if|unless|not|no|only|without|except|plan|use|swap|replace|remove|cook|minutes?|piece|cup|it|that|them|want|need|problem|question|issue|trouble)\b|但是|不要|不吃|规划|安排|必须|分钟|问题',name,re.I)):
            return None
        items.append(dict(ingredient=name.strip(),operation='set',quantity=amount,unit=unit,state=None,basis_confirmed=False,replaces=None))
    return items


def direct_edit(text,state,catalog=None):
    clean=re.sub(r'^(?:please\s+|can you\s+|could you\s+)', '', text.strip().rstrip('.!?。！？'),flags=re.I)
    q=empty_quantity()
    simple=simple_utterance(text)
    if simple is not None:
        q['prefer_simple']=simple
        return {**empty_intent('plan'),'planning_mode':'quantified','quantity':q}
    withdrawal=re.fullmatch(r"(?:i )?(?:don't|do not) have to (?:use|include) (.+?)(?: anymore)?|no need to (?:use|include) (.+)",clean,re.I)
    cwithdrawal=re.fullmatch(r'不用(?:非得|必须)(?:吃|用)(.+?)(?:了)?',clean)
    if withdrawal or cwithdrawal:
        name=next(x for x in (withdrawal.groups() if withdrawal else cwithdrawal.groups()) if x)
        if re.search(r'\b(?:and|but|if|or|then|also)\b|[,;，；]',name,re.I):return None
        q['required_remove']=[name]
        return {**empty_intent('plan'),'planning_mode':'quantified','quantity':q}
    excluded=re.fullmatch(r"(?:i )?(?:don't|do not) want (.+?) anymore|(?:i am |i'm )tired of (.+)",clean,re.I)
    cexcluded=re.fullmatch(r'(?:我)?不想(?:再)?吃(.+?)(?:了)?',clean)
    if (excluded or cexcluded) and catalog:
        name=next(x for x in (excluded.groups() if excluded else cexcluded.groups()) if x)
        family={'chicken':{'chicken','poultry'},'鸡肉':{'chicken','poultry'},'牛肉':{'beef'},'beef':{'beef'},'fish':{'fish'},'鱼':{'fish'}}.get(name.casefold())
        if family:
            choices=[k for k,f in catalog['foods'].items() if f['group'] in family]
        else:
            from .food_lookup import lookup_foods
            choices=lookup_foods(name,catalog['foods'])
            if len(choices)!=1:return None
        if not choices or len(choices)>20:return None
        q['excluded_add']=[catalog['foods'][k]['label'] for k in choices]
        return {**empty_intent('plan'),'planning_mode':'quantified','quantity':q}
    scoped=re.fullmatch(r'(?:make|keep) (?:day (one|two|three|1|2|3)|the (first|second|third) (?:day|lunch)) (?:simple|simpler|easy|easier)',clean,re.I)
    chinese=re.fullmatch(r'第([一二三123])天(?:的午餐)?(?:做得|做|要)?简单(?:一)?点',clean)
    if scoped or chinese:
        day=next(x for x in (scoped.groups() if scoped else chinese.groups()) if x)
        q['prefer_simple']=True
        return {**empty_intent('replace'),'replace_day':DAY[day.casefold()],'planning_mode':'quantified','quantity':q}
    pending=state.get('quantity_pending') or {}
    short=re.fullmatch(r'(?:day )?(one|two|three|1|2|3)|(?:第)?([一二三123])(?:天)',clean,re.I)
    if short and pending:
        day=DAY[next(x for x in short.groups() if x).casefold()]
        if pending.get('action')=='replace' and pending.get('replace_day') is None:
            return {**empty_intent('replace'),'replace_day':day,'planning_mode':'quantified'}
        if pending.get('days') is None:
            return {**empty_intent('plan'),'days':day,'planning_mode':'quantified'}
    swap=re.fullmatch(r'(?:replace|swap|change) (?:(?:the )?(first|second|third) (?:day|lunch)|(?:lunch )?day (one|two|three|1|2|3)|this (?:dish|lunch)|it)(?: (?:with|to|for) (?:a |another )?(.+?)(?: dish| main| lunch)?)?',clean,re.I)
    cswap=re.fullmatch(r'(?:把)?(?:第([一二三123])天(?:的午餐|的主菜)?|这道菜)(?:换成|换个|换成一个|换)(.+)?',clean)
    if swap or cswap:
        groups=swap.groups() if swap else cswap.groups()
        day=next((DAY[x.casefold()] for x in groups[:-1] if x),None)
        destination=groups[-1]
        mapping={'chicken':'chicken','beef':'beef','pork':'pork','lamb':'lamb','fish':'fish','shrimp':'shrimp',
                 '鸡肉':'chicken','牛肉':'beef','猪肉':'pork','羊肉':'lamb','鱼':'fish','虾':'shrimp'}
        if destination:
            group=mapping.get(destination.casefold().strip())
            if group is None:return None
            q['replacement_groups']=[group]
        meals=(state.get('quantity_plan') or {}).get('meals',[])
        if day is None and len(meals)==1:day=meals[0]['day']
        return {**empty_intent('replace'),'replace_day':day,'planning_mode':'quantified','quantity':q}
    items=ownership_items(text)
    if items is not None:
        q.update(inventory_mode='patch',items=items)
        return {**empty_intent('plan'),'ingredient_context':'inventory','planning_mode':'quantified','quantity':q}
    return None


def presentation(text,previous,intent,outcome):
    """Defer calculation-only questions on a pure pantry update with no amounts.

    The unresolved draft remains separate from the published plan. A plan request,
    form submission or explicit weight exits this deferred stage.
    """
    pending=outcome['state'].get('quantity_pending')
    if outcome['state'].get('dialogue_conflict'):return outcome
    if (pending and pending.get('defer_measurement') and
            (intent['intent']=='replace' or (intent.get('quantity') or {}).get('prefer_simple') is not None)):
        return outcome
    items=ownership_items(text)
    if (outcome['status']=='clarification' and pending and items and
            all(i['quantity'] is None for i in items) and
            not (previous.get('quantity_pending') or {}).get('measurement_requested') and
            not pending.get('unsupported_constraints') and not pending.get('queued_swap') and
            pending.get('action')!='replace' and not (intent.get('quantity') or {}).get('target_updates')):
        pending.update(defer_measurement=True,questions=[])
        outcome['status']='recorded'
        outcome['message']='Ingredients saved; earlier foods and preferences are kept. Ask for recipe ideas, or choose Plan with these ingredients when you want quantities and nutrition.'
    elif pending:
        pending.pop('defer_measurement',None)
        pending['measurement_requested']=True
        if outcome['status']=='clarification':
            if (pending.get('action')=='replace' and pending.get('replace_day') is None or
                    pending.get('queued_swap') and pending['queued_swap'].get('day') is None):
                outcome['message']='Which lunch should I change? Choose a day below; your other conditions are kept.'
            elif any(i.get('identity_question') or i.get('quantity') is None or i.get('unit') not in ['g','kg']
                     or not i.get('basis_confirmed') or i.get('needs_total') for i in pending.get('items',[])):
                outcome['message']='Fill in only the missing ingredient details below. Confirmed foods and your other conditions are kept.'
            elif pending.get('questions'):
                outcome['message']=pending['questions'][0]
    return outcome


def missing_day_choices(pending,plan,catalog=None):
    if not pending or pending.get('defer_measurement'):return []
    if pending.get('action')=='replace' and pending.get('replace_day') is None:
        return [m['day'] for m in (plan or {}).get('meals',[])]
    if pending.get('queued_swap') and pending['queued_swap'].get('day') is None:
        return [m['day'] for m in (plan or {}).get('meals',[])]
    if pending.get('days') is None:
        if not pending.get('items'):return [1,2,3]
        if catalog is not None:
            from .inventory_confirmation import confirmation_rows
            if not confirmation_rows(pending,catalog,only_missing=True):return [1,2,3]
    return []


def apply_western_turn(previous,intent,catalog,*,handler=None):
    """An unweighed stock draft must not disable edits to the confirmed menu."""
    from .quantity_conversation import handle_quantity_intent,_slots
    handler=handler or handle_quantity_intent
    draft=previous.get('quantity_pending') or {}
    q=intent.get('quantity') or empty_quantity()
    conflict=condition_conflict(previous,intent,catalog)
    if conflict:
        updated=copy.deepcopy(previous);updated['dialogue_conflict']=conflict
        return {'status':'clarification','message':conflict['message'],'state':updated,
                'plan_changed':False,'quantity_changed':False,'change':None}
    saved_edit=(intent['intent']=='replace' or q['prefer_simple'] is not None)
    isolated=bool(previous.get('quantity_plan') and draft.get('defer_measurement') and saved_edit
                  and not q['items'] and q['inventory_mode']=='keep')
    working=copy.deepcopy(previous) if isolated else previous
    if previous.get('dialogue_conflict'):
        working=copy.deepcopy(working);working.pop('dialogue_conflict',None)
    if isolated:working['quantity_pending']=None
    outcome=handler(working,intent,catalog)
    if isolated:
        if outcome.get('quantity_changed') or outcome['status']=='no_alternative':
            retained=copy.deepcopy(draft)
            if outcome.get('quantity_changed'):
                committed=_slots(outcome['state'],catalog)
                for key in ['days','targets','target_scope','target_units','catalog_options','excluded','require_meat','allow_portion_adjustment']:
                    retained[key]=copy.deepcopy(committed[key])
            outcome['state']['quantity_pending']=retained
            outcome['message']+=' Unweighed additions remain saved separately and are not counted in this menu.'
        elif outcome['state'].get('quantity_pending'):
            outcome['state']['deferred_inventory_draft']=copy.deepcopy(draft)
    # Restore a deferred pantry draft after a day-choice follow-up completes.
    separate=previous.get('deferred_inventory_draft')
    if separate and (outcome.get('quantity_changed') or outcome['status']=='no_alternative'):
        outcome['state']['quantity_pending']=copy.deepcopy(separate)
        outcome['state'].pop('deferred_inventory_draft',None)
        outcome['message']+=' Unweighed additions remain saved separately and are not counted in this menu.'
    elif separate and outcome['status']=='cancelled':
        outcome['state'].pop('deferred_inventory_draft',None)
    return outcome


def condition_conflict(previous,intent,catalog):
    """Ask only when a new explicit request contradicts a retained hard rule."""
    plan=previous.get('quantity_plan')
    if not plan or intent['intent'] not in ['plan','replace']:return None
    q=intent.get('quantity') or empty_quantity()
    request=plan['request'];groups=request.get('protein_groups',[])
    effective=q['protein_groups'] if q['protein_groups'] is not None else groups
    group_conflict=bool(intent['intent']=='replace' and effective and q['replacement_groups']
                        and not set(q['replacement_groups'])<=set(effective))
    from .food_lookup import lookup_foods
    excluded=set(request['excluded'])
    for name in q['excluded_remove']:
        found=lookup_foods(name,catalog['foods'])
        if len(found)==1:excluded.discard(found[0])
    conflicts=[]
    for name in [*q['required_add'],*q['replacement_ingredients']]:
        found=lookup_foods(name,catalog['foods'])
        if len(found)==1 and found[0] in excluded:conflicts.append(found[0])
    if not group_conflict and not conflicts:return None
    approved=copy.deepcopy(intent);approved['quantity']=copy.deepcopy(q)
    explanations=[]
    if group_conflict:
        approved['quantity']['protein_groups']=list(dict.fromkeys([*effective,*q['replacement_groups']]))
        explanations.append('Your saved main-dish filter allows '+', '.join(effective)+', but this swap requests '+', '.join(q['replacement_groups'])+'.')
    if conflicts:
        approved['quantity']['excluded_remove'].extend(catalog['foods'][k]['label'] for k in conflicts)
        explanations.append('The requested food is on your saved exclusion list: '+', '.join(conflicts)+'.')
    return {'message':' '.join(explanations)+' Keep the existing conditions, or allow this change below?',
            'approved_intent':approved,'kind':'retained_condition_conflict'}
