"""Prepare four blinded review assignments; never invent human labels."""
import argparse,csv,html,json,random
from pathlib import Path


def package(folder):
    folder=Path(folder);out=folder/'human-review'
    if out.exists():raise ValueError('Keep existing reviewer files; do not overwrite labels.')
    rows=[json.loads(s) for s in (folder/'blind-relevance-review.jsonl').read_text().splitlines()]
    random.Random(61202026).shuffle(rows);out.mkdir()
    shared=set(r['blind_id'] for r in rows[:40]);assignments=[[] for _ in range(4)]
    for i,row in enumerate(rows):
        assignments[i%4].append(row)
        if row['blind_id'] in shared:assignments[(i+1)%4].append(row)
    manifest={'blinded':True,'unique_query_recipe_pairs':len(rows),'double_review_pairs':len(shared),'labels_completed':0,'reviewer_assignments':[]}
    css='body{font:16px system-ui;max-width:1000px;margin:40px auto;padding:0 20px;background:#f5f7f3;color:#203d31}article{background:white;padding:24px;margin:24px 0;border:1px solid #cdd8cc;border-radius:12px}h2{margin-top:0}li{margin:6px 0}'
    for n,pack in enumerate(assignments,1):
        path=out/f'reviewer-{n}.csv'
        fields=['blind_id','query_id','query','recipe_id','title','source_url','relevance_0_1_2','reason','reviewer']
        with path.open('w',newline='') as f:
            writer=csv.DictWriter(f,fieldnames=fields);writer.writeheader()
            for row in pack:writer.writerow({**{k:row[k] for k in fields[:6]},'relevance_0_1_2':'','reason':'','reviewer':f'reviewer-{n}'})
        cards=[]
        for row in pack:
            esc=html.escape
            cards.append('<article><h2>'+esc(row['blind_id'])+' · '+esc(row['query'])+'</h2><h3>'+esc(row['title'])+'</h3><p><a href="'+esc(row['source_url'],quote=True)+'">Original source</a></p><h4>Original ingredients</h4><ul>'+''.join('<li>'+esc(s)+'</li>' for s in row['ingredients'])+'</ul><h4>Original methods</h4><ol>'+''.join('<li>'+esc(s)+'</li>' for s in row['instructions'])+'</ol></article>')
        (out/f'reviewer-{n}.html').write_text('<!doctype html><meta charset="utf-8"><title>Blinded relevance review</title><style>'+css+'</style><h1>Reviewer '+str(n)+'</h1><p>Enter labels in the matching CSV. 0 = does not meet the query; 1 = partly useful; 2 = satisfies its food and dish request. Judge original source text; nutrition, cooking time and allergen guarantees are not established. Do not inspect method/rank files while labeling. Use reason=uncertain if evidence is insufficient.</p>'+''.join(cards))
        manifest['reviewer_assignments'].append({'reviewer':n,'rows':len(pack),'csv':path.name,'html':f'reviewer-{n}.html'})
    (out/'manifest.json').write_text(json.dumps(manifest,indent=2)+'\n')
    (out/'README.md').write_text('''# Blinded human relevance review

Each reviewer opens their HTML cards and fills their matching CSV. Labels are deliberately blank. Method names and ranks are hidden. Do not use automatic source-concept grades as answers.

Use 0 for irrelevant/violates the request, 1 for partially useful, and 2 for a recipe satisfying the requested foods/dish. Read original ingredients and methods. Record a short reason; use `uncertain` if the evidence is insufficient and leave the grade blank. Do not infer allergy safety, exact cooking time or nutritional suitability from a recipe title.

Forty query-recipe pairs are assigned to two reviewers for agreement analysis. Resolve disagreements only after independent first labels are saved. Until labels are completed, no human relevance precision, nDCG or inter-rater agreement may be reported.
''')
    return manifest

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('folder',type=Path);a=p.parse_args();print(json.dumps(package(a.folder),indent=2))
