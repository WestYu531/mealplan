"""Atomic, version-bound M4 artifacts; ordinary M3 plans are untouched."""
from datetime import datetime
import json
import os
from pathlib import Path
import re
import tempfile

from .meal_prep import validate_prep_plan
from .meal_prep_data import load_prep_library
from .quantified import GRAM_FIELDS, display_number


def prep_session_path(root,name):
    if not isinstance(name,str) or not re.fullmatch(r'[A-Za-z0-9_-]{1,64}',name):raise ValueError('Invalid prep conversation name.')
    return Path(root)/'data/processed/meal-prep-sessions'/(name+'.json')


def load_prep_state(root,name):
    from .meal_prep_conversation import fresh_prep_state
    path=prep_session_path(root,name)
    if not path.exists():return fresh_prep_state()
    state=json.loads(path.read_text())
    required=set(fresh_prep_state())
    if (not isinstance(state,dict) or not required<=state.keys() or state['schema_version']!='mealprep-session-1'
            or not isinstance(state['draft'],dict) or not isinstance(state['items'],list)
            or not isinstance(state['messages'],list) or any(not isinstance(m,dict) or m.get('role') not in ['user','assistant'] or not isinstance(m.get('text'),str) for m in state['messages'])):
        raise ValueError('Invalid prep conversation; start a new conversation.')
    if state.get('plan'):
        catalog,library=load_prep_library(root,state['plan']);validate_prep_plan(state['plan'],catalog,library)
    return state


def render_prep_plan(plan,catalog):
    lines=['# Five-workday lunch preparation plan','',plan['assessment'],'',
        'Inventory is reserved, not physically deducted. Nutrition is estimated from edible input weights.',
        '', '| Day | Eat at | Meal | Storage | Prep group |','|---|---|---|---|---|']
    for meal,handling in zip(plan['meals'],plan['daily_handling']):
        lines.append('| '+' | '.join([str(meal['day']),handling['eat_at'],meal['title'],handling['storage'],handling['prep_session_id']])+' |')
    lines+=['','## Per-lunch components and estimates','']
    for meal in plan['meals']:
        lines += [f"### Day {meal['day']} — {meal['title']}",', '.join(k+'='+display_number(v) for k,v in meal['nutrition'].items())]
        for component in meal['components']:
            from .provenance import component_sources
            lines+=['- '+component['role']+': '+component['title']+' — '+', '.join(catalog['foods'][k]['aliases'][0]+' '+display_number(v)+' g' for k,v in component['ingredients_g'].items())]
            lines+=['  '+line for line in component_sources(component)]
    for session in plan['prep_sessions']:
        lines+=['',f"## {session['id']} — {session['window_start']} to {session['window_end']}",
            'This is the supplied preparation window. Completion within it is not verified; no task times or simultaneous device capacity are inferred.']
        lines += [f'{i}. {t}' for i,t in enumerate(session['ordered_tasks'],1)]
        lines+=['',session['cooling']]
        for batch in [b for b in plan['batches'] if b['session_id']==session['id']]:
            lines+=['',f"### {batch['id']} — {batch['title']}",batch['execution'],
                'Individual cooking runs: '+str(batch['portion_runs'])+'; serves lunch days '+', '.join(map(str,batch['days'])),
                'Combined input amounts: '+', '.join(catalog['foods'][k]['aliases'][0]+' '+display_number(v)+' g' for k,v in batch['total_ingredients_g'].items()),
                'Input amounts for EACH individual run: '+', '.join(catalog['foods'][k]['aliases'][0]+' '+display_number(v)+' g' for k,v in batch['per_run_ingredients_g'].items())]
            if batch.get('rice_handling'):lines+=[batch['rice_handling']]
            lines += [f'{i}. {step}' for i,step in enumerate(batch['per_run_steps'],1)]
    lines+=['','## Portion labels and daily handling','']
    for row in plan['daily_handling']:
        lines += [f"- Day {row['day']}: eat {row['eat_at']}; {row['storage']} at {row['cold_storage_c']} C or below; prepared in {row['prep_session_id']}.",
            f"  Age is conservatively counted from {row['age_anchor']}, the start of preparation ({row['conservative_age_hours']} h).",
            '  '+row['take_from_storage'],'  '+row['reheat']]
        if row.get('rice_handling'):lines+=['  '+row['rice_handling']]
    lines+=['','## Combined inventory and purchases (edible input g)','',
        '| Food | Required | Available | Reserved | Purchase | Remaining |','|---|---:|---:|---:|---:|---:|']
    lines+=['| '+' | '.join([r['label'],*[display_number(r[k]) for k in GRAM_FIELDS]])+' |' for r in plan['ingredient_balance']]
    for session in plan['prep_sessions']:
        lines+=['','### Purchases for '+session['id']]
        lines+=['- '+catalog['foods'][r['ingredient']]['aliases'][0]+': '+display_number(r['purchase_g'])+' g' for r in session['ingredient_requirements'] if r['purchase_g']!='0']
    lines+=['','## Conditions and limitations','']+['- '+s for s in plan['warnings']]
    lines+=['','## Safety and quality sources','']+[f"- [{s['title']}]({s['url']}) — checked {s['checked_on']}. {s['notes']}" for s in plan['guidance']['sources']]
    lines+=['','The 72-hour chilled planning bound is a conservative project policy, not an official replacement for the general three-to-four-day guidance.','',
        '## Ingredient nutrient references','']
    for key in sorted({k for m in plan['meals'] for k in m['ingredients_g']}):
        food=catalog['foods'][key];lines += [f"- [{food['label']} — FDC {food['fdc_id']}]({food['source_url']})"]
    return '\n'.join(lines)+'\n'


def save_prep_plan(root,plan,catalog,library):
    validate_prep_plan(plan,catalog,library)
    name=datetime.now().strftime('%Y%m%d-%H%M%S-%f');parent=Path(root)/'data/processed/meal-prep-plans'
    parent.mkdir(parents=True,exist_ok=True);destination=parent/name
    with tempfile.TemporaryDirectory(prefix='.prep-plan-',dir=parent) as temporary:
        stage=Path(temporary)
        (stage/'plan.json').write_text(json.dumps(plan,ensure_ascii=False,indent=2,allow_nan=False)+'\n')
        (stage/'menu.md').write_text(render_prep_plan(plan,catalog))
        os.rename(stage,destination)
    return name,destination


def load_prep_plan(root,name):
    if not isinstance(name,str) or not re.fullmatch(r'\d{8}-\d{6}-\d{6}',name):raise ValueError('Invalid prep plan identifier.')
    plan=json.loads((Path(root)/'data/processed/meal-prep-plans'/name/'plan.json').read_text())
    catalog,library=load_prep_library(root,plan)
    return validate_prep_plan(plan,catalog,library)
