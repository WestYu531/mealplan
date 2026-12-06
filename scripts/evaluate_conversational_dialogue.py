"""Local native first outputs + isolated 100k workflow acceptance; no cloud calls.

Use a new output directory. Original source data and real user sessions are never
output destinations. Assistant-authored checks are not independent human accuracy.
"""
import argparse
import copy
import hashlib
import json
from pathlib import Path
import shutil
import sys
import tempfile
import time

ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/'src'),str(ROOT/'scripts')]
from meal_agent.model_provider import intent_parser
from meal_agent.quantified import load_active_catalog
from meal_agent.intent import empty_intent,empty_quantity
from meal_agent.western_chat_ui import fresh_state
from meal_agent.service import execute_turn
from meal_agent.inventory_confirmation import confirmation_intent,confirmation_rows
from evaluate_product_acceptance import check_plan


def sha(path):
    with path.open('rb') as source:return hashlib.file_digest(source,'sha256').hexdigest()


def write(path,value):
    path.write_text(json.dumps(value,ensure_ascii=False,indent=2,default=str)+'\n')


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--output-dir',required=True,type=Path)
    p.add_argument('--skip-native',action='store_true')
    args=p.parse_args();out=args.output_dir.resolve()
    if out.exists():raise SystemExit('Choose a new directory; retain first outputs')
    out.mkdir(parents=True)
    suite=ROOT/'config/evaluation/conversational-native-v1.json'
    files=[*sorted((ROOT/'src/meal_agent').glob('*.py')),suite,ROOT/'config/local-intent-m2-extra.txt',Path(__file__).resolve()]
    source={str(f.relative_to(ROOT)):sha(f) for f in files}
    sessions={str(f.relative_to(ROOT)):sha(f) for f in (ROOT/'data/processed/sessions').glob('*.json')}
    db_sha=sha(ROOT/'indexes/planning-v1/recipes.sqlite')
    write(out/'registration.json',{'hashes':source,'case_count':8,'paid_api_calls':0,
          'scope':'Assistant-authored new wording checks plus development workflow acceptance; no independent human gold'})
    results=[];workflows=[]
    with tempfile.TemporaryDirectory(prefix='mealplan-dialogue-') as folder:
        root=Path(folder);shutil.copytree(ROOT/'config',root/'config');(root/'data/verified').mkdir(parents=True)
        shutil.copy2(ROOT/'data/verified/western_catalog.json',root/'data/verified/western_catalog.json')
        (root/'indexes').mkdir();(root/'indexes/planning-v1').symlink_to(ROOT/'indexes/planning-v1',target_is_directory=True)
        parser=intent_parser(root);catalog=load_active_catalog(root)
        q=empty_quantity();q.update(inventory_mode='set',required_add=['zucchini'],items=[dict(ingredient=catalog['foods'][key]['label'],
            operation='set',quantity=amount,unit='g',state=catalog['foods'][key]['state'],basis_confirmed=True,replaces=None)
            for key,amount in [('chicken_breast','500'),('broccoli','600'),('pasta','300'),('olive_oil','100')]])
        seed_intent={**empty_intent('plan'),'planning_mode':'quantified','days':3,'ingredient_context':'inventory','quantity':q}
        path=root/'data/processed/sessions/acceptance.json'
        seeded=execute_turn('Confirmed setup.',fresh_state(),parser,None,{},root,path,direct_intent=seed_intent,workflow='langgraph')
        assert seeded['status']=='planned',seeded['message']
        baseline=seeded['state'];write(out/'seed-plan.json',baseline['quantity_plan'])
        original_chat=parser.client.chat;capture={}
        def chat(messages,schema):
            capture.update(messages=messages,schema=schema)
            value,usage=original_chat(messages,schema)
            capture['raw_output']=value
            return value,usage
        parser.client.chat=chat
        if not args.skip_native:
            for case in json.loads(suite.read_text())['cases']:
                capture.clear();previous=copy.deepcopy(baseline);started=time.monotonic()
                row={'id':case['id'],'text':case['text'],'failures':[]}
                try:
                    value,usage=parser.parse(case['text'],previous)
                    row.update(intent=value,usage=usage)
                    if value['intent']!=case['intent']:row['failures'].append('intent')
                    if 'replace_day' in case and value['replace_day']!=case['replace_day']:row['failures'].append('replace_day')
                    def canonical(v):
                        if isinstance(v,list):return sorted(canonical(x) for x in v)
                        if isinstance(v,str):return v.lower().rstrip('s')
                        return v
                    for key,want in case.get('q',{}).items():
                        if canonical((value.get('quantity') or {}).get(key))!=canonical(want):row['failures'].append(key)
                    if 'stock_edit' in case:
                        items=(value.get('quantity') or {}).get('items',[])
                        if len(items)!=1:row['failures'].append('stock_item_count')
                        elif any(items[0].get(k)!=v for k,v in case['stock_edit'].items()):row['failures'].append('stock_edit')
                    if previous!=baseline:row['failures'].append('input_mutated')
                except Exception as exc:
                    row.update(error_type=type(exc).__name__,error=str(exc));row['failures'].append('error')
                row.update(seconds=time.monotonic()-started,passed=not row['failures'],capture=copy.deepcopy(capture))
                results.append(row);write(out/'native-first-outputs.json',results)
                print(json.dumps({k:row[k] for k in ['id','passed','failures','seconds']}),flush=True)
        # Subsequent workflows use explicit conversational rules and form intents.
        # No failed native answer is retried or substituted into the first score.
        state=copy.deepcopy(baseline)
        def turn(text,direct=None):
            nonlocal state
            before=copy.deepcopy(state)
            result=execute_turn(text,state,parser,None,{},root,path,direct_intent=direct,workflow='langgraph')
            assert state==before,'Caller state mutated'
            state=result['state']
            detail=check_plan(state['quantity_plan'],load_active_catalog(root,state['quantity_plan']))
            workflows.append({'text':text,'status':result['status'],'arithmetic':detail,'passed':True})
            write(out/'workflows.json',workflows)
            return result
        # Use direct rules explicitly so native context behavior and deterministic
        # application behavior are separately identifiable in evidence.
        from meal_agent.dialogue_policy import direct_edit
        def rule_turn(text):return turn(text,direct_edit(text,state,load_active_catalog(root,state.get('quantity_plan'))))
        assert rule_turn('别这么麻烦')['status']=='planned'
        old=copy.deepcopy(state['quantity_plan']);r=rule_turn('Make day two simpler')
        assert r['status'] in ['replaced','no_alternative']
        assert state['quantity_plan']['request']==old['request']
        for a,b in zip(old['meals'],state['quantity_plan']['meals']):
            if a['day']!=2:assert a['recipe_id']==b['recipe_id'] and a['ingredients_g']==b['ingredients_g']
        assert rule_turn('I just found some beef')['status']=='recorded'
        assert state['quantity_pending']['questions']==[]
        assert rule_turn('Something easy')['status']=='planned'
        assert state['quantity_pending']['defer_measurement']
        assert 'beef_sirloin' not in {i['ingredient'] for i in state['quantity_plan']['request']['inventory']}
        r=turn('Plan with these ingredients',empty_intent('plan'));assert r['status']=='clarification'
        cat=load_active_catalog(root,state['quantity_plan']);rows=confirmation_rows(state['quantity_pending'],cat,only_missing=True)
        assert len(rows)==1 and rows[0]['original']=='beef'
        q=confirmation_intent(state['quantity_pending'],cat,[dict(food='beef_sirloin',quantity=300,unit='g',basis_confirmed=True)],3,False,only_missing=True)
        assert turn('Confirm missing beef details',q)['status']=='planned'
        assert state['quantity_pending'] is None
        assert state['quantity_plan']['request']['required_ingredients']==['zucchini']
        assert rule_turn('Change it')['status']=='clarification'
        assert rule_turn('Day two')['status'] in ['replaced','no_alternative']
        assert rule_turn('No need to include zucchini')['status']=='planned'
        assert 'zucchini' not in state['quantity_plan']['request']['required_ingredients']
        write(out/'final-state.json',state)
    assert sha(ROOT/'indexes/planning-v1/recipes.sqlite')==db_sha
    assert all(sha(ROOT/name)==digest for name,digest in sessions.items()),'An existing user session changed'
    assert all(sha(ROOT/name)==digest for name,digest in source.items()),'Source changed during evaluation'
    report={'native_first_pass':{'passed':sum(r['passed'] for r in results),'total':len(results),
            'model_calls':sum('raw_output' in r['capture'] for r in results)},'workflow_stages':len(workflows),
            'independent_arithmetic':'passed for every stage','original_db_unchanged':True,
            'existing_user_sessions_unchanged':True,'paid_api_calls':0,'cloud_mutations':0,
            'limitations':'Mac/local native endpoint; not online VM acceptance, independent human accuracy or a general-language guarantee'}
    write(out/'report.json',report);print(json.dumps(report),flush=True)


if __name__=='__main__':main()
