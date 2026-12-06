"""Prepare a deterministic, unlabeled review sample of newly complete candidates."""
import argparse,gzip,hashlib,heapq,json,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'scripts'))
from audit_recipenlg import digest
SEED='package-food-review-20261202'
def prepare(folder,output,size=100):
 if output.exists() or size<1:raise ValueError('Choose a new review directory and a positive sample size')
 report=json.loads((folder/'report.json').read_text());validation=json.loads((folder/'validation.json').read_text());assert validation['all_old_source_fields_and_estimates_preserved']
 path=folder/'source-recipe-batches-package-standardized.jsonl.gz';manifest=json.loads((folder/'manifest.json').read_text());assert digest(path)==manifest['outputs_sha256'][path.name]
 heap=[];eligible=0
 with gzip.open(path,'rt') as f:
  for raw in f:
   r=json.loads(raw)
   if not r['package_major_ingredient_nutrition_reference_estimate']['all_core_and_high_impact_mapped'] or r['expanded_major_ingredient_nutrition_reference_estimate']['all_core_and_high_impact_mapped']:continue
   eligible+=1;score=int(hashlib.sha256((SEED+'|'+r['recipe_id']).encode()).hexdigest(),16);item=(-score,r['recipe_id'],r)
   if len(heap)<size:heapq.heappush(heap,item)
   elif score < -heap[0][0]:heapq.heapreplace(heap,item)
 assert eligible==report['counts']['newly_complete_major_reference_estimates']
 ordered=[x[2] for x in sorted(heap,key=lambda x:-x[0])];assert len(ordered)==min(size,eligible)
 output.mkdir(parents=True);packets=[]
 for r in ordered:
  packets.append({'recipe_id':r['recipe_id'],'sample_score':hashlib.sha256((SEED+'|'+r['recipe_id']).encode()).hexdigest(),'review':{'source_facts_preserved':None,'reference_food_form_appropriate':None,'weight_and_package_assumptions_acceptable':None,'actual_source_size_confirmed':None,'defaults_explicit_and_acceptable_for_estimates':None,'western_meal_suitability':None,'reviewer':None,'notes':''},'recipe':r})
 (output/'review-packet.json').write_text(json.dumps(packets,ensure_ascii=False,indent=2)+'\n')
 info={'schema_version':'newly-complete-package-review-1','sample_seed':SEED,'population':eligible,'sample_size':len(packets),'selection':'Smallest SHA256(seed|recipe_id) within all newly complete-major-reference candidates; no hand selection.','input_dataset_sha256':digest(path),'input_report_sha256':digest(folder/'report.json'),'script_sha256':digest(Path(__file__)),'labels_completed':0,'accuracy_measured':False}
 (output/'report.json').write_text(json.dumps(info,indent=2)+'\n')
 rows=['# Newly complete candidate review','','This is an unlabeled hash sample, not evidence of accuracy. Review source text, edible/input form and all explicit default assumptions. Western meal suitability is a separate judgment. Labels live in review-packet.json.','','| Recipe | Source |','|---|---|']+[f"| {r['title'].replace('|','/')} | {r['source_url']} |" for r in ordered]
 (output/'review-index.md').write_text('\n'.join(rows)+'\n');(output/'manifest.json').write_text(json.dumps({'outputs_sha256':{p.name:digest(p) for p in output.iterdir() if p.is_file()}},indent=2)+'\n');print(json.dumps({'output':str(output),'population':eligible,'unlabeled_sample_size':len(packets)}))
if __name__=='__main__':
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('folder',type=Path);p.add_argument('--output-dir',type=Path,required=True);p.add_argument('--size',type=int,default=100);a=p.parse_args();prepare(a.folder,a.output_dir,a.size)
