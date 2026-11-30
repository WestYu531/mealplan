"""Five-lunch planning with conditional storage rules and reproducible batches.

This uses M3 arithmetic without widening its 1–3-day API or old plan schema.
Storage ages are conservatively anchored at the START of a preparation window.
No task duration, larger-batch capacity or freezer texture is invented.
"""
import copy
from collections import Counter
from datetime import date,datetime,timedelta,timezone
from decimal import Decimal
from zoneinfo import ZoneInfo,ZoneInfoNotFoundError

from .complete_lunch import meal_options,compose_complete,signature
from .meal_prep_data import validate_library
from .quantified import (validate_catalog,validate_request as validate_lunch,FACTORS,
                        number,text_number,make_plan,meets_targets)

BEAM_WIDTH=64
FIELDS={'first_lunch_date','lunch_time','timezone','prep_start','prep_end','second_prep_start',
    'second_prep_end','strategy','repetition','equipment','freezer','cold_chain','microwave',
    'thermometer','future_supply_confirmed','lunch'}
REPETITIONS={'variety':1,'moderate':2,'few_batches':3}


def local_datetime(value,zone):
    if not isinstance(value,str) or len(value)!=16:raise ValueError('Use a local date and time in YYYY-MM-DDTHH:MM form.')
    try:stamp=datetime.fromisoformat(value)
    except ValueError as exc:raise ValueError('Invalid local preparation date/time.') from exc
    if stamp.tzinfo is not None:raise ValueError('Use local times and the separate timezone field.')
    aware=stamp.replace(tzinfo=zone)
    if aware.astimezone(timezone.utc).astimezone(zone).replace(tzinfo=None)!=stamp:
        raise ValueError('This local time does not exist because of a clock change. Choose another time.')
    if aware.utcoffset()!=stamp.replace(tzinfo=zone,fold=1).utcoffset():
        raise ValueError('This local time is ambiguous because of a clock change. Choose another time.')
    return aware


def validate_prep_request(request,catalog):
    if not isinstance(request,dict) or set(request)!=FIELDS:
        raise ValueError('Confirm all preparation conditions; unknown or missing requirements cannot be silently ignored.')
    result=copy.deepcopy(request)
    try:
        zone=ZoneInfo(request['timezone'])
        first=date.fromisoformat(request['first_lunch_date'])
    except (ValueError,TypeError,ZoneInfoNotFoundError) as exc:
        raise ValueError('Use an ISO first-lunch date and valid IANA timezone.') from exc
    if first.weekday()!=0:raise ValueError('This release plans Monday–Friday lunches; select a Monday start date.')
    if not isinstance(request['lunch_time'],str) or len(request['lunch_time'])!=5:
        raise ValueError('Confirm the lunch time in HH:MM form.')
    eats=[local_datetime((first+timedelta(days=i)).isoformat()+'T'+request['lunch_time'],zone) for i in range(5)]
    if request['strategy'] not in ['weekend_only','split_week'] or request['repetition'] not in REPETITIONS:
        raise ValueError('Choose a supported prep strategy and repetition preference.')
    equipment=request['equipment']
    if (not isinstance(equipment,list) or not equipment or any(e not in ['hob','oven','grill_pan'] for e in equipment)
            or len(set(equipment))!=len(equipment)):
        raise ValueError('Confirm available cooking equipment: hob, oven and/or hob grill pan.')
    result['equipment']=sorted(equipment)
    for key in ['freezer','cold_chain','microwave','thermometer','future_supply_confirmed']:
        if type(request[key]) is not bool:raise ValueError('Confirm '+key.replace('_',' ')+' explicitly.')
    if not all(request[k] for k in ['cold_chain','microwave','thermometer']):
        raise ValueError('This hot-lunch workflow requires a confirmed cold chain during transport/at work, a microwave and a food thermometer. These conditions were not relaxed.')
    start=local_datetime(request['prep_start'],zone);end=local_datetime(request['prep_end'],zone)
    if not start<end<=eats[0] or (eats[0].astimezone(timezone.utc)-start.astimezone(timezone.utc)).total_seconds()>7*86400:
        raise ValueError('The first prep window must finish before Monday lunch and start within the preceding seven days.')
    if request['strategy']=='split_week':
        a=local_datetime(request['second_prep_start'],zone);b=local_datetime(request['second_prep_end'],zone)
        if not end<a<b<=eats[-1] or b<=eats[0]:raise ValueError('The later prep window must follow the first and finish between Monday lunch and Friday lunch.')
        if not request['future_supply_confirmed']:
            raise ValueError('Confirm that later-session ingredients will be usable on that cooking date, using fresh supply or the linked raw-food handling guidance. Cooked-leftover limits do not apply to raw stock.')
    elif request['second_prep_start'] is not None or request['second_prep_end'] is not None:
        raise ValueError('Weekend-only mode cannot silently ignore a second preparation window.')
    lunch=validate_lunch(request['lunch'],catalog)
    if lunch['days']!=1 or not lunch.get('complete_lunch'):raise ValueError('The prep workflow requires a one-lunch M3 template; it generates five dated meals separately.')
    result['lunch']=lunch
    return result


def storage_schedule(request,library):
    zone=ZoneInfo(request['timezone']);first=date.fromisoformat(request['first_lunch_date'])
    sessions=[{'id':'prep-1','start':local_datetime(request['prep_start'],zone),'end':local_datetime(request['prep_end'],zone)}]
    if request['strategy']=='split_week':sessions.append({'id':'prep-2','start':local_datetime(request['second_prep_start'],zone),'end':local_datetime(request['second_prep_end'],zone)})
    rows=[];limit=library['guidance']['policy']['project_fridge_max_hours']
    for i in range(5):
        eaten=local_datetime((first+timedelta(days=i)).isoformat()+'T'+request['lunch_time'],zone)
        eligible=[s for s in sessions if s['end']<=eaten]
        if not eligible:raise ValueError('No prep session finishes before this lunch.')
        session=eligible[-1]
        hours=(eaten.astimezone(timezone.utc)-session['start'].astimezone(timezone.utc)).total_seconds()/3600
        mode='refrigerated' if hours<=limit else 'frozen'
        if mode=='frozen' and not request['freezer']:
            raise ValueError(f"Lunch day {i+1} falls {hours:g} hours after the earliest possible cooking time, beyond the project's {limit}-hour chilled bound. Enable a freezer or move/add a preparation window; the saved plan is retained.")
        rows.append({'day':i+1,'eat_at':eaten.isoformat(),'prep_session_id':session['id'],
            'age_anchor':session['start'].isoformat(),'conservative_age_hours':text_number(number(hours)),
            'storage':mode,'cold_storage_c':-18 if mode=='frozen' else 4,
            'take_from_storage':'Keep frozen until microwave reheating; thawing is not required and no thaw duration is guessed.' if mode=='frozen' else 'Keep refrigerated until transport; maintain the cold chain through lunch.',
            'reheat':'Use a microwave-safe covered, vented container. Stir/rotate for even heating, allow standing time and check at least 74 C in several places with a food thermometer. Bring any sauce, soup or gravy to a rolling boil.',
            'source_ids':['FS_STEPS','FS_STORAGE','FS_LEFTOVERS']})
    if request['strategy']=='split_week' and len({r['prep_session_id'] for r in rows})!=2:
        raise ValueError('Both preparation sessions must supply at least one lunch; adjust the later window.')
    return sessions,rows


def eligibility(meal,request,library):
    reviews={r['id']:r for r in library['reviews']}
    return all(c['recipe_id'] in reviews and reviews[c['recipe_id']]['eligible_for_m4']
        and set(reviews[c['recipe_id']]['required_equipment'])<=set(request['equipment']) for c in meal['components'])


def candidates(catalog,request,library):
    allowed={r['id'] for r in library['reviews'] if r['eligible_for_m4']}
    lunch=request['lunch'];output=[]
    for recipe in catalog['recipes']:
        if recipe['role']!='protein_dish' or recipe['id'] not in allowed:continue
        if lunch.get('protein_groups') and recipe['group'] not in lunch['protein_groups']:continue
        for factor in FACTORS if lunch['allow_portion_adjustment'] else ('1',):
            output.extend(m for m in meal_options(recipe,factor,catalog,lunch) if eligibility(m,request,library))
    return sorted(output,key=signature)


def batch_key(component,session_id):
    return (session_id,component['recipe_id'],component['portion_factor'])


def build_batches(meals,request,library):
    sessions,schedule=storage_schedule(request,library)
    reviews={r['id']:r for r in library['reviews']};groups={}
    rice_foods=set(library['guidance']['policy'].get('rice_food_ids',[]))
    rice_instruction='After each rice cooking run, portion into shallow containers and refrigerate/freeze promptly within one hour. Do not wait for other cooking to finish. Reheating cannot rescue improperly stored rice; discard rice left out too long.'
    for meal,storage in zip(meals,schedule):
        if set(meal['ingredients_g']) & rice_foods:
            storage['rice_handling']=rice_instruction
            storage['source_ids']+=['USU_RICE','UCCE_RICE']
        for component in meal['components']:
            key=batch_key(component,storage['prep_session_id'])
            row=groups.setdefault(key,{'session_id':key[0],'recipe_id':key[1],'portion_factor':key[2],
                'title':component['title'],'role':component['role'],'days':[],
                'per_run_ingredients_g':copy.deepcopy(component['ingredients_g']),
                'per_run_steps':component['steps'][:],'required_equipment':reviews[key[1]]['required_equipment'][:],
                'reference':copy.deepcopy(component['reference'])})
            if row['per_run_ingredients_g']!=component['ingredients_g']:raise ValueError('Different portions cannot be merged as identical cooking runs.')
            row['days'].append(meal['day'])
    batches=[]
    for index,key in enumerate(sorted(groups),1):
        row=groups[key];count=len(row['days'])
        row.update(id=f'B{index:03}',portion_runs=count,servings_per_run=1,
            total_ingredients_g={k:text_number(number(v)*count) for k,v in row['per_run_ingredients_g'].items()},
            duration_minutes=None,multi_serving_capacity_verified=False,
            execution='Weigh and label the total ingredients, divide into the listed per-run inputs, then repeat the per-run method. No larger-batch cook time or equipment capacity is claimed. Chill each cooked portion promptly; do not wait for the entire session to finish.')
        if set(row['per_run_ingredients_g']) & rice_foods:
            row.update(cool_within_minutes=60,rice_handling=rice_instruction,cooling_source_ids=['USU_RICE','UCCE_RICE'])
        batches.append(row)
    remaining={i['ingredient']:number(i['quantity']) for i in request['lunch']['inventory']}
    session_rows=[]
    for session in sessions:
        assigned=[b for b in batches if b['session_id']==session['id']]
        total={}
        for batch in assigned:
            for key,value in batch['total_ingredients_g'].items():total[key]=total.get(key,Decimal(0))+number(value)
        balance=[]
        for key,value in sorted(total.items()):
            used=min(value,remaining.get(key,Decimal(0)));remaining[key]=remaining.get(key,Decimal(0))-used
            balance.append({'ingredient':key,'required_g':text_number(value),'from_stock_g':text_number(used),'purchase_g':text_number(value-used)})
        session_rows.append({'id':session['id'],'window_start':session['start'].isoformat(),
            'window_end':session['end'].isoformat(),'duration_feasibility_verified':False,
            'ingredient_requirements':balance,'batch_ids':[b['id'] for b in assigned],
            'ordered_tasks':['Set out labelled shallow containers and clean tools. Keep produce/ready-to-eat foods separate from raw proteins; clean equipment between them.',
                *[b['id']+': '+b['title']+f" — {b['portion_runs']} individual cooking run(s); portion and chill after each run." for b in assigned],
                'Label each component with its preparation window and eating date; follow each day’s refrigerated/frozen instructions.'],
            'cooling':'Immediately after each cooking run, divide into shallow containers and refrigerate or freeze promptly, within two hours (one hour above 32 C). Do not cool on the counter to room temperature or hold earlier portions until the session ends.',
            'source_ids':['FS_STEPS','FS_STORAGE','FS_LEFTOVERS']})
    for session in session_rows:
        if any(b.get('rice_handling') for b in batches if b['session_id']==session['id']):
            session['cooling']=rice_instruction+' General instructions for the other components: '+session['cooling']
            session['source_ids']+=['USU_RICE','UCCE_RICE']
    return batches,session_rows,schedule


def make_prep_plan(meals,request,catalog,library):
    flat={**request['lunch'],'days':5}
    result=make_plan(meals,flat,catalog)
    result.update(schema_version='mealprep-plan-1',request=copy.deepcopy(request),
        prep_library_sha256=library['library_sha256'],
        assessment='Project-screened document-based prototype; recipes, freezer texture and preparation duration remain untested.',
        guidance=copy.deepcopy(library['guidance']),selection_method='bounded_beam_no_global_optimum_claim')
    batches,sessions,schedule=build_batches(result['meals'],request,library)
    result.update(batches=batches,prep_sessions=sessions,daily_handling=schedule,
        warnings=['Nutrition uses ingredient-input estimates, not cooked-yield or laboratory measurements.',
            'The preparation windows are supplied conditions, not a promise that all tasks fit. Larger-batch capacity and exact task durations are unknown.',
            'Initial inventory is only a reservation. In split-week mode its later-session usability must be confirmed separately; raw stock has different storage limits.'])
    if any(r['storage']=='frozen' for r in schedule):
        result['warnings']+=['Frozen taste/texture has not been tested for these project recipes. Plain pasta and boiled potato have documented freezing-quality cautions; barley-specific quality is unknown. These are separate from the conditional safety rules.']
    if any(r.get('rice_handling') for r in schedule):
        result['warnings'].append('Rice has a stricter one-hour chilling instruction from the linked extension guidance. Improperly stored rice may remain unsafe after reheating; do not treat a 74 C reheat check as a reset of its storage history.')
    return result


def validate_prep_plan(plan,catalog,library):
    validate_catalog(catalog);validate_library(library,catalog)
    if (not isinstance(plan,dict) or plan.get('schema_version')!='mealprep-plan-1'
            or plan.get('status')!='estimated' or plan.get('catalog_sha256')!=catalog['catalog_sha256']
            or plan.get('prep_library_sha256')!=library['library_sha256']):
        raise ValueError('Meal-prep plan version or library fingerprint mismatch.')
    request=validate_prep_request(plan['request'],catalog);recipes={r['id']:r for r in catalog['recipes']}
    if len(plan['meals'])!=5 or [m['day'] for m in plan['meals']]!=list(range(1,6)):
        raise ValueError('The prep plan needs exactly five ordered lunches.')
    counts=Counter(m['recipe_id'] for m in plan['meals'])
    if max(counts.values())>REPETITIONS[request['repetition']]:raise ValueError('Saved plan exceeds the confirmed repetition limit.')
    rebuilt=[];lunch=request['lunch']
    for meal in plan['meals']:
        recipe=recipes.get(meal['recipe_id'])
        if (recipe is None or recipe['role']!='protein_dish'
                or meal['portion_factor'] not in (FACTORS if lunch['allow_portion_adjustment'] else ('1',))
                or lunch.get('protein_groups') and recipe['group'] not in lunch['protein_groups']):
            raise ValueError('Unknown or disallowed prep main/portion.')
        expected=compose_complete(recipe,meal['portion_factor'],catalog,lunch,meal['component_selection'])
        if (not eligibility(expected,request,library) or not meets_targets(expected,lunch['targets'])
                or set(expected['ingredients_g']) & set(lunch['excluded'])
                or lunch['require_meat'] and not expected['contains_meat']):
            raise ValueError('Saved meal violates the prep screening, equipment or whole-lunch conditions.')
        rebuilt.append({**expected,'day':meal['day']})
    if not set(lunch.get('required_ingredients',[]))<={k for m in rebuilt for k in m['ingredients_g']}:
        raise ValueError('The saved menu omits a required ingredient.')
    expected=make_prep_plan(rebuilt,request,catalog,library)
    if set(plan)-{'history'}!=set(expected) or any(plan[k]!=v for k,v in expected.items()):
        raise ValueError('Saved menu, batch, allocation, storage dates or sources no longer reconstruct exactly.')
    if 'history' in plan and not isinstance(plan['history'],list):raise ValueError('Invalid edit history.')
    return plan


def plan_meal_prep(catalog,library,request):
    validate_catalog(catalog);validate_library(library,catalog)
    request=validate_prep_request(request,catalog)
    _,schedule=storage_schedule(request,library)
    options=candidates(catalog,request,library)
    required=set(request['lunch'].get('required_ingredients',[]));cap=REPETITIONS[request['repetition']]
    main_count=len({m['recipe_id'] for m in options})
    if main_count*cap<5 or not required<={k for m in options for k in m['ingredients_g']}:
        return {'status':'infeasible','message':'The screened prep subset has insufficient mains or required-food coverage under your equipment, repetition, exclusion, component and nutrient conditions. No conditions were relaxed.','eligible_main_count':main_count}
    stock={i['ingredient']:number(i['quantity']) for i in request['lunch']['inventory']}
    prepared=[(m,{k:number(v) for k,v in m['ingredients_g'].items()}) for m in options]
    beam=[([],{},Counter(),set(),frozenset(),Decimal(0))];pruned=False
    for day in range(5):
        next_states=[]
        for meals,need,counts,covered,batch_keys,distance in beam:
            for meal,amounts in prepared:
                if counts[meal['recipe_id']]>=cap:continue
                merged=need.copy()
                for k,v in amounts.items():merged[k]=merged.get(k,Decimal(0))+v
                coverage=covered | (required & set(amounts))
                if day==4 and coverage!=required:continue
                updated_counts=counts.copy();updated_counts[meal['recipe_id']]+=1
                groups=batch_keys|{batch_key(c,schedule[day]['prep_session_id']) for c in meal['components']}
                changed=distance+abs(number(meal['portion_factor'])-1)
                shortages=[max(v-stock.get(k,Decimal(0)),Decimal(0)) for k,v in merged.items()]
                prefix=(len(required-coverage),len(groups),changed) if request['repetition']=='few_batches' else (len(required-coverage),changed,len(groups))
                chosen=[*meals,meal]
                score=(*prefix,sum(v>0 for v in shortages),sum(shortages),tuple(signature(m) for m in chosen))
                next_states.append((score,(chosen,merged,updated_counts,coverage,groups,changed)))
        next_states.sort(key=lambda x:x[0]);pruned |= len(next_states)>BEAM_WIDTH
        beam=[s for _,s in next_states[:BEAM_WIDTH]]
        if not beam:return {'status':'search_limited' if pruned else 'infeasible','message':'The bounded prep search found no five-day menu covering all requirements. If pruned, this does not prove no solution exists. Your saved plan is retained; no conditions were relaxed.'}
    result=make_prep_plan([{**copy.deepcopy(m),'day':i} for i,m in enumerate(beam[0][0],1)],request,catalog,library)
    return validate_prep_plan(result,catalog,library)


def replace_prep_meal(catalog,library,plan,day,*,role='main',identifier=None,protein_groups=None,required_ingredients=None):
    validate_prep_plan(plan,catalog,library)
    if type(day) is not int or not 1<=day<=5 or role not in ['main','staple','vegetable_side']:
        raise ValueError('Choose a lunch day 1–5 and a supported replacement role.')
    old=plan['meals'][day-1];request=plan['request'];lunch=request['lunch']
    if role=='main':
        options=candidates(catalog,request,library)
        groups={r['id']:r['group'] for r in catalog['recipes']}
        if protein_groups is not None and (not isinstance(protein_groups,list) or any(g not in set(groups.values()) for g in protein_groups)):
            raise ValueError('Unknown replacement protein group.')
        options=[m for m in options if m['recipe_id']!=old['recipe_id'] and (not identifier or m['recipe_id']==identifier)
                 and (not protein_groups or groups[m['recipe_id']] in protein_groups)]
    else:
        key='staple_id' if role=='staple' else 'side_id'
        if old['component_selection'][key] is None:
            return {'status':'no_alternative','plan':copy.deepcopy(plan),'message':'This component is embedded in the main formulation. Change the main rather than silently removing its ingredients.'}
        possible=([r['id'] for r in catalog['lunch_composition']['staples']] if role=='staple' else [r['id'] for r in catalog['recipes'] if r['role']=='vegetable_side'])
        if identifier is not None and identifier not in possible:raise ValueError('Unknown requested prep component.')
        recipe=next(r for r in catalog['recipes'] if r['id']==old['recipe_id']);options=[]
        for choice in [identifier] if identifier else possible:
            if choice==old['component_selection'][key]:continue
            try:options.append(compose_complete(recipe,old['portion_factor'],catalog,lunch,{**old['component_selection'],key:choice}))
            except ValueError:continue
    feasible=[]
    for option in options:
        if not set(required_ingredients or [])<=set(option['ingredients_g']):continue
        meals=[{**copy.deepcopy(option),'day':day} if m['day']==day else copy.deepcopy(m) for m in plan['meals']]
        revised=make_prep_plan(meals,request,catalog,library)
        try:validate_prep_plan(revised,catalog,library)
        except ValueError:continue
        score=(sum(a!=b for a,b in zip(signature(old)[2:],signature(option)[2:])),len(revised['batches']),len(revised['shopping_list']),sum(number(i['purchase_g']) for i in revised['shopping_list']),signature(option))
        feasible.append((score,revised))
    if not feasible:return {'status':'no_alternative','plan':copy.deepcopy(plan),'message':'No screened replacement satisfies the equipment, repetition, selected components, nutrient targets and required foods. Your saved menu is retained.'}
    revised=min(feasible,key=lambda x:x[0])[1]
    change={'day':day,'role':role,'old_title':old['title'],'new_title':revised['meals'][day-1]['title']}
    revised['history']=[*copy.deepcopy(plan.get('history',[])),change]
    return {'status':'replaced','plan':revised,'change':change}
