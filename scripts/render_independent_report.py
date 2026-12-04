"""Render first-pass evaluation evidence without changing frozen scores or labels."""
import argparse,html,json,statistics
from collections import Counter
from decimal import Decimal
from pathlib import Path


def render(folder):
    folder=Path(folder);intent=json.loads((folder/'intent-results.json').read_text());retrieval=json.loads((folder/'retrieval-results.json').read_text());replay=json.loads((folder/'offline-replay.json').read_text())
    if (folder/'report.md').exists():raise ValueError('Keep the prior rendered report; use a new report version explicitly.')
    pct=lambda x:f'{100*x:.1f}%'
    times=sorted(r['model_elapsed_seconds'] for r in intent['results'] if 'model_elapsed_seconds' in r)
    ci=intent['wilson_95_interval'];status=Counter(r.get('status','error') for r in intent['results']);budget=intent['budget'];cost=Decimal(budget['reserved_or_spent_usd']);prior=Decimal(budget['prior_spend_or_reservation_usd_estimate']);total=cost+prior
    lines=['# Independent evaluation v1 — first-pass results','',
      '## Scope and independence','',
      'This new suite was frozen before outputs were collected: 32 recipe-search requests and 40 live intent cases. Production source hashes and the 100k data version were pinned. No application tuning, automatic retries, discarded failures or test-label changes were used to improve the first-pass result.',
      '', 'Expectations were authored by the coding assistant. They are new held-out-from-tuning development tests, **not independently human-authored gold labels**. Retrieval grades measure declared source-text concepts, **not human semantic relevance**. Team blind review is prepared but currently has zero completed labels.',
      '', '## Live intent extraction and downstream checks','',
      f'- Frozen cases: {intent["frozen_cases"]}; completed: {intent["completed_cases"]}; actual paid requests: {len(budget["requests"])}.',
      f'- Strict whole-case contract pass: **{intent["passed_cases"]}/{intent["frozen_cases"]} ({pct(intent["case_pass_rate"])})**; Wilson 95% interval {pct(ci[0])}–{pct(ci[1])}.',
      f'- Individual scored checks: **{intent["passed_checks"]}/{intent["scored_checks"]} ({pct(intent["passed_checks"]/intent["scored_checks"])})**. These correlated checks must not be treated as independent samples.',
      f'- API/parser exceptions: {sum("error_type" in r for r in intent["results"])}. Model latency median {statistics.median(times):.2f} s; p95 {times[max(0,int(.95*len(times)+.999)-1)]:.2f} s on this machine/run.',
      '- Status distribution: '+', '.join(f'{k}={v}' for k,v in sorted(status.items()))+'.',
      f'- Offline tool/scoring replay: {replay["cases"]} cases, same first-pass results={replay["passed"]}, paid calls={replay["actual_model_calls"]}.',
      '', 'The confidence interval describes this small authored suite; it does not remove selection bias or establish accuracy over all users. Fresh cases intentionally include missing amounts, unsupported constraints and out-of-scope requests, so clarification/unsupported is often the expected outcome.',
      '', '### All first-pass strict failures','', '| Case | Request | Failed frozen check | Actual behavior |','|---|---|---|---|']
    for row in intent['results']:
        if row['passed']:continue
        failed='; '.join(c['check']+'='+str(c.get('actual')) for c in row.get('checks',[]) if not c['passed'])
        vals=[row['id'],row['text'],failed,row.get('message',row.get('error',''))]
        lines.append('| '+' | '.join(v.replace('|','\\|').replace('\n',' ') for v in vals)+' |')
    lines+=['','Post-run qualitative interpretation: I13 preserved a daily protein goal as an unsupported condition rather than `quantity.target_scope`; I14 preserved an unsupported cooking-time condition in text rather than `max_minutes`; I28 used `clarify` rather than `replace` while retaining the fish/day question. These are strict representation mismatches with safe observed behavior. **The raw 37/40 score is retained; it is not retroactively upgraded to 40/40.** No inference about all future follow-up turns is made.',
      '', '## Retrieval comparison','',
      'Thirty ranking queries plus two controls were run with each of four methods (128 runs). All methods received identical query/ingredient/filter requests. Ingredient overlap receives the explicitly supplied ingredient list; this comparison starts after structured input is available and does not score ingredient extraction.',
      '', 'A full match requires every predeclared concept to occur in the original source title/ingredient lines and no forbidden term. Partial matches receive grade 1; full matches grade 2; others grade 0. P@5 uses a denominator of five even if fewer results are returned. nDCG@5 uses the full eligible 100k-corpus grading distribution for the ideal, not only retrieved results.',
      '', '| Method | Source-concept full-match P@5 | Query bootstrap 95% interval | Source-concept nDCG@5 | Median application time | Control passes |','|---|---:|---|---:|---:|---:|']
    for r in retrieval['summary']:
        ci=r['query_bootstrap_95_interval'];lines.append(f'| {r["method"]} | {pct(r["source_concept_full_match_p_at_5"])} | {pct(ci[0])}–{pct(ci[1])} | {r["source_concept_ndcg_at_5"]:.3f} | {r["application_median_seconds"]:.3f} s | {r["control_passed"]}/2 |')
    lines+=['','The current static-vector and equal-RRF hybrid methods do not outperform simple ingredient overlap on this ingredient-focused source-text criterion. This does not show that semantic retrieval is always worse. Human judgments, cuisine/style needs and different query distributions can change the comparison.',
      '', '### Paired comparisons','', '| Comparison | P@5 difference | Paired query bootstrap 95% interval |','|---|---:|---|']
    for r in retrieval['paired_comparisons']:
        ci=r['paired_query_bootstrap_95_interval'];lines.append(f'| {r["comparison"]} | {100*r["mean_p_at_5_difference"]:.1f} percentage points | {100*ci[0]:.1f} to {100*ci[1]:.1f} |')
    lines+=['','## Human review still pending','',
      '`human-review/` contains 410 unique blinded query-recipe pairs, divided among four reviewers. Forty pairs are double-assigned for agreement checking. Method identities and ranks are hidden; source ingredients, methods and citations are supplied. No labels are fabricated. Human relevance precision/nDCG and inter-rater agreement remain unreported until the CSVs are completed.',
      '', '## Cost and reproducibility','',
      f'Live model spend/reservation estimate: **${cost}**, below the $1 evaluation allocation. Prior known project spend/reservation plus this run: **${total}**, below the authorized $20 total. Remaining known budget: **${Decimal(20)-total}**. These are model-call list-price estimates, not a complete Cloud Billing invoice.',
      '', 'The earlier Part 2 product acceptance passed its representative workflows and was not downgraded by budget exhaustion. This new broader evaluation had sufficient budget, completed all 40 calls and retained all failures. Additional money alone is not evidence of higher accuracy.',
      '', 'Reproduce retrieval locally using `scripts/evaluate_independent.py`; replay the frozen parsed outputs with `scripts/replay_independent_intents.py` to verify tools/scoring without paid calls. Regenerating current model outputs is a separate paid experiment and may vary even at temperature zero. Preserve first-pass artifacts and create a declared new suite before claiming held-out improvement after tuning.',
      '', '## Recommended next work','',
      '1. Complete blinded human relevance labels before selecting a retrieval method for overall semantic usefulness.',
      '2. Keep ingredient matching as a strong inventory-focused baseline; investigate hybrid weighting/candidate design on separate development queries.',
      '3. Review the three representation mismatches and define acceptable intent alternatives with the team. Preserve the frozen strict result.',
      '4. Use a fresh evaluation version after any production change; then proceed to endpoint deployment and final report/demo packaging.']
    text='\n'.join(lines)+'\n';(folder/'report.md').write_text(text)
    # Simple standalone HTML keeps metric tables readable without new dependencies.
    blocks=[];table=[]
    for line in lines+['']:
        if line.startswith('|'):
            cells=[c.strip() for c in line.strip('|').split('|')]
            if all(c and set(c)<={'-',':'} for c in cells):continue
            tag='th' if not table else 'td';table.append('<tr>'+''.join('<'+tag+'>'+html.escape(c)+'</'+tag+'>' for c in cells)+'</tr>');continue
        if table:blocks.append('<table>'+''.join(table)+'</table>');table=[]
        if line.startswith('### '):blocks.append('<h3>'+html.escape(line[4:])+'</h3>')
        elif line.startswith('## '):blocks.append('<h2>'+html.escape(line[3:])+'</h2>')
        elif line.startswith('# '):blocks.append('<h1>'+html.escape(line[2:])+'</h1>')
        elif line:blocks.append('<p>'+html.escape(line)+'</p>')
    css='body{font:16px system-ui;background:#f6f8f4;color:#253f32;max-width:1200px;padding:30px;margin:auto;line-height:1.55}table{border-collapse:collapse;background:white;width:100%;font-size:14px}th,td{border:1px solid #ccd6cc;padding:10px;text-align:left;vertical-align:top}h2{margin-top:36px}th{background:#e3ecdf}'
    (folder/'report.html').write_text('<!doctype html><meta charset="utf-8"><title>Independent evaluation v1</title><style>'+css+'</style>'+''.join(blocks))
    return {'strict_intent_pass_rate':intent['case_pass_rate'],'live_model_cost_usd':str(cost),'combined_known_project_usd':str(total),'human_labels_completed':0}

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('folder',type=Path);a=p.parse_args();print(json.dumps(render(a.folder),indent=2))
