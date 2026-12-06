"""Consolidate the completed cloud cache and same-food unit transfers, offline."""
import json,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'scripts'))
from consolidate_existing_planning_data import run as consolidate
from apply_cached_profile_transfer import run as transfer
from build_planning_master import run as build

def run():
    job=ROOT/'data/processed/m5-data/100k-annotation-job-20261203T045416421997Z';state=json.loads((job/'annotation-results/state.json').read_text());assert not any(b['status']=='reserved' for b in state['batches'])
    assert len(state['completed_case_ids'])==19045
    assert state['charged_or_reserved_usd_estimate']+.03<=15
    master=consolidate(job,ROOT/'data/processed/m5-data/source-quantity-choices-20261203T075813711967Z')
    recovered=transfer(master,job)
    pointer=json.loads((ROOT/'data/processed/m5-data/latest-planning-master.json').read_text())
    final=build(ROOT/pointer['bulk'],ROOT/pointer['quantity_mapping'],recovered/'recovered-master-candidates.jsonl.gz')
    pointer.update(master=str(final.relative_to(ROOT)),cached_unit_transfer=str(recovered.relative_to(ROOT)),status='all_cloud_cases_consolidated_target_not_yet_qualified')
    (ROOT/'data/processed/m5-data/latest-planning-master.json').write_text(json.dumps(pointer,indent=2)+'\n')
    (ROOT/'data/processed/m5-data/delivery-phase-status.json').write_text(json.dumps(dict(phase='all_cloud_cases_consolidated_target_incomplete',master=pointer['master'],completed_annotation_cases=19045,cost_plus_reserved_pilot_usd=state['charged_or_reserved_usd_estimate']+.03,new_model_calls_by_finalizer=0),indent=2)+'\n')
    print(json.dumps(pointer),flush=True)
if __name__=='__main__':run()
