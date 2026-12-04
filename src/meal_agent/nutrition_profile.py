"""Versioned local estimates from four explicit inputs; no LLM-made numbers."""
import copy
from decimal import Decimal,InvalidOperation,ROUND_CEILING,ROUND_FLOOR
import hashlib
import json
from pathlib import Path

POLICY_PATH=Path(__file__).resolve().parents[2]/'config/nutrition_profile_policy.json'
GOALS={'fat_loss':'Lose fat','maintenance':'Maintain weight','muscle_gain':'Build muscle','eat_well':'Eat well — no specific goal'}


def policy():return json.loads(POLICY_PATH.read_text())


def validate_profile(profile):
    if not isinstance(profile,dict) or set(profile)!={'sex','age','height_cm','weight_kg'}:
        raise ValueError('Complete sex, age, height and current weight.')
    if profile['sex'] not in ['female','male']:raise ValueError('Choose the sex parameter used by the estimation equation.')
    if type(profile['age']) is not int or not 18<=profile['age']<=78:
        raise ValueError('Automatic estimates currently support ages 18–78. You can still choose Eat well without a personal estimate.')
    result={'sex':profile['sex'],'age':profile['age']}
    for key,lo,hi in [('height_cm',100,230),('weight_kg',30,250)]:
        if isinstance(profile[key],bool):raise ValueError('Enter height in cm and weight in kg.')
        try:value=Decimal(str(profile[key]))
        except (InvalidOperation,ValueError):raise ValueError('Enter height in cm and weight in kg.')
        if not value.is_finite() or not Decimal(lo)<=value<=Decimal(hi):
            raise ValueError(f'Check {key.replace("_"," ")}; automatic estimates do not cover this value.')
        result[key]=str(value)
    return result


def estimate(profile,goal):
    if goal not in GOALS:raise ValueError('Choose a supported goal.')
    if goal=='eat_well':return None
    p=validate_profile(profile);cfg=policy();w=Decimal(p['weight_kg']);h=Decimal(p['height_cm'])
    rest=10*w+Decimal('6.25')*h-5*p['age']+(5 if p['sex']=='male' else -161)
    if rest<=0:raise ValueError('This profile is outside the automatic estimation range.')
    daily=rest*Decimal(cfg['activity_factor'])*Decimal(cfg['goal_factors'][goal])
    bmi=w/(h/100)**2
    if goal=='fat_loss' and (bmi<Decimal('18.5') or daily<Decimal(cfg['automatic_loss_daily_floor'][p['sex']])):
        raise ValueError('Automatic fat-loss estimates are unavailable for this profile. Choose Eat well, or use lunch targets supplied by a qualified professional in Advanced settings.')
    center=daily/3
    tolerance=Decimal(cfg['energy_range_fraction'])
    lower=center*(1-tolerance)
    if goal=='fat_loss':lower=max(lower,Decimal(cfg['automatic_loss_daily_floor'][p['sex']])/3)
    targets={'energy_kcal':{'min':str(lower.to_integral_value(rounding=ROUND_FLOOR)),
                            'max':str((center*(1+tolerance)).to_integral_value(rounding=ROUND_CEILING))},
             'protein_g':{'min':str((w*Decimal(cfg['protein_g_per_kg'][goal])/3).to_integral_value(rounding=ROUND_CEILING))}}
    return {'policy_version':cfg['version'],'policy_sha256':hashlib.sha256(POLICY_PATH.read_bytes()).hexdigest(),
            'profile':p,'goal':goal,'resting_energy_kcal':str(rest),'daily_energy_kcal':str(daily),
            'daily_protein_g':str(w*Decimal(cfg['protein_g_per_kg'][goal])),
            'lunch_targets':targets,'assumptions':{'activity_factor':cfg['activity_factor'],'lunch_share':'1/3','source':'explicit_project_defaults'},
            'sources':cfg['sources']}


def effective_targets(state):
    pending=state.get("quantity_pending")
    return (pending.get("targets",{}) if pending else (state.get("quantity_plan") or {}).get("request",{}).get("targets",{}))


def restored_targets(state):
    """Withdraw only unchanged auto-generated bounds; preserve manual edits."""
    targets=copy.deepcopy(effective_targets(state))
    goal=state.get('health_goal') or {}
    for item in [*goal.get('pending_generated_bounds',[]),*goal.get('generated_bounds',[])]:
        macro,bound=item['nutrient'],item['bound']
        if targets.get(macro,{}).get(bound)!=item['value']:continue
        if item['previous'] is None:targets[macro].pop(bound)
        else:targets[macro][bound]=item['previous']
        if not targets[macro]:targets.pop(macro)
    return targets


def profile_edit(state,profile,goal):
    """Prepare an explicit deterministic edit, keeping stronger manual bounds."""
    from .intent import empty_intent,empty_quantity
    if goal not in GOALS:raise ValueError('Choose a goal.')
    if (state.get('quantity_pending') or {}).get('target_scope')=='per_day':
        raise ValueError('Resolve the pending daily target scope before adding profile-based lunch estimates.')
    suggestion=estimate(profile,goal)
    base=restored_targets(state)
    for macro,bounds in base.items():
        if macro not in ['energy_kcal','protein_g','fat_g','carbohydrate_g'] or not isinstance(bounds,dict):
            raise ValueError('Resolve the existing nutrient conditions before using automatic suggestions.')
        for bound,value in bounds.items():
            try:valid=bound in ['min','max'] and Decimal(str(value)).is_finite() and Decimal(str(value))>=0
            except (InvalidOperation,ValueError,TypeError):valid=False
            if not valid:raise ValueError('Resolve the existing nutrient values before using automatic suggestions.')
            pending=state.get('quantity_pending')
            if pending and pending.get('target_units',{}).get(macro,{}).get(bound)!=('kcal' if macro=='energy_kcal' else 'g'):
                raise ValueError('Confirm the units of the existing pending nutrient targets first; they were not converted.')
    merged=copy.deepcopy(base);owned=[]
    for macro,bounds in (suggestion or {}).get('lunch_targets',{}).items():
        for bound,value in bounds.items():
            old=merged.setdefault(macro,{}).get(bound)
            value=str((max if bound=='min' else min)(Decimal(old),Decimal(value))) if old is not None else value
            if old!=value:
                owned.append({'nutrient':macro,'bound':bound,'value':value,'previous':old})
            merged[macro][bound]=value
        if Decimal(merged[macro].get('min','0'))>Decimal(merged[macro].get('max','Infinity')):
            raise ValueError('Your existing nutrient limits conflict with this suggestion. They were kept; adjust them explicitly in Advanced settings.')
    previous=effective_targets(state)
    updates=[]
    for macro in sorted(set(previous)|set(merged)):
        for bound in ['min','max']:
            new=merged.get(macro,{}).get(bound)
            if new!=previous.get(macro,{}).get(bound):
                updates.append({'nutrient':macro,'bound':bound,'value':new,'unit':('kcal' if macro=='energy_kcal' else 'g') if new is not None else None})
    if len(updates)>8:raise ValueError('Too many target changes; clear outdated pending targets first.')
    next_state=copy.deepcopy(state)
    pending=next_state.get('quantity_pending')
    if pending:
        supported={'fat loss','fat loss goal','weight loss','weight loss goal','muscle gain','muscle gain goal','weight maintenance','weight maintenance goal'}
        pending['unsupported_constraints']=[x for x in pending.get('unsupported_constraints',[]) if x.strip().casefold() not in supported]
    if suggestion:next_state['nutrition_profile']=suggestion['profile']
    next_state['health_goal']={'purpose':goal,'status':'needs_confirmation','estimate':suggestion,
                               'generated_bounds':copy.deepcopy((state.get('health_goal') or {}).get('generated_bounds',[])),
                               'pending_generated_bounds':owned,'profile_apply_pending':True,'proposed_targets':copy.deepcopy(merged),'applied_targets':None}
    q={**empty_quantity(),'target_updates':updates,'target_scope':'per_meal' if updates else None,
       'allow_portion_adjustment':True if suggestion else None}
    return next_state,{**empty_intent('plan'),'planning_mode':'quantified','quantity':q}
