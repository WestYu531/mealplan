"""Frozen self-hosted M2 extraction checks through the actual application factories."""
import argparse,copy,hashlib,json,statistics,sys,time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path[:0]=[str(ROOT/'src'),str(ROOT/'scripts')]
from meal_agent.model_provider import intent_parser,prep_parser
from meal_agent.western_chat_ui import fresh_state
from meal_agent.meal_prep_conversation import fresh_prep_state
from meal_agent.meal_prep_data import load_prep_library
from evaluate_local_model_m1 import check_intent,check_unrequested_changes,write,sha
from meal_agent.intent import empty_quantity


def seed(kind):
    state=fresh_state()
    if kind!='fresh':state['quantity_pending']={'items':[{'ingredient':'chicken breast','quantity':'500','unit':'g','state':None,'basis_confirmed':False}], 'questions':[]}
    if kind=='cod':state['quantity_pending'].update(items=[{'ingredient':'cod','quantity':'200','unit':'g','state':None,'basis_confirmed':False}],questions=['Which exact food is cod?'])
    if kind=='unit':state['quantity_pending'].update(target_units={'protein_g':{'max':None}},questions=['What is the unit for your protein maximum?'])
    if kind=='basis':state['quantity_pending'].update(awaiting_basis=['chicken_breast'],questions=['Confirm raw boneless skinless edible chicken breast input grams.'])
    return state


def extra_checks(value,case):
    failures=[];q=value.get('quantity') or {}
    if case.get('unsupported') and not value.get('unsupported_constraints'):failures.append('dropped_unsupported')
    if 'choice' in case:
        want=case['choice']
        if q.get(want['field']) not in want['values']:failures.append('wrong_choice')
    if 'component' in case:
        actual=q.get('replacement_component') or {};want=case['component']
        if actual.get('role')!=want['role'] or actual.get('id') not in want['values']:failures.append('wrong_component')
    for key,want in case.get('updates',{}).items():
        actual=value['updates'][key]
        if (sorted(actual) if isinstance(actual,list) else actual)!=(sorted(want) if isinstance(want,list) else want):failures.append('update:'+key)
    return failures


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--output-dir',type=Path,required=True);a=p.parse_args();out=a.output_dir
    if out.exists():raise SystemExit('Choose a new output directory; preserve all first responses')
    out.mkdir(parents=True)
    contract=json.loads((ROOT/'config/evaluation/local-runtime-m2.json').read_text())
    base=json.loads((ROOT/'config/evaluation/local-model-m1.json').read_text())['intent']+json.loads((ROOT/'config/evaluation/local-model-m1-holdout.json').read_text())['intent']
    ordinary=base+contract['ordinary'];catalog,library=load_prep_library(ROOT)
    write(out/'preregistration.json',{'contract':contract,'regression_cases':base,'sha256':{str(f.relative_to(ROOT)):sha(f) for f in [ROOT/'config/evaluation/local-runtime-m2.json',ROOT/'src/meal_agent/local_parsers.py',ROOT/'config/local-intent-m2-extra.txt',ROOT/'config/local-prep-m2.txt']},'paid_api_calls':0,'scope':'Assistant-authored integration development checks, not independent human accuracy'})
    results=[]
    for kind,cases,parser in [('ordinary',ordinary,intent_parser(ROOT)),('prep',contract['prep'],prep_parser(ROOT))]:
        original=parser.client.chat;recording={}
        def chat(messages,schema):
            recording['messages']=messages;recording['schema']=schema
            raw,usage=original(messages,schema);recording['wire_output']=raw;return raw,usage
        parser.client.chat=chat
        for case in cases:
            recording.clear();state=seed(case.get('seed','pending')) if kind=='ordinary' else fresh_prep_state()
            if kind=='prep':state['items']=[{'ingredient':'chicken_breast','quantity':'500','unit':'g','state':'raw','basis_confirmed':True}]
            before=copy.deepcopy(state);start=time.monotonic();row={'id':case['id'],'kind':kind,'text':case['text']}
            try:
                value,usage=parser.parse(case['text'],state) if kind=='ordinary' else parser.parse(case['text'],state,catalog,library)
                row.update(intent=value,usage=usage)
                if kind=='ordinary':
                    failures=check_intent(value,case)+extra_checks(value,case)
                    if case['id'].startswith('L'):failures+=check_unrequested_changes(value,case)
                    if 'neutral_allowed' in case:
                        q=value.get('quantity') or empty_quantity()
                        failures+=['unrequested_quantity:'+k for k,v in empty_quantity().items() if k not in case['neutral_allowed'] and q[k]!=v]
                else:
                    # Reuse field/quantity checks by adapting only the action key.
                    failures=check_intent({**value,'intent':value['action']},{**case,'checks':{}})+extra_checks(value,case)
                    failures += [k for k,v in case.get('checks',{}).items() if value.get(k)!=v]
                row.update(failures=failures,passed=not failures)
            except Exception as exc:row.update(passed=False,error_type=type(exc).__name__,error=str(exc))
            row['elapsed_seconds']=round(time.monotonic()-start,3);row['input_unchanged']=state==before
            row.update(recording);write(out/(case['id']+'.json'),row)
            results.append({k:v for k,v in row.items() if k not in ['intent','messages','schema','wire_output']})
            write(out/'status.json',{'completed':len(results),'results':results});print(json.dumps(results[-1]),flush=True)
    summary={'passed':all(r['passed'] and r['input_unchanged'] for r in results),'cases':len(results),'passed_cases':sum(r['passed'] for r in results),
        'median_seconds':statistics.median(r['elapsed_seconds'] for r in results),'paid_api_calls':0,'cloud_fallback':False,'independent_human_evaluation':False,'results':results}
    write(out/'summary.json',summary);print(json.dumps(summary),flush=True)
    if not summary['passed']:raise SystemExit(1)


if __name__=='__main__':main()
