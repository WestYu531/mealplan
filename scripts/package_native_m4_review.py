"""Export blinded native RAG review. Leaves all human judgments blank."""
import argparse,csv,hashlib,html,json,random
from pathlib import Path


def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--evaluation-dir',type=Path,required=True);p.add_argument('--output-dir',type=Path,required=True);a=p.parse_args()
 if a.output_dir.exists():raise SystemExit('Use a new review directory.')
 a.output_dir.mkdir(parents=True);cases=[]
 for file in sorted((a.evaluation_dir/'native').glob('G*.json')):
  row=json.loads(file.read_text());result=row.get('result')
  if not result:continue
  cases.append(dict(question=row['question'],answer=result['message'],claims=[{k:r[k] for k in ['title','kind','text','source_url','locator']} for r in result['claims']],
   evidence=[{k:r[k] for k in ['title','kind','text','source_url','locator']} for r in result['evidence']['passages']],_case_id=row['id']))
 random.Random(6122026).shuffle(cases);key={};public=[]
 for i,row in enumerate(cases,1):
  blind='Q%03d'%i;key[blind]=row.pop('_case_id');public.append(dict(blind_id=blind,**row))
 (a.output_dir/'review.json').write_text(json.dumps(public,indent=2)+'\n')
 (a.output_dir/'private-key.json').write_text(json.dumps(key,indent=2)+'\n')
 fields=['blind_id','relevance_0_2','completeness_0_2','correct_abstention_yes_no_na','source_attribution_correct_yes_no','reason']
 with (a.output_dir/'labels.csv').open('w',newline='') as f:
  w=csv.DictWriter(f,fieldnames=fields);w.writeheader();w.writerows({'blind_id':x['blind_id']} for x in public)
 body=['<!doctype html><meta charset="utf-8"><title>Native RAG blinded review</title><style>body{max-width:1000px;margin:40px auto;font:16px system-ui}pre{white-space:pre-wrap}article{border:1px solid #ddd;padding:20px;margin:20px 0}</style>',
 '<h1>Native RAG blinded review</h1><p>Scores are blank. Relevance: 0 unrelated, 1 partial, 2 directly relevant. Completeness: 0 fails, 1 partial, 2 enough for the question. Check correct abstention and source attribution independently. See labels.csv. Do not open private-key.json while scoring.</p>']
 for r in public:
  body+=['<article><h2>'+html.escape(r['blind_id'])+'</h2><h3>Question</h3><p>'+html.escape(r['question'])+'</p><h3>Answer</h3><p>'+html.escape(r['answer'])+'</p>']
  for c in r['claims']:body.append('<pre>'+html.escape(c['title']+' — '+c['kind']+'\n'+c['text'])+'</pre>')
  body.append('<details><summary>Available evidence</summary>')
  for e in r['evidence']:body.append('<pre>'+html.escape(e['title']+' — '+e['kind']+' — '+e['locator']+'\n'+e['text']+'\n'+str(e['source_url'] or 'local calculation'))+'</pre>')
  body.append('</details></article>')
 (a.output_dir/'review.html').write_text('\n'.join(body))
 print(json.dumps(dict(cases=len(public),human_labels_completed=0,output=str(a.output_dir))))


if __name__=='__main__':main()
