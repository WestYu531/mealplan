"""Check real observed unit failures against physically meaningful expectations."""
import argparse,gzip,json
from pathlib import Path

def run(folder):
 expected={'1/2 c. heavy cream':(118,120),'300 ml heavy cream':(295,301),'1/2 doz. hard-boiled eggs, chopped':(290,310),'1/2 (8-ounce) package cream cheese':(110,115),'1 (5-ounce) package fresh baby spinach':(140,143),'1 can (14-1/2 ounces) diced tomatoes, drained':(250,290),'1 pkg. brown gravy mix':(27,29)};found={}
 for raw in gzip.open(folder/'recipe-candidates.jsonl.gz','rt'):
  r=json.loads(raw)
  for x in r['ingredients']:
   if x['original_text'] not in expected or not x['nutrition_reference']:continue
   g=float(x['nutrition_reference']['estimated_edible_grams']);lo,hi=expected[x['original_text']];assert lo<=g<=hi,(x['original_text'],g);found[x['original_text']]=g
 assert len(found)>=5,found
 print(json.dumps(dict(status='passed',real_failure_examples_checked=found)),flush=True)
if __name__=='__main__':
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('folder',type=Path);run(p.parse_args().folder)
