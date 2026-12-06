"""Qualify the narrow M1 extraction protocol; no application dispatch or paid API."""
import argparse
import hashlib
import json
from pathlib import Path
import statistics
import sys
import time

ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/'src'),str(ROOT/'scripts')]
from meal_agent.local_llm import LocalOllama
from meal_agent.local_intent_probe import PROBE_SCHEMA,probe_messages,compile_probe
from meal_agent.intent import empty_quantity
from evaluate_local_model_m1 import check_intent,check_unrequested_changes,write,sha


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output-dir',type=Path,required=True)
    parser.add_argument('--fresh-contract',type=Path)
    parser.add_argument('--fresh-only',action='store_true')
    args=parser.parse_args();out=args.output_dir
    if out.exists():raise SystemExit('Preserve prior outputs; choose a new output directory')
    out.mkdir(parents=True)
    profile=json.loads((ROOT/'config/local-probe-m1.json').read_text())
    development=[] if args.fresh_only else json.loads((ROOT/profile['intent_cases']).read_text())['intent']
    fresh_path=args.fresh_contract or ROOT/profile['fresh_cases']
    fresh=json.loads(fresh_path.read_text())['intent']
    config=json.loads((ROOT/'config/local-model-m1.json').read_text())
    config.update(num_ctx=profile['num_ctx'],num_predict=profile['num_predict'])
    client=LocalOllama(config)
    write(out/'preregistration.json',{'config':config,'profile':profile,'development':development,'fresh':fresh,
        'script_sha256':sha(__file__),'protocol_sha256':sha(ROOT/'src/meal_agent/local_intent_probe.py'),
        'profile_sha256':sha(ROOT/'config/local-probe-m1.json'),'paid_api_calls':0,'production_provider_changed':False})
    write(out/'fresh-contract.json',{'contract':json.loads(fresh_path.read_text()),'sha256':sha(fresh_path),
        'fresh_only':args.fresh_only,'default_cases_previously_used_for_development':not bool(args.fresh_contract)})
    write(out/'preflight.json',client.preflight())
    results=[];residency=[]
    for case in [*development,*fresh]:
        messages=probe_messages(case['text'],case['seed']=='pending')
        record={'id':case['id'],'request':messages,'development':case in development}
        start=time.monotonic()
        try:
            raw,metrics=client.chat(messages,PROBE_SCHEMA)
            record.update(raw_output=raw,metrics=metrics)
            value=compile_probe(raw,case['text']);record['compiled_intent']=value;record['valid_application_schema']=True
            failures=check_intent(value,case)
            if case in development:
                failures+=check_unrequested_changes(value,case)
            else:
                q=value.get('quantity') or empty_quantity()
                failures += ['unrequested_quantity:'+k for k,v in empty_quantity().items() if k not in case['neutral_allowed'] and q.get(k)!=v]
                for item in q['items']:
                    if item['state'] is not None or item['basis_confirmed'] or item['replaces'] is not None:failures.append('invented_input_form')
            record.update(failures=failures,passed=not failures)
        except Exception as exc:
            record.update(passed=False,error_type=type(exc).__name__,error=str(exc),wall_seconds=round(time.monotonic()-start,3))
        write(out/(case['id']+'.json'),record)
        results.append({k:v for k,v in record.items() if k not in ['request','raw_output','compiled_intent']})
        residency.append({'case':case['id'],**client.request('/api/ps')})
        write(out/'status.json',{'completed':len(results),'results':results})
        print(json.dumps(results[-1]),flush=True)
    write(out/'residency.json',residency)
    dev=[r for r in results if r['development']];new=[r for r in results if not r['development']]
    durations=[r['metrics']['wall_seconds'] for r in results if 'metrics' in r]
    passed=all(r.get('valid_application_schema') for r in results) and (not dev or sum(r['passed'] for r in dev)>=7) and all(r['passed'] for r in new)
    summary={'status':'passed' if passed else 'needs_follow_up','scope':profile['scope'],
        'development_passed':sum(r['passed'] for r in dev),'development_total':len(dev),
        'fresh_passed':sum(r['passed'] for r in new),'fresh_total':len(new),
        'valid_application_schemas':sum(bool(r.get('valid_application_schema')) for r in results),
        'cold_request_seconds':durations[0] if durations else None,
        'median_seconds':statistics.median(durations) if durations else None,'max_seconds':max(durations) if durations else None,
        'paid_api_calls':0,'production_migration_complete':False,'independent_human_evaluation':False,'results':results}
    summary['default_cases_previously_used_for_development']=not bool(args.fresh_contract)
    write(out/'summary.json',summary);print(json.dumps(summary),flush=True)
    client.unload()
    if not passed:raise SystemExit(1)


if __name__=='__main__':main()
