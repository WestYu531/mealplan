"""Finish consolidation after the existing budgeted runner stops.

Never starts/retries model calls. Unknown in-flight billing stops consolidation.
"""
import hashlib,json,sys,time
from datetime import datetime,timezone
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'scripts'))
from consolidate_existing_planning_data import run as consolidate
from trial_master_preparation_recovery import run as trial

def run():
    job=ROOT/'data/processed/m5-data/100k-annotation-job-20261203T045416421997Z';statepath=job/'annotation-results/state.json'
    statuspath=ROOT/'data/processed/m5-data/delivery-phase-status.json'
    def status(phase,**kw):
        statuspath.write_text(json.dumps(dict(phase=phase,updated_utc=datetime.now(timezone.utc).isoformat(),new_model_calls_by_finalizer=0,**kw),indent=2)+'\n')
    status('waiting_existing_budgeted_runner')
    try:
        for _ in range(960):
            try:
                raw=statepath.read_bytes();s=json.loads(raw)
            except json.JSONDecodeError:
                time.sleep(5);continue
            if not any(b['status']=='reserved' for b in s['batches']) and time.time()-statepath.stat().st_mtime>90:
                if s.get('status') not in {'annotation_pass_complete_not_qualified','budget_or_request_limit_reached'}:raise RuntimeError('Unknown runner terminal status')
                break
            time.sleep(15)
        else:raise RuntimeError('Runner still active or reservations unresolved after four hours; checkpoint preserved')
        assert s['charged_or_reserved_usd_estimate']<=14.97
        status('consolidating_frozen_cache',completed_annotation_cases=len(s['completed_case_ids']),cost_and_reservation_estimate_including_pilot=s['charged_or_reserved_usd_estimate']+.03)
        master=consolidate(job,ROOT/'data/processed/m5-data/source-quantity-choices-20261203T075813711967Z')
        trial()
        status('cache_consolidation_complete_target_incomplete',master=str(master.relative_to(ROOT)),remaining_annotation_cases=s['remaining_cases'])
    except Exception as e:
        status('stopped_preserving_results',error_type=type(e).__name__)
        raise
if __name__=='__main__':run()
