"""M3 component composition with exact input arithmetic and bounded menu search.

The beam search ranks feasible menus, not prices or nutritional adequacy. If
pruning prevents finding a required-food cover, it reports search_limited.
"""
import copy
from decimal import Decimal

from .quantified import (MACROS, FACTORS, number, text_number, catalog_digest,
                        scale_recipe, meets_targets, make_plan, with_inventory_feedback)

from .inventory_priority import inventory_priority
from .meal_preferences import menu_preference_score

BEAM_WIDTH = 96


def enable_composition(catalog, policy, staples):
    result = copy.deepcopy(catalog)
    result['lunch_composition'] = {'version': 'complete-lunch-1',
        'policy': copy.deepcopy(policy), 'staples': copy.deepcopy(staples)}
    result['catalog_sha256'] = catalog_digest(result)
    validate_composition(result)
    return result


def validate_composition(catalog):
    data = catalog['lunch_composition']
    if data.get('version') != 'complete-lunch-1' or catalog.get('language') != 'en':
        raise ValueError('Unsupported lunch composition catalog.')
    policy = data['policy']
    if policy.get('certifies_balanced_lunch') is not False:
        raise ValueError('Component presence cannot certify balanced nutrition.')
    for key, minimum in policy['staple_minimum_input_g'].items():
        if key not in catalog['foods'] or number(minimum) <= 0:
            raise ValueError('Invalid staple presence rule.')
    if (number(policy['minimum_non_starchy_vegetable_input_g']) <= 0
            or not policy['non_starchy_vegetable_ids']
            or len(set(policy['non_starchy_vegetable_ids'])) != len(policy['non_starchy_vegetable_ids'])):
        raise ValueError('Invalid vegetable presence rule.')
    for key in policy['non_starchy_vegetable_ids']:
        if key not in catalog['foods'] or key in policy['staple_minimum_input_g']:
            raise ValueError('Invalid vegetable identity.')
    seen = set()
    for item in data['staples']:
        if item['id'] in seen or item['role'] != 'staple_component' or item['base_servings'] != 1 or not item['instructions']:
            raise ValueError('Invalid staple component.')
        seen.add(item['id'])
        if not item['ingredients_g'] or any(k not in policy['staple_minimum_input_g'] or number(v) <= 0 for k,v in item['ingredients_g'].items()):
            raise ValueError('Invalid staple ingredients.')
        if not any(number(v) >= number(policy['staple_minimum_input_g'][k]) for k,v in item['ingredients_g'].items()):
            raise ValueError('Staple does not meet component threshold.')
    if not seen:
        raise ValueError('No staple components.')


def presence(meal, catalog):
    policy = catalog['lunch_composition']['policy']
    quantities = meal['ingredients_g']
    staples = [k for k,v in policy['staple_minimum_input_g'].items() if number(quantities.get(k,0)) >= number(v)]
    veg = sum((number(quantities.get(k,0)) for k in policy['non_starchy_vegetable_ids']), Decimal(0))
    return {'staple_food_ids': staples, 'vegetable_input_g': text_number(veg),
            'has_staple': bool(staples),
            'has_vegetables': veg >= number(policy['minimum_non_starchy_vegetable_input_g']),
            'policy_id': policy['policy_id'], 'certifies_balanced_lunch': False}


def staple_recipe(component, catalog):
    return {'id':component['id'], 'title':component['title'], 'role':'staple_component',
        'base_servings':component['base_servings'], 'ingredients':component['ingredients_g'],
        'steps':component['instructions'],
        'reference':copy.deepcopy(component.get('reference',{'key':component['id'], 'title':'Project-authored staple formulation',
            'url':'https://github.com/WestYu531/mealplan/blob/main/config/western_recipes_en_v1/staple_components.json',
            'license_url':'https://creativecommons.org/licenses/by-sa/4.0/'})),
        'adaptation_notes':component.get('adaptation_notes',['Project-authored test portion and method; not an original-source recipe or personal intake recommendation.'])[:],
        'declared_allergens':sorted({a for k in component['ingredients_g'] for a in catalog['foods'][k]['declared_allergens']})}


def annotate_component(meal):
    meal['components'][0].update(ingredients_g=copy.deepcopy(meal['ingredients_g']),
        nutrition=copy.deepcopy(meal['nutrition']), portion_factor=meal['portion_factor'], steps=meal['steps'][:])


def merge_component(meal, extra):
    annotate_component(extra)
    meal['title'] += ' + ' + extra['title']
    for key,value in extra['ingredients_g'].items():
        meal['ingredients_g'][key] = text_number(number(meal['ingredients_g'].get(key,0))+number(value))
    for key in MACROS:
        meal['nutrition'][key] = text_number(number(meal['nutrition'][key])+number(extra['nutrition'][key]))
    meal['steps'] += [extra['title']+':', *extra['steps']]
    meal['components'] += extra['components']
    meal['declared_allergens'] = sorted(set(meal['declared_allergens'])|set(extra['declared_allergens']))


def compose_complete(recipe, factor, catalog, request, selection):
    """Reconstruct one exact saved selection; never silently choose alternatives."""
    meal = scale_recipe(recipe, factor, catalog)
    annotate_component(meal)
    if set(selection) != {'staple_id','side_id'}:
        raise ValueError('Invalid saved component selection.')
    staple_id,side_id = selection['staple_id'], selection['side_id']
    before = presence(meal,catalog)
    if staple_id:
        if before['has_staple']:
            raise ValueError('The main already has a staple; its recipe cannot be silently rewritten.')
        item = next((s for s in catalog['lunch_composition']['staples'] if s['id']==staple_id),None)
        if item is None: raise ValueError('Unknown staple component.')
        # Added components retain their declared base portion independently of
        # the main's multiplier. Their weighing instructions remain accurate.
        merge_component(meal,scale_recipe(staple_recipe(item,catalog),'1',catalog))
    if side_id:
        side = next((s for s in catalog['recipes'] if s['id']==side_id and s['role']=='vegetable_side'),None)
        if side is None: raise ValueError('Unknown vegetable component.')
        merge_component(meal,scale_recipe(side,'1',catalog))
    if request.get('side_recipe_id') and side_id != request['side_recipe_id']:
        raise ValueError('The selected side must be retained.')
    staple_choice=request.get('staple_component_id')
    if staple_choice and not before['has_staple'] and staple_choice != staple_id:
        raise ValueError('The selected staple must be retained.')
    traits=presence(meal,catalog)
    if not traits['has_staple'] or not traits['has_vegetables']:
        raise ValueError('Lunch is missing a required staple or vegetable component.')
    meal['component_selection']=copy.deepcopy(selection)
    meal['component_presence']=traits
    return meal


def meal_options(recipe, factor, catalog, request):
    base=scale_recipe(recipe,factor,catalog)
    traits=presence(base,catalog)
    staples=([None] if traits['has_staple'] else
        [request['staple_component_id']] if request.get('staple_component_id') else
        [s['id'] for s in catalog['lunch_composition']['staples']])
    sides=([request['side_recipe_id']] if request.get('side_recipe_id') else
        [None] if traits['has_vegetables'] else
        [s['id'] for s in catalog['recipes'] if s['role']=='vegetable_side'])
    if catalog.get('catalog_family')=='source_runtime_en_v1':
        # Keep user-selected components exact. Automatic additions get a small,
        # inventory-aware pool before the existing deterministic beam search.
        stock={x['ingredient'] for x in request['inventory'] if number(x['quantity'])>0}
        needed=set(request.get('required_ingredients',[]))-set(base['ingredients_g'])
        def bounded(options,kind):
            def ingredients(identifier):
                if identifier is None:return set()
                if kind=='staple':return set(next(x['ingredients_g'] for x in catalog['lunch_composition']['staples'] if x['id']==identifier))
                return set(next(x['ingredients'] for x in catalog['recipes'] if x['id']==identifier))
            ranked=sorted(options,key=lambda x:(-len(needed&ingredients(x)),-len(stock&ingredients(x)),str(x)))
            chosen=ranked[:2]
            for food in sorted(needed):
                hit=next((x for x in ranked if food in ingredients(x)),None)
                if hit is not None and hit not in chosen:chosen.append(hit)
            return chosen
        if not request.get('staple_component_id'):staples=bounded(staples,'staple')
        if not request.get('side_recipe_id'):sides=bounded(sides,'side')
    for staple in staples:
        for side in sides:
            try:
                meal=compose_complete(recipe,factor,catalog,request,{'staple_id':staple,'side_id':side})
            except ValueError:
                continue
            if (not set(meal['ingredients_g']) & set(request['excluded'])
                    and (not request['require_meat'] or meal['contains_meat'])
                    and meets_targets(meal,request['targets'])):
                yield meal


def signature(meal):
    s=meal['component_selection']
    return (meal['recipe_id'],meal['portion_factor'],s['staple_id'] or '',s['side_id'] or '')


def select_menu(groups, request, catalog):
    """Bounded deterministic beam; all returned menus satisfy every condition."""
    candidates=[m for key in sorted(groups) for m in groups[key]]
    required=set(request.get('required_ingredients',[]))
    if len(groups)<request['days'] or not required <= {k for m in candidates for k in m['ingredients_g']}:
        return {'status':'infeasible','message':'Not enough distinct complete lunches or required-food coverage under the confirmed component, exclusion and whole-lunch nutrient rules. No constraints were relaxed.'}
    stock={i['ingredient']:number(i['quantity']) for i in request['inventory'] if number(i['quantity'])>0}
    stock_priority=inventory_priority(catalog,request['inventory'])
    prepared=[(m,{k:number(v) for k,v in m['ingredients_g'].items()},abs(number(m['portion_factor'])-1)) for m in candidates]
    beam=[([],{},Decimal(0),set())]
    pruned=False
    # Required coverage and normal portions stay first; then prefer capped
    # use of existing stock before shopping convenience. This is still a
    # bounded search; no claim of global shopping optimality is made.
    main_ids=sorted(groups)
    for depth in range(request['days']):
        next_states=[];seen_menus=set()
        for meals,need,distance,covered in beam:
            last=meals[-1]['recipe_id'] if meals else ''
            for meal,amounts,delta in prepared:
                if stock:
                    # Stock-heavy prefixes may start with a later recipe ID.
                    # Allow earlier unused mains on later days; ID order must
                    # not make other chicken dishes unreachable after pruning.
                    if any(m['recipe_id']==meal['recipe_id'] for m in meals):continue
                else:
                    if meal['recipe_id'] <= last: continue
                    if sum(k>meal['recipe_id'] for k in main_ids)<request['days']-depth-1: continue
                chosen=sorted([*meals,meal],key=lambda m:m['recipe_id'])
                menu_key=tuple(signature(m) for m in chosen)
                if menu_key in seen_menus:continue
                seen_menus.add(menu_key)
                merged=need.copy()
                for key,value in amounts.items(): merged[key]=merged.get(key,Decimal(0))+value
                cover=covered | (required & set(amounts))
                if depth==request['days']-1 and cover!=required: continue
                shortages=[max(v-stock.get(k,Decimal(0)),Decimal(0)) for k,v in merged.items()]
                score=(len(required-cover),distance+delta,*stock_priority(merged),*menu_preference_score(chosen,request),sum(v>0 for v in shortages),sum(shortages),menu_key)
                next_states.append((score,(chosen,merged,distance+delta,cover)))
        next_states.sort(key=lambda x:x[0])
        pruned |= len(next_states)>BEAM_WIDTH
        beam=[state for _,state in next_states[:BEAM_WIDTH]]
        if not beam:
            return {'status':'search_limited' if pruned else 'infeasible',
                'message':('The bounded combination search found no menu covering all required foods. This does not prove the catalog has no solution. Try fewer inclusion requirements or days; the saved menu is retained.' if pruned else 'No complete lunch menu covers all required foods within the confirmed conditions. No constraints were relaxed.')}
    result=make_plan([{**copy.deepcopy(m),'day':i} for i,m in enumerate(beam[0][0],1)],request,catalog)
    result['composition_search']={'method':'deterministic_beam','width':BEAM_WIDTH,'pruned':pruned,'global_optimum_claimed':False}
    return with_inventory_feedback(result,catalog)


def replace_component(catalog, plan, day, role, identifier=None):
    from .quantified import validate_plan
    validate_plan(plan,catalog)
    if not plan['request'].get('complete_lunch') or role not in ['staple','vegetable_side']:
        raise ValueError('Component replacement requires a complete-lunch plan.')
    if type(day) is not int or not any(m['day']==day for m in plan['meals']):
        raise ValueError('Select an existing lunch day.')
    old=next(m for m in plan['meals'] if m['day']==day)
    key='staple_id' if role=='staple' else 'side_id'
    if old['component_selection'][key] is None:
        return {'status':'no_alternative','plan':copy.deepcopy(plan),'message':'This component is embedded in the main recipe. Choose a different main; I cannot remove ingredients and keep claiming the original formulation.'}
    options=([s['id'] for s in catalog['lunch_composition']['staples']] if role=='staple' else
             [r['id'] for r in catalog['recipes'] if r['role']=='vegetable_side'])
    if identifier is not None and identifier not in options:
        raise ValueError('Unknown replacement component.')
    request=plan['request']
    recipe=next(r for r in catalog['recipes'] if r['id']==old['recipe_id'])
    candidates=[]
    for choice in ([identifier] if identifier else options):
        if choice==old['component_selection'][key]: continue
        selection={**old['component_selection'],key:choice}
        try: meal=compose_complete(recipe,old['portion_factor'],catalog,request,selection)
        except ValueError: continue
        if not meets_targets(meal,request['targets']) or set(meal['ingredients_g']) & set(request['excluded']): continue
        meals=[{**meal,'day':day} if m['day']==day else copy.deepcopy(m) for m in plan['meals']]
        if not set(request.get('required_ingredients',[])) <= {k for m in meals for k in m['ingredients_g']}: continue
        revised=with_inventory_feedback(make_plan(meals,request,catalog),catalog)
        stock_score=()
        if request.get('prefer_simple'):
            need={}
            for m in revised['meals']:
                for k,v in m['ingredients_g'].items():need[k]=need.get(k,Decimal(0))+number(v)
            stock_score=inventory_priority(catalog,request['inventory'])(need)
        score=(*stock_score,*menu_preference_score([meal],request),len(revised['shopping_list']),sum(number(i['purchase_g']) for i in revised['shopping_list']),choice)
        candidates.append((score,revised))
    if not candidates:
        return {'status':'no_alternative','plan':copy.deepcopy(plan),'message':'No replacement component satisfies the saved side/staple selection, exclusions, required foods and whole-lunch nutrient bounds. Your menu is retained.'}
    result=min(candidates,key=lambda x:x[0])[1]
    return changed_plan(plan,result,day,role)


def changed_plan(previous, revised, day, kind='main'):
    old=next(m for m in previous['meals'] if m['day']==day)
    new=next(m for m in revised['meals'] if m['day']==day)
    before={i['ingredient']:number(i['purchase_g']) for i in previous['shopping_list']}
    after={i['ingredient']:number(i['purchase_g']) for i in revised['shopping_list']}
    change={'day':day,'kind':kind,'old_recipe_id':old['recipe_id'],'new_recipe_id':new['recipe_id'],
        'old_title':old['title'],'new_title':new['title'],
        'purchase_delta_g':{k:text_number(after.get(k,Decimal(0))-before.get(k,Decimal(0))) for k in sorted(before.keys()|after.keys()) if before.get(k,0)!=after.get(k,0)}}
    revised['history']=[*copy.deepcopy(previous.get('history',[])),change]
    return {'status':'replaced','plan':revised,'change':change}


def resolve_component(catalog,role,name):
    if not isinstance(name,str): return None
    values=(catalog.get('lunch_composition',{}).get('staples',[]) if role=='staple' else
        [r for r in catalog['recipes'] if r['role']=='vegetable_side'])
    return next((r['id'] for r in values if name.casefold() in [r['id'].casefold(),r['title'].casefold()]),None)
