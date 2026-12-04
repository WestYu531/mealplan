"""Resumable local-only food/weight annotation, with immutable request receipts.

This produces checked ingredient proposals, never a recipe qualification count.
"""
import argparse,hashlib,json,os,sys,time,zipfile
from pathlib import Path
from datetime import datetime,timezone
ROOT=Path(__file__).resolve().parents[1];sys.path[:0]=[str(ROOT/'src'),str(ROOT/'scripts')]
from pilot_local_food_completion import PROMPT
from meal_agent.local_food_estimates import validate_proposal

def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def atomic(p,value):
    t=p.with_suffix(p.suffix+'.tmp');t.write_text(json.dumps(value,ensure_ascii=False,indent=2)+'\n');t.replace(p)
def run(out,limit,batch_size):
    if out is None:
        ptr=json.loads((ROOT/'data/processed/m5-data/latest-semantic-food-candidates.json').read_text());source=ROOT/ptr['path']/'cases.json'
        out=ROOT/'data/processed/m5-data'/datetime.now(timezone.utc).strftime('local-food-job-%Y%m%dT%H%M%S%fZ');out.mkdir()
        (out/'cases.json').write_bytes(source.read_bytes())
        prompt=PROMPT+'\nProcess each independent case. Return ONLY a JSON array, one result per case. Keep each assumptions list under 25 words total and reason under 10 words. Follow declared raw/cooked project defaults. Frozen dessert topping is not salad dressing; breakfast cereal is not candy. A drained canned count weight means edible drained grams, not gross container weight.'
        (out/'prompt.txt').write_text(prompt)
        files=['scripts/run_local_food_completion.py','src/meal_agent/local_food_estimates.py','src/meal_agent/bulk_food_validation.py']
        for name in files:
            p=out/'implementation-snapshot'/name;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes((ROOT/name).read_bytes())
        atomic(out/'input-manifest.json',{'source':str(source.relative_to(ROOT)),'cases_sha256':sha(out/'cases.json'),'prompt_sha256':sha(out/'prompt.txt'),'implementation':{f:sha(ROOT/f) for f in files},'model':json.loads((ROOT/'data/models/qwen3-4b-instruct-2507-4bit/download-provenance.json').read_text()),'paid_api_calls':0})
        atomic(ROOT/'data/processed/m5-data/latest-local-food-job.json',{'path':str(out.relative_to(ROOT))})
    manifest=json.loads((out/'input-manifest.json').read_text());assert sha(out/'cases.json')==manifest['cases_sha256'];assert sha(out/'prompt.txt')==manifest['prompt_sha256']
    for f,h in manifest['implementation'].items():assert sha(ROOT/f)==h,'Changed live implementation: '+f
    cases=json.loads((out/'cases.json').read_text())[:limit];prompt_text=(out/'prompt.txt').read_text();receipts=out/'receipts';receipts.mkdir(exist_ok=True)
    cfg=json.loads((ROOT/'config/count_standards_v1.json').read_text())
    with zipfile.ZipFile(ROOT/cfg['source_archive']) as z:foods={f['fdcId']:f for f in json.loads(z.read(next(n for n in z.namelist() if n.endswith('.json'))))['SRLegacyFoods']}
    completed={};accepted={}
    for file in sorted(receipts.glob('batch-*.json')):
        r=json.loads(file.read_text())
        for x in r['results']:
            completed[x['mapping_key']]=x
            if x.get('validated_proposal'):accepted[x['mapping_key']]=x['validated_proposal']
    from mlx_lm import load,generate
    from mlx_lm.sample_utils import make_sampler
    model,tok=load(str(ROOT/'data/models/qwen3-4b-instruct-2507-4bit'));sampler=make_sampler(temp=0)
    pending=[e for e in cases if e['case']['mapping_key'] not in completed];start=time.time()
    for k in range(0,len(pending),batch_size):
        entries=pending[k:k+batch_size];inputs=[]
        for i,e in enumerate(entries):
            c=dict(e['case'],case_id=i);c.pop('other_source_measure_kinds',None);c.pop('source_recipe_examples',None)
            inputs.append({'case':c,'project_query_hint_not_author_fact':e['query'],'candidates':e['candidates']})
        text=prompt_text+'\n'+json.dumps(inputs,ensure_ascii=False);request_sha=hashlib.sha256(text.encode()).hexdigest()
        p=tok.apply_chat_template([{'role':'user','content':text}],tokenize=False,add_generation_prompt=True);ts=time.time()
        raw=generate(model,tok,prompt=p,max_tokens=280*len(entries)+80,sampler=sampler,verbose=False)
        try:
            cleaned=raw.strip().removeprefix('```json').removeprefix('```').removesuffix('```').strip();parsed=json.loads(cleaned)
            if isinstance(parsed,dict):parsed=parsed.get('results',[parsed])
            rows={x.get('case_id'):x for x in parsed if isinstance(x,dict)}
            if len(rows)!=len(parsed):rows={}
        except Exception:rows={}
        results=[]
        for i,e in enumerate(entries):
            x={'mapping_key':e['case']['mapping_key'],'case_id':e['case']['case_id'],'request_sha256':request_sha,'validated_proposal':None}
            proposal=rows.get(i)
            if proposal is not None:
                proposal=dict(proposal,case_id=e['case']['case_id']);good,error=validate_proposal(proposal,e,foods);x.update(validated_proposal=good,rejection=error)
            else:x['rejection']='response_missing_or_invalid_json'
            results.append(x);completed[x['mapping_key']]=x
            if x['validated_proposal']:accepted[x['mapping_key']]=x['validated_proposal']
        receipt={'input':inputs,'request_sha256':request_sha,'raw_response':raw,'results':results,'elapsed_seconds':round(time.time()-ts,3),'paid_api_calls':0}
        atomic(receipts/('batch-'+request_sha[:20]+'.json'),receipt)
        atomic(out/'accepted-proposals.json',accepted)
        status={'status':'running' if k+batch_size<len(pending) else 'annotation_complete_not_recipe_release','requested':len(cases),'completed':len(completed),'accepted_food_keys':len(accepted),'rejected_food_keys':len(completed)-len(accepted),'paid_api_calls':0,'pid':os.getpid(),'elapsed_this_run_seconds':round(time.time()-start),'recipes_qualified_by_this_stage':0}
        atomic(out/'status.json',status);print(json.dumps(status),flush=True)
    return out
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--resume',type=Path);p.add_argument('--limit',type=int,default=12000);p.add_argument('--batch-size',type=int,default=4);a=p.parse_args();run(a.resume,a.limit,a.batch_size)
