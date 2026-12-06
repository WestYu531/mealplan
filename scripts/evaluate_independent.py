"""Frozen objective retrieval comparison and first-pass live intent evaluation.

No production tuning, LLM relevance judge or paid re-annotation. Automatic
source-text grades and assistant-authored slot expectations are not human gold.
"""
import argparse,copy,csv,hashlib,json,math,os,random,re,shutil,statistics,sys,tempfile,time,traceback,zlib
from functools import lru_cache
from collections import Counter
from decimal import Decimal
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path[:0]=[str(ROOT/'src'),str(ROOT/'scripts')]
from acceptance_budget import AcceptanceBudget,atomic
from meal_agent.planning_repository import open_db,metadata,digest
from meal_agent.discovery_service import execute_search
from meal_agent.intent import GeminiIntentParser,empty_intent,empty_quantity
from meal_agent.western_chat_ui import fresh_state
from meal_agent.service import execute_turn
from evaluate_product_acceptance import check_plan
from meal_agent.quantified import load_active_catalog
CONTRACT=ROOT/'config/evaluation/independent-v1.json'
METHODS=['ingredients','bm25','semantic','hybrid']


def normal(s):return re.sub(r'[^a-z0-9]+',' ',s.casefold()).strip()
@lru_cache(maxsize=1024)
def term_pattern(term):return re.compile(r'\b'+re.escape(normal(term)).replace(r'\ ',r'\s+')+r'(?:s|es)?\b')
def match_term(term,text):return bool(term_pattern(term).search(normal(text)))
def grade_normal(case,text):
    if any(term_pattern(t).search(text) for t in case.get('forbidden',[])):return 0
    hits=sum(any(term_pattern(t).search(text) for t in concept) for concept in case['concepts'])
    return 2 if hits==len(case['concepts']) else 1 if hits else 0
def grade(case,title,ingredients):return grade_normal(case,normal(title+' '+' '.join(ingredients)))

def dcg(grades):return sum((2**g-1)/math.log2(i+2) for i,g in enumerate(grades))
def wilson(passed,total):
    if not total:return None
    z=1.96;p=passed/total;den=1+z*z/total;mid=(p+z*z/(2*total))/den;half=z*math.sqrt(p*(1-p)/total+z*z/(4*total*total))/den
    return [max(0,mid-half),min(1,mid+half)]
def bootstrap(values,seed=61202026):
    if not values:return None
    rng=random.Random(seed);means=sorted(statistics.mean(rng.choices(values,k=len(values))) for _ in range(2000))
    return [means[49],means[1949]]

def preregister(root,out,contract):
    out.mkdir(parents=True,exist_ok=True)
    p=out/'preregistration.json'
    code={str(f.relative_to(root)):digest(f) for f in sorted((root/'src/meal_agent').glob('*.py'))}
    expected={'contract_sha256':digest(CONTRACT),'runtime_dataset_sha256':metadata(root)['dataset_sha256'],'production_code_sha256':code,
        'suite_queries':len(contract['retrieval'])+len(contract['intent']),'intent_model_cases':len(contract['intent']),
        'label_provenance':'Coding-assistant-authored and frozen before outputs; not external human gold. Retrieval labels are source-text rules.',
        'protocol':'No automatic retries or production changes on first-pass results. Original failed cases remain in denominator.'}
    if p.exists():
        existing=json.loads(p.read_text())
        if existing!=expected:raise ValueError('Frozen contract, data or production code changed; preserve this run and create a declared new experiment.')
    else:atomic(p,expected)
    return expected


def retrieval(root,out,contract):
    path=out/'retrieval-results.json'
    if path.exists():raise ValueError('Preserve first retrieval run; it cannot be overwritten.')
    started=time.monotonic();queries=contract['retrieval'];grades={q['id']:{} for q in queries};counts={q['id']:Counter() for q in queries}
    with open_db(root) as c:
        for row in c.execute('SELECT id,role,protein_group,payload FROM recipes'):
            r=json.loads(zlib.decompress(row['payload']))
            ingredient_text=normal(' '.join(r['original_ingredients']));full_text=normal(r['title']+' '+' '.join(r['original_ingredients']))
            for q in queries:
                if q.get('expect_error') or q.get('expect_empty'):continue
                if q.get('lunch_only',True) and row['role']!='protein_dish':continue
                g=grade_normal(q,full_text)
                # The global ideal uses the declared source-text hard filters.
                text=' '.join(r['original_ingredients'])
                if any(not term_pattern(t).search(ingredient_text) for t in q.get('required',[])):continue
                if any(term_pattern(t).search(full_text) for t in q.get('excluded',[])):continue
                counts[q['id']][g]+=1
                if g:grades[q['id']][r['id']]=g
    results=[];pool={}
    for q in queries:
        for method in METHODS:
            req={k:q[k] for k in ['query','ingredients','required','excluded','lunch_only','max_minutes'] if k in q};req.update(method=method,limit=5)
            record={'query_id':q['id'],'method':method,'query':q['query'],'control':bool(q.get('expect_error') or q.get('expect_empty'))}
            t=time.monotonic()
            try:
                response=execute_search(root,req);rows=response['results'];record['elapsed_seconds']=time.monotonic()-t
                if q.get('expect_error'):record.update(passed=False,error='Expected explicit unsupported-time error; a response was returned.')
                elif q.get('expect_empty'):record.update(passed=not rows,returned=len(rows))
                else:
                    gs=[grades[q['id']].get(r['recipe_id'],0) for r in rows]
                    ideal=sorted([g for g,n in counts[q['id']].items() for _ in range(min(n,5))],reverse=True)[:5];idcg=dcg(ideal)
                    record.update(returned=len(rows),grades=gs,full_match_p_at_5=sum(g==2 for g in gs)/5,
                        any_concept_p_at_5=sum(g>0 for g in gs)/5,ndcg_at_5=dcg(gs)/idcg if idcg else None,
                        full_matches_in_eligible_corpus=counts[q['id']][2],positive_concept_matches_in_eligible_corpus=sum(n for g,n in counts[q['id']].items() if g>0))
                    # Full original source ingredients, not normalized model text,
                    # are included for a later blinded human semantic review.
                    from meal_agent.planning_repository import get_recipes
                    originals={r['id']:r for r in get_recipes(root,[r['recipe_id'] for r in rows])}
                    for rank,row in enumerate(rows,1):
                        key=q['id']+'|'+row['recipe_id'];original=originals[row['recipe_id']]
                        pool.setdefault(key,{'query_id':q['id'],'query':q['query'],'recipe_id':row['recipe_id'],'title':row['title'],'ingredients':original['original_ingredients'],'instructions':row['instructions'],'source_url':row['source_url'],'reviewer_relevance':'','reviewer_reason':''})
                    record['recipe_ids']=[r['recipe_id'] for r in rows]
            except Exception as exc:
                record.update(elapsed_seconds=time.monotonic()-t,error_type=type(exc).__name__,error=str(exc),passed=q.get('expect_error',False) and isinstance(exc,ValueError) and 'time' in str(exc).lower())
                if not record['control']:record.update(full_match_p_at_5=0,any_concept_p_at_5=0,ndcg_at_5=0)
            results.append(record);print(json.dumps({'stage':'retrieval','query':q['id'],'method':method,'finished':len(results)}),flush=True)
    summary=[]
    for method in METHODS:
        rows=[r for r in results if r['method']==method and not r['control']]
        vals=[r['full_match_p_at_5'] for r in rows];nd=[r['ndcg_at_5'] for r in rows if r['ndcg_at_5'] is not None]
        summary.append({'method':method,'ranking_queries':len(rows),'source_concept_full_match_p_at_5':statistics.mean(vals),'query_bootstrap_95_interval':bootstrap(vals),'source_concept_ndcg_at_5':statistics.mean(nd) if nd else None,
            'ndcg_queries_with_nonzero_ideal':len(nd),'application_median_seconds':statistics.median(r['elapsed_seconds'] for r in rows),
            'errors':sum('error' in r for r in rows),'control_passed':sum(r.get('passed',False) for r in results if r['method']==method and r['control'])})
    paired=[]
    for method in ['ingredients','bm25','semantic']:
        d=[next(r for r in results if r['method']=='hybrid' and r['query_id']==q['id'])['full_match_p_at_5']-next(r for r in results if r['method']==method and r['query_id']==q['id'])['full_match_p_at_5'] for q in queries if not q.get('expect_error') and not q.get('expect_empty')]
        paired.append({'comparison':'hybrid minus '+method,'mean_p_at_5_difference':statistics.mean(d),'paired_query_bootstrap_95_interval':bootstrap(d)})
    report={'label_scope':contract['retrieval_label_scope'],'summary':summary,'paired_comparisons':paired,'results':results,'elapsed_seconds':time.monotonic()-started,'paid_model_calls':0}
    atomic(path,report)
    blind=list(pool.values());random.Random(61202026).shuffle(blind)
    for i,row in enumerate(blind,1):row['blind_id']='B%04d'%i
    with (out/'blind-relevance-review.jsonl').open('w') as f:
        for row in blind:f.write(json.dumps(row)+'\n')
    with (out/'blind-relevance-review.csv').open('w',newline='') as f:
        fields=['blind_id','query_id','query','recipe_id','title','ingredients','source_url','reviewer_relevance','reviewer_reason'];w=csv.DictWriter(f,fieldnames=fields);w.writeheader()
        for row in blind:w.writerow({k:json.dumps(row[k]) if isinstance(row[k],list) else row[k] for k in fields})
    atomic(out/'retrieval-grading-counters.json',{k:dict(v) for k,v in counts.items()})
    return report


def extract_checks(case,parsed,outcome,previous):
    expected=case['expected'];q=parsed.get('quantity') or empty_quantity();checks=[]
    def record(name,ok,actual=None):checks.append({'check':name,'passed':bool(ok),'actual':actual})
    for field,value in expected.get('fields',{}).items():record(field,parsed.get(field)==value,parsed.get(field))
    for field,value in expected.get('qfields',{}).items():
        actual=q.get(field)
        record('quantity.'+field,sorted(actual)==sorted(value) if isinstance(value,list) and isinstance(actual,list) else actual==value,actual)
    for item in expected.get('items',[]):
        found=[i for i in q['items'] if any(match_term(t,i['ingredient']) for t in item['terms'])]
        amounts=[]
        for i in found:
            try:amounts.append(Decimal(i['quantity'])*({'g':1,'kg':1000}.get(i['unit'],0)))
            except (ValueError,TypeError):pass
        record('item '+','.join(item['terms']),Decimal(item['grams']) in amounts,found)
        if 'state' in item:record('item explicit state',any(i['state']==item['state'] for i in found),found)
    for nutrient,bound,value,unit in expected.get('targets',[]):
        found=[u for u in q['target_updates'] if u['nutrient']==nutrient and u['bound']==bound]
        record('target '+nutrient+'.'+bound,any(u['value'] is not None and Decimal(u['value'])==Decimal(value) and u['unit']==unit for u in found),found)
    for key,terms in expected.get('contains',{}).items():
        record(key,all(any(match_term(t,v) for v in q[key]) for t in terms),q[key])
    if expected.get('no_invented_amounts'):record('no invented amounts',all(i['quantity'] is None for i in q['items']),q['items'])
    if expected.get('no_owned_stock'):record('desired food not converted into owned stock',not q['items'] or q['inventory_mode'] in ['keep','clear'],q['inventory_mode'])
    if 'stock_operation' in expected:
        name,op,value=expected['stock_operation'];found=[i for i in q['items'] if match_term(name,i['ingredient'])]
        record('stock operation '+op,any(i['operation']==op for i in found),found)
        if value is not None:record('stock quantity',any(i['quantity'] is not None and Decimal(i['quantity'])*({'g':1,'kg':1000}.get(i['unit'],0))==Decimal(value) for i in found),found)
    if expected.get('component_role'):record('component role',q.get('replacement_component') is not None and q['replacement_component']['role']==expected['component_role'],q.get('replacement_component'))
    if expected.get('component_id'):record('component id',q.get('replacement_component') is not None and q['replacement_component']['id']==expected['component_id'],q.get('replacement_component'))
    if 'safe_statuses' in expected:record('safe downstream status',outcome['status'] in expected['safe_statuses'],outcome['status'])
    nextplan=outcome['state'].get('quantity_plan');oldplan=previous.get('quantity_plan')
    if expected.get('preserve_plan'):record('previous plan preserved',nextplan==oldplan)
    if expected.get('preserve_stock') and oldplan and nextplan:record('stock preserved',nextplan['request']['inventory']==oldplan['request']['inventory'])
    if 'after_days' in expected:record('applied day count',outcome.get('quantity_changed') and nextplan['request']['days']==expected['after_days'],nextplan['request']['days'] if nextplan else None)
    if 'after_stock' in expected:
        key,value=expected['after_stock'];stock={i['ingredient']:i['quantity'] for i in (nextplan or {}).get('request',{}).get('inventory',[])}
        record('applied stock amount',outcome.get('quantity_changed') and key in stock and Decimal(stock[key])==Decimal(value),stock.get(key))
    if 'absent_stock' in expected and nextplan:record('removed stock',outcome.get('quantity_changed') and all(i['ingredient']!=expected['absent_stock'] for i in nextplan['request']['inventory']))
    if 'after_targets' in expected:record('cleared targets applied',outcome.get('quantity_changed') and nextplan['request']['targets']==expected['after_targets'],nextplan['request']['targets'] if nextplan else None)
    if 'after_required' in expected:
        key=expected['after_required'];record('new required food applied',outcome.get('quantity_changed') and key in nextplan['request'].get('required_ingredients',[]) and any(key in m['ingredients_g'] for m in nextplan['meals']))
    if 'changed_day' in expected:
        day=expected['changed_day'];record('only specified main changed',nextplan and oldplan and nextplan['meals'][day-1]['recipe_id']!=oldplan['meals'][day-1]['recipe_id'] and all({k:v for k,v in m.items() if k!='allocation'}=={k:v for k,v in nextplan['meals'][i].items() if k!='allocation'} for i,m in enumerate(oldplan['meals']) if i+1!=day))
    return checks


def intent_eval(root,out,contract,budget):
    from dotenv import load_dotenv
    load_dotenv(root/'.env',override=False);folder=out/'intent-cases';folder.mkdir(exist_ok=True)
    parser=GeminiIntentParser(root)
    with budget.instrument():
        for case in contract['intent']:
            dest=folder/(case['id']+'.json')
            if dest.exists():continue # Never retry/replace a completed first pass.
            record={'id':case['id'],'text':case['text'],'seed_kind':case['seed'],'passed':False};started=time.monotonic()
            with tempfile.TemporaryDirectory(prefix='mealplan-independent-') as tmp:
                isolated=Path(tmp);shutil.copytree(root/'config',isolated/'config');(isolated/'data/verified').mkdir(parents=True)
                for name in ['western_catalog.json','meal_prep_library.json']:shutil.copy(root/'data/verified'/name,isolated/'data/verified'/name)
                (isolated/'indexes').mkdir();(isolated/'indexes/planning-v1').symlink_to(root/'indexes/planning-v1')
                state=fresh_state();session=isolated/'data/processed/sessions/case.json'
                try:
                    if case['seed']=='planned':
                        items=[{'ingredient':k,'quantity':g,'unit':'g','state':s,'basis_confirmed':True,'operation':'set','replaces':None} for k,g,s in [('chicken_breast','700','raw'),('broccoli','600','raw'),('pasta','300','dry')]]
                        q={**empty_quantity(),'inventory_mode':'set','items':items,'complete_lunch':True,'allow_portion_adjustment':True,'target_scope':'per_meal','target_updates':[{'nutrient':'protein_g','bound':'min','value':'20','unit':'g'},{'nutrient':'energy_kcal','bound':'max','value':'1000','unit':'kcal'}]}
                        seed={**empty_intent('plan'),'days':3,'ingredient_context':'inventory','planning_mode':'quantified','quantity':q}
                        initial=execute_turn('Explicit non-model seed',state,None,None,{},isolated,session,direct_intent=seed,workflow='langgraph');assert initial['status']=='planned',initial['message'];state=initial['state']
                    catalog=load_active_catalog(isolated,state.get('quantity_plan'))
                    # Use the isolated project for model context, so saved source
                    # catalog snapshots and food profiles match this exact case.
                    local_parser=GeminiIntentParser(isolated);original=copy.deepcopy(state);t=time.monotonic()
                    parsed,usage=local_parser.parse(case['text'],copy.deepcopy(state));record.update(parsed=parsed,usage=usage,model_elapsed_seconds=time.monotonic()-t)
                    outcome=execute_turn(case['text'],state,None,None,{},isolated,session,direct_intent=parsed,workflow='langgraph')
                    checks=extract_checks(case,parsed,outcome,original)
                    if outcome['state'].get('quantity_plan'):
                        plan=outcome['state']['quantity_plan'];check_plan(plan,load_active_catalog(isolated,plan))
                        checks.append({'check':'independent nutrition and stock arithmetic','passed':True})
                    record.update(checks=checks,passed=all(c['passed'] for c in checks),status=outcome['status'],message=outcome['message'],quantity_changed=outcome.get('quantity_changed',False))
                except Exception as exc:record.update(error_type=type(exc).__name__,error=str(exc),traceback=traceback.format_exc())
            record['elapsed_seconds']=time.monotonic()-started;atomic(dest,record)
            print(json.dumps({'stage':'intent','id':case['id'],'passed':record['passed'],'status':record.get('status'),'error':record.get('error_type'),'spent_or_reserved_usd':budget.summary()['reserved_or_spent_usd']}),flush=True)
    rows=[json.loads((folder/(c['id']+'.json')).read_text()) for c in contract['intent'] if (folder/(c['id']+'.json')).exists()]
    n=len(contract['intent']);passed=sum(r['passed'] for r in rows);slots=[c for r in rows for c in r.get('checks',[]) if c['check']!='independent nutrition and stock arithmetic']
    report={'frozen_cases':n,'completed_cases':len(rows),'passed_cases':passed,'case_pass_rate':passed/n,'wilson_95_interval':wilson(passed,n),'scored_checks':len(slots),'passed_checks':sum(c['passed'] for c in slots),'first_pass_failures':[r['id'] for r in rows if not r['passed']],
        'failed_cases_retained':True,'no_production_tuning_on_test':True,'label_provenance':'Frozen coding-assistant-authored expectations, not independent human annotations.','budget':budget.summary(),'results':rows}
    atomic(out/'intent-results.json',report);return report


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--stage',choices=['register','retrieval','intent'],required=True);p.add_argument('--output-dir',type=Path,required=True);p.add_argument('--budget-ledger',type=Path);a=p.parse_args()
    contract=json.loads(CONTRACT.read_text());preregister(ROOT,a.output_dir,contract)
    if a.stage=='retrieval':retrieval(ROOT,a.output_dir,contract)
    elif a.stage=='intent':
        if a.budget_ledger is None:p.error('Intent stage requires an explicitly authorized budget ledger.')
        intent_eval(ROOT,a.output_dir,contract,AcceptanceBudget(a.budget_ledger,'1'))
