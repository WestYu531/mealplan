"""Persist a stated purpose separately from user-confirmed lunch constraints."""
import copy
from decimal import Decimal, ROUND_CEILING, ROUND_FLOOR
import re

GOAL_QUESTION = ('Your goal is saved. Your menu has not been changed for this goal yet. '
                 'Choose your goal above; provide just sex, age, height and weight for automatic lunch suggestions. Eat well needs no profile.')


def mentions_fat_loss(text):
    if re.search(r"^(?:what (?:is|does)|explain|define)\b|什么是|解释.*减(?:脂|肥)",text.strip(),re.I):return False
    if re.search(r"not (?:trying|planning|aiming) to lose (?:fat|weight)",text,re.I):return False
    if re.search(r"(?:do not|don't|not|no longer)\s+(?:want to\s+)?(?:lose (?:weight|fat)|losing (?:weight|fat)|fat.loss)|不(?:想|要).*减(?:脂|肥)",text,re.I):
        return False
    return bool(re.search(r'\b(?:los(?:e|ing) (?:body )?(?:fat|weight)|fat[ -]loss|weight[ -]loss)\b|减脂|减肥',text,re.I))


def mentioned_goal(text):
    if mentions_fat_loss(text):
        if re.search(r'\b(?:build|gain) muscle\b|maintain (?:my )?weight|增肌|维持体重',text,re.I):return None
        return 'fat_loss'
    if re.search(r"\b(?:not|don't|do not|no longer)\b|不想|不要",text,re.I):return None
    if re.search(r'\b(?:maintain (?:my )?weight|weight maintenance|keep my weight)\b|维持体重|保持体重',text,re.I):return 'maintenance'
    if re.search(r'\b(?:build|gain) muscle\b|增肌',text,re.I):return 'muscle_gain'
    if re.fullmatch(r'(?:i (?:just )?want to |just )?(?:eat well|no specific goal)|好好吃饭|没有目标',text.strip().strip('.!?。！？'),re.I):return 'eat_well'
    return None


def standalone_goal(text):
    if not mentioned_goal(text):return False
    if re.fullmatch(r'(?:我想|我要|想|我的目标是)?(?:减脂|减肥|增肌|维持体重|保持体重|好好吃饭|没有目标)[，,。！! ]*(?:帮我(?:规划|安排|推荐)(?:这几天的)?午餐)?[。！! ]*',text.strip()):return True
    # A strict vocabulary shortcut cannot eat mixed food/numeric/dietary edits.
    words=re.findall(r'[a-z]+|\d+|[^\w\s,!.?\-]',text.casefold())
    allowed=set('my health purpose goal is losing fat body weight loss i want to lose help me can you could please recommend choose plan these those days day lunch lunches meals meal for some a the this week and maintain keep build gain muscle maintenance no specific just eat well'.split())
    return bool(words) and all(w in allowed for w in words)


def local_goal_intent(text,state):
    from .intent import empty_intent
    goal=state.get('health_goal') or {}
    followup=text.strip().casefold().strip('.!?。！？') in {"i don't know",'i do not know','not sure','help me choose','我不知道','帮我选'}
    if standalone_goal(text) or followup and goal.get('purpose') in ['fat_loss','maintenance','muscle_gain'] and goal.get('status')=='needs_confirmation':
        return {**empty_intent('clarify'),'planning_mode':'quantified','question':GOAL_QUESTION}
    return None


def baseline(plan):
    meals=(plan or {}).get('meals',[])
    if not meals:return None
    n=Decimal(len(meals))
    return {k:str(sum((Decimal(m['nutrition'][k]) for m in meals),Decimal(0))/n)
            for k in ['energy_kcal','protein_g']}


def comparison_proposal(goal):
    reference=goal.get('baseline')
    if not reference:return None
    # Explicit relative comparison, never a personal recommended intake.
    energy=Decimal(reference['energy_kcal']).to_integral_value(rounding=ROUND_FLOOR)
    if energy<=0:return None
    return {'energy_max':int(energy),'protein_min':int(Decimal(reference['protein_g']).to_integral_value(rounding=ROUND_CEILING))}


def update_goal(previous,outcome,text,intent):
    """Called inside the normal atomic session commit, including failed planning."""
    state=outcome['state']
    goal=copy.deepcopy(previous.get('health_goal'))
    purpose=mentioned_goal(text)
    if purpose:
        goal={'purpose':purpose,'status':'needs_confirmation',
              'baseline':baseline(previous.get('quantity_plan')),'applied_targets':None}
    if not goal or goal.get('purpose') not in ['fat_loss','maintenance','muscle_gain','eat_well']:return
    q=intent.get('quantity') or {}
    if outcome.get('quantity_changed'):
        targets=state['quantity_plan']['request']['targets']
        confirmed=any(u.get('value') is not None for u in q.get('target_updates',[]))
        profile_confirmed=goal.get('profile_apply_pending') and targets==goal.get('proposed_targets')
        if confirmed or profile_confirmed:
            if goal.get('profile_apply_pending'):
                goal['generated_bounds']=[x for x in goal.get('pending_generated_bounds',[]) if targets.get(x['nutrient'],{}).get(x['bound'])==x['value']]
                goal.pop('pending_generated_bounds',None)
                goal['profile_apply_pending']=False
            else:
                manual={(u['nutrient'],u['bound']) for u in q.get('target_updates',[])}
                goal['generated_bounds']=[x for x in goal.get('generated_bounds',[]) if (x['nutrient'],x['bound']) not in manual]
            goal.update(status='targets_applied',applied_targets=copy.deepcopy(targets))
        elif targets!=goal.get('applied_targets'):
            goal.update(status='needs_confirmation',applied_targets=None)
    if goal.get('baseline') is None and state.get('quantity_plan'):
        goal['baseline']=baseline(state['quantity_plan'])
    state['health_goal']=goal


def recover_goal(state):
    """Recover a recent pre-feature goal statement; never invent or apply targets."""
    if 'health_goal' in state:return None
    for message in reversed(state.get('messages',[])):
        if message['role']!='user':continue
        if standalone_goal(message['text']):
            recovered=copy.deepcopy(state)
            recovered['health_goal']={'purpose':mentioned_goal(message['text']),'status':'needs_confirmation',
                                     'baseline':baseline(state.get('quantity_plan')),'applied_targets':None}
            return recovered
        # Only the latest user turn can be recovered; older goals may be withdrawn.
        break
    return None


def applied_to_menu(state):
    goal=state.get('health_goal') or {}
    plan=state.get('quantity_plan') or {}
    return (goal.get('status')=='targets_applied' and (bool(goal.get('applied_targets')) or goal.get('purpose')=='eat_well')
            and goal['applied_targets']==plan.get('request',{}).get('targets'))
