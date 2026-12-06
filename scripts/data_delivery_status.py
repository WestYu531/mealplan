"""Print actual local delivery state; intermediate counts are not final delivery."""
import json,subprocess
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];BASE=ROOT/'data/processed/m5-data'
def read(p):return json.loads(p.read_text()) if p.exists() else {}
def alive(pid,needle):
 if not pid:return False
 p=subprocess.run(['ps','-p',str(pid),'-o','stat=','-o','command='],capture_output=True,text=True);return p.returncode==0 and not p.stdout.strip().startswith('Z') and needle in p.stdout
state=read(BASE/'100k-delivery-pipeline-state.json');latest=read(BASE/'latest-delivery-build.json');build=ROOT/latest['path'] if latest else None;report=read(build/'report.json') if build else {};lp=read(BASE/'latest-local-food-job.json');local=read(ROOT/lp['path']/'status.json') if lp else {};runner=read(BASE/'local-food-runner.json');release=ROOT/'data/delivery/mealplan-100k-v1';manifest=read(release/'manifest.json');complete=manifest.get('status')=='complete_100000_source_recipes_reproduction_passed'
print(json.dumps(dict(target=100000,delivered=100000 if complete else 0,release_complete=complete,release_directory=str(release) if complete else None,pipeline_phase=state.get('status','not_started'),pipeline_process_running=alive(state.get('pid'),'complete_100k_delivery.py'),latest_full_build_candidates=report.get('counts',{}).get('whole_recipe_candidates_written',0),latest_full_build_directory=str(build) if build else None,completed_food_cases=local.get('completed',0),accepted_food_reference_proposals=local.get('accepted_food_keys',0),annotation_process_running=alive(runner.get('pid'),'run_compact_local_food_completion.py'),additional_paid_api_calls_by_delivery_pipeline=len(read(BASE/'semantic-review-budget.json').get('requests',[])),additional_review_spend_or_reserved_usd=read(BASE/'semantic-review-budget.json').get('reserved_or_spent_usd','0')),ensure_ascii=False,indent=2))
