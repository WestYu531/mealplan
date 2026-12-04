"""Optional team source-review packet; no human labels are fabricated."""
import argparse,hashlib,html,json
from pathlib import Path

def package(folder):
 folder=Path(folder);pool=json.loads((folder/'ai-review/input.json').read_text());by_query={}
 for r in pool:by_query.setdefault(r['query_id'],[]).append(r)
 selected=[min(rows,key=lambda r:hashlib.sha256(r['recipe_id'].encode()).hexdigest()) for _,rows in sorted(by_query.items())]
 dest=folder/'team-spotcheck';dest.mkdir(exist_ok=True)
 rows=[{**r,'human_grade':None,'human_reason':'','human_reviewer':''} for r in selected]
 (dest/'review.json').write_text(json.dumps(rows,indent=2)+'\n')
 cards=[]
 for r in rows:
  esc=html.escape;url=r['source_url'] if r['source_url'].startswith(('http://','https://')) else ''
  cards.append(f'<article data-id="{esc(r["blind_id"])}"><h2>{esc(r["query_id"])}: {esc(r["query"])}</h2><h3>{esc(r["title"])}</h3><p>{esc(str(r.get("quantity_basis","source")))}</p><ul>'+''.join('<li>'+esc(x)+'</li>' for x in r['ingredients'])+'</ul><ol>'+''.join('<li>'+esc(x)+'</li>' for x in r['instructions'])+f'</ol><a href="{esc(url)}" target="_blank" rel="noopener">Original inspiration/source link</a><p>Relevance: <select><option value="">Unreviewed</option><option value="2">2 Fully matches</option><option value="1">1 Partly matches</option><option value="0">0 Unrelated / excluded food</option></select></p><textarea placeholder="Source-grounded reason"></textarea></article>')
 script='''<script>function download(){let rows=[...document.querySelectorAll('article')].map(a=>({blind_id:a.dataset.id,human_grade:a.querySelector('select').value===''?null:Number(a.querySelector('select').value),human_reason:a.querySelector('textarea').value,human_reviewer:document.querySelector('#reviewer').value}));let a=document.createElement('a');a.href=URL.createObjectURL(new Blob([JSON.stringify(rows,null,2)],{type:'application/json'}));a.download='human-spotcheck.json';a.click();URL.revokeObjectURL(a.href);}</script>'''
 page='<!doctype html><meta charset="utf-8"><title>Optional team source spotcheck</title><style>body{max-width:900px;margin:32px auto;font:16px/1.55 system-ui;padding:16px}article{border:1px solid #bbb;padding:20px;margin:24px 0}textarea{width:96%;min-height:75px}button,select,input{padding:8px}</style><h1>Optional team source spotcheck</h1><p>24 deterministic query/recipe samples. AI scores, methods and ranks are hidden. This is optional verification, not a claim that human review has happened. Score 2: every requested food/type/preparation is supported; 1: partial or insufficient evidence; 0: no useful match or an excluded ingredient. Extra unexcluded foods are allowed.</p><p>Reviewer: <input id="reviewer"> <button onclick="download()">Export my ratings</button></p>'+''.join(cards)+script
 page=page.replace('24 deterministic query/recipe samples.',f'{len(rows)} deterministic query/recipe samples from queries with returned candidates. Empty-query cases remain in the evaluation denominator and are not recipe-rating cards.')
 (dest/'review.html').write_text(page);return dict(samples=len(rows),human_labels_completed=0)
if __name__=='__main__':
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('folder',type=Path);a=p.parse_args();print(json.dumps(package(a.folder)))
