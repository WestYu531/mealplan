"""Package explicitly AI-assisted labels; preserve human assignments and first scores."""
import argparse,csv,hashlib,html,json,zipfile
from pathlib import Path
from collections import Counter
from decimal import Decimal
ROOT=Path(__file__).resolve().parents[1]


def package(folder):
 base=ROOT/'data/processed/independent-v1-first'
 pool={r['blind_id']:r for r in map(json.loads,(base/'blind-relevance-review.jsonl').read_text().splitlines())}
 labels=json.loads((folder/'final-judgments.json').read_text());provenance=json.loads((folder/'label-provenance.json').read_text());assign=json.loads((folder/'assignments.json').read_text());audit=json.loads((folder/'codex-adjudications.json').read_text())
 assert len(labels)==410 and set(labels)==set(pool)
 old=json.loads((ROOT/'data/processed/reviewer1-ai-review-v1/judgments.json').read_text());assert all(labels[k]==v for k,v in old.items())
 css='body{font:16px system-ui;line-height:1.6;max-width:1100px;margin:35px auto;padding:0 20px;background:#f5f7f2;color:#243d32}article{background:#fff;border:1px solid #d0d8cd;padding:24px;margin:22px 0;border-radius:10px}h2{margin-top:4px}.score{font-weight:bold}.reason{background:#eef3e9;padding:14px}li{margin:5px 0}table{border-collapse:collapse;width:100%;background:#fff}th,td{padding:12px;text-align:left;border-bottom:1px solid #d0d8cd}summary{cursor:pointer}'
 esc=html.escape;stats=[]
 for n in range(1,5):
  rows=assign[str(n)]['rows'];scored=list(csv.DictReader((folder/f'reviewer-{n}-ai-reviewed.csv').open(encoding='utf-8-sig')))
  assert len(rows)==len(scored)
  for a,b in zip(rows,scored):
   assert all(a[k]==b[k] for k in ['blind_id','query_id','query','recipe_id','title','source_url'])
   assert int(b['relevance_0_1_2'])==labels[a['blind_id']][0] and b['reason']==labels[a['blind_id']][1] and b['reviewer'].startswith('AI-assisted')
  assert hashlib.sha256((base/f'human-review/reviewer-{n}.csv').read_bytes()).hexdigest()==assign[str(n)]['original_sha256']
  c=Counter(labels[r['blind_id']][0] for r in rows);stats.append(dict(reviewer=n,rows=len(rows),fully_relevant=c[2],partly_relevant=c[1],not_relevant_or_exclusion_violation=c[0]))
  cards=[]
  for row in rows:
   r=pool[row['blind_id']];score,reason=labels[row['blind_id']]
   cards.append('<article><p class="score">'+esc(row['blind_id'])+' | Score '+str(score)+' / 2</p><h2>'+esc(r['query'])+'</h2><h3>'+esc(r['title'])+'</h3><p class="reason">'+esc(reason)+'</p><p>AI review: '+esc(provenance[row['blind_id']])+'</p><p><a href="'+esc(r['source_url'],quote=True)+'">Original source</a></p><details><summary>Original ingredients and methods</summary><ul>'+''.join('<li>'+esc(s)+'</li>' for s in r['ingredients'])+'</ul><ol>'+''.join('<li>'+esc(s)+'</li>' for s in r['instructions'])+'</ol></details></article>')
  (folder/f'reviewer-{n}-ai-reviewed.html').write_text('<!doctype html><html lang="en"><meta charset="utf-8"><title>Reviewer '+str(n)+' AI-assisted review</title><style>'+css+'</style><h1>Reviewer '+str(n)+': AI-assisted review</h1><p>'+str(len(rows))+' assignments. 2 = fully satisfies the complete query; 1 = partially useful; 0 = unrelated or violates an explicit exclusion. Original human assignment files are unchanged. These labels are AI-assisted, not human gold labels.</p>'+''.join(cards)+'</html>')
 budget=json.loads((ROOT/'data/processed/independent-eval-v1-budget.json').read_text());cost=Decimal(budget['reserved_or_spent_usd']);extra=cost-Decimal('.33567750')
 counts=Counter(v[0] for v in labels.values())
 summary=dict(review_kind='AI-assisted source-text judgments, not independent human gold labels',unique_query_recipe_pairs=410,total_assignment_rows=sum(s['rows'] for s in stats),duplicate_assignment_rows=40,human_labels_completed_by_this_task=0,source_manual_csvs_unchanged=True,prior_reviewer1_judgments_preserved=True,unique_grades=dict(counts),per_assignment=stats,provenance_counts=dict(Counter(provenance.values())),codex_quality_checked_model_labels=len(audit['quality_checked_ids']),codex_adjudications=len(audit['overrides']),literal_model_evidence_checks='All 277 preliminary model labels supplied source-literal evidence fragments.',no_inter_rater_agreement_claim='Repeated assignments reuse the same judgment; no independent-rater agreement metric is valid.',additional_google_model_calls=35,this_review_google_cost_estimate_usd=str(extra),evaluation_cumulative_cost_estimate_usd=str(cost),evaluation_allocation_usd='1',combined_known_project_cost_estimate_usd=str(Decimal(budget['prior_spend_or_reservation_usd_estimate'])+cost),project_authorized_limit_usd='20')
 (folder/'summary.json').write_text(json.dumps(summary,indent=2)+'\n')
 rows=''.join('<tr><td><a href="reviewer-'+str(s['reviewer'])+'-ai-reviewed.html">Reviewer '+str(s['reviewer'])+'</a></td><td>'+str(s['rows'])+'</td><td>'+str(s['fully_relevant'])+'</td><td>'+str(s['partly_relevant'])+'</td><td>'+str(s['not_relevant_or_exclusion_violation'])+'</td></tr>' for s in stats)
 (folder/'index.html').write_text('<!doctype html><html lang="zh"><meta charset="utf-8"><title>全部审核结果</title><style>'+css+'</style><h1>四份 AI 辅助审核结果</h1><p>四份共 450 行，去重后 410 个问题与菜谱组合。每行已有评分和英文理由。重复项复用同一结论，不能据此计算独立审核者的一致性。原人工表格未改动，这些评分不计作人工审核。</p><p>0＝不相关或违反明确排除条件；1＝部分符合；2＝符合完整问题。</p><table><tr><th>打开结果</th><th>行数</th><th>2 分</th><th>1 分</th><th>0 分</th></tr>'+rows+'</table><p>既有 reviewer-1 的 113 条结论全部保留。新增记录中，20 条由 Codex 直接审核，277 条由 Gemini 3.8 Flash 初评。Codex 另核对 '+str(len(audit['quality_checked_ids']))+' 条边界或类型敏感记录，并对 '+str(len(audit['overrides']))+' 条评分或理由作了有依据的调整。初评与调整均留档。</p></html>')
 (folder/'REVIEW-NOTES.md').write_text('''# AI-assisted review completion

All four assignments are scored. These are AI-assisted relevance judgments, not human or external gold labels. Original human CSVs and prior reviewer-1 judgments remain unchanged. Method/rank identities were not supplied to the grading API. Duplicate assignments reuse the same label and do not establish independent reviewer agreement.

Score 2 satisfies the full food/type/preparation/exclusion request. Score 1 is partially useful or lacks evidence for one required part. Score 0 has no substantive match or violates an explicit exclusion. Unexcluded additional foods are allowed. The model suggestions are retained in `model-batches/`; Codex changes are documented in `codex-adjudications.json`. Label provenance is recorded per unique pair.

The assigned pool mixes outputs of several methods and deliberately includes weak matches. Its grade distribution is not the app's overall accuracy. No automatic benchmark score, original recipe or production application was modified by this review. Source instructions were assessed as supplied; live URLs, food safety and nutrition accuracy were not certified.
''')
 return summary

if __name__=='__main__':
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('folder',type=Path);a=p.parse_args();print(json.dumps(package(a.folder),indent=2))
