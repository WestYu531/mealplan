"""Score frozen, blinded AI-assisted before/after source relevance labels."""
import argparse,json,statistics,sys
from collections import Counter
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path[:0]=[str(ROOT/'scripts')]
from evaluate_independent import bootstrap

def score(folder):
 folder=Path(folder);review=folder/'ai-review';pool=json.loads((review/'input.json').read_text())
 protocol_path=folder/'evaluation-protocol.json'
 protocol=json.loads(protocol_path.read_text()) if protocol_path.exists() else {}
 by_id={r['blind_id']:r for r in pool};labels={};evidence_flags=[];invalid_batches=[]
 for path in sorted((review/'model-batches').glob('*.json')):
  batch=json.loads(path.read_text())
  if not batch.get('valid'):
   invalid_batches.append(path.name)
   continue
  for row in batch['labels']:
   key=row['blind_id']
   if key in labels:raise ValueError('Duplicate judgment')
   source=by_id[key];text=' '.join([source['title'],*source['ingredients'],*source['instructions']]).casefold()
   for quote in row['evidence']:
    if quote.casefold() not in text:evidence_flags.append(dict(blind_id=key,quote=quote))
   labels[key]=row
 direct=review/'codex-direct.json'
 if direct.exists():
  for key,row in json.loads(direct.read_text()).items():
   if key in labels:raise ValueError('Direct label duplicates valid model label')
   labels[key]=row
 if set(labels)!=set(by_id):raise ValueError('Missing/extra judgments')
 original_evidence_flags=evidence_flags[:]
 overrides=review/'codex-adjudications.json'
 if overrides.exists():
  for key,value in json.loads(overrides.read_text()).get('overrides',{}).items():
   labels[key]={**labels[key],**value,'reviewer':'Codex source adjudication'}
 evidence_flags=[]
 for key,row in labels.items():
  source=by_id[key];text=' '.join([source['title'],*source['ingredients'],*source['instructions']]).casefold()
  for quote in row['evidence']:
   if quote.casefold() not in text:evidence_flags.append(dict(blind_id=key,quote=quote))
 if evidence_flags:raise ValueError('Source evidence quotes do not match; preserve and adjudicate.')
 lookup={(r['query_id'],r['recipe_id']):labels[r['blind_id']] for r in pool}
 phases={};per_query={}
 for phase in ['before','after']:
  rows=json.loads((folder/(phase+'.json')).read_text());qs=[];grades=Counter();returned=0;unknown=0
  for row in rows:
   gs=[lookup[(row['query_id'],r['recipe_id'])]['grade'] for r in row.get('response',{}).get('results',[])]
   returned+=len(gs);grades.update(str(g) for g in gs);unknown+=sum(g is None for g in gs)
   qs.append(dict(query_id=row['query_id'],query=row['query'],grades=gs,returned=len(gs),p_at_5=sum(g==2 for g in gs)/5,error=row.get('error')))
  vals=[q['p_at_5'] for q in qs];per_query[phase]=qs
  phases[phase]=dict(queries=len(qs),expected_positions=5*len(qs),returned=returned,missing_positions=5*len(qs)-returned,
    p_at_5=statistics.mean(vals),query_bootstrap_95_interval=bootstrap(vals),conditional_full_match_among_returned=grades['2']/returned if returned else 0,
    grade_counts=dict(grades),unscored=unknown,errors=sum(bool(q['error']) for q in qs),median_application_seconds=statistics.median(r['elapsed_seconds'] for r in rows))
 b={q['query_id']:q for q in per_query['before']};d=[q['p_at_5']-b[q['query_id']]['p_at_5'] for q in per_query['after']]
 report=dict(scope=protocol.get('scope',f"{len(per_query['before'])} fresh assistant-authored questions; pooled blinded AI-assisted full-query source relevance, not human gold or whole-agent accuracy."),evaluation_kind=protocol.get('evaluation_kind','frozen_first_pass'),
  phases=phases,paired_difference=dict(after_minus_before=statistics.mean(d),paired_query_bootstrap_95_interval=bootstrap(d)),
  target=dict(minimum_intermediate=.70,delivery_range=[.75,.80],met_lower_delivery_target=phases['after']['p_at_5']>=.75,point_estimate_only=True,general_population_target_established=False),
  review=dict(unique_pairs=len(pool),uncertain=sum(r['grade'] is None for r in labels.values()),evidence_quote_mismatches=len(evidence_flags),original_evidence_flags=original_evidence_flags,model=('gemini-3.8-flash + explicitly marked Codex source review' if any((review/'model-batches').glob('*.json')) else 'Codex source review by the same coding assistant; not an independent judge'),unretried_invalid_batches=invalid_batches,human_labels=0),per_query=per_query)
 (folder/'semantic-results.json').write_text(json.dumps(report,indent=2)+'\n')
 (review/'final-judgments.json').write_text(json.dumps(labels,indent=2)+'\n')
 return report
if __name__=='__main__':
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('folder',type=Path);a=p.parse_args();r=score(a.folder);print(json.dumps({k:v for k,v in r.items() if k!='per_query'},indent=2))
