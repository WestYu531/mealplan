"""Rebuild the unified master using existing data and cached model responses.

No live model calls. Earlier generations remain immutable. A bulk run supplied
with --bulk must already have passed validate_bulk_food_mappings.py.
"""
import argparse,json,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'scripts'))
from apply_bulk_food_mappings import run as apply_bulk
from validate_bulk_food_mappings import validate as validate_bulk
from map_quantity_choice_candidates import run as map_quantities
from validate_quantity_choice_candidates import validate as validate_quantities
from build_planning_master import run as build_master

def run(job,quantity_source,bulk=None):
    if bulk is None:
        bulk=apply_bulk(job,allow_partial=True);validate_bulk(bulk)
    assert (bulk/'validation.json').is_file()
    quantity_result=map_quantities(quantity_source,job);validate_quantities(quantity_result)
    master=build_master(bulk,quantity_result)
    pointer=dict(master=str(master.relative_to(ROOT)),bulk=str(bulk.relative_to(ROOT)),quantity_mapping=str(quantity_result.relative_to(ROOT)),model_calls=0,status='master_built_target_not_yet_qualified')
    (ROOT/'data/processed/m5-data/latest-planning-master.json').write_text(json.dumps(pointer,indent=2)+'\n')
    print(json.dumps(pointer),flush=True)
    return master

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--job',type=Path,required=True);p.add_argument('--quantity-source',type=Path,required=True);p.add_argument('--bulk',type=Path);a=p.parse_args();run(a.job.resolve(),a.quantity_source.resolve(),a.bulk.resolve() if a.bulk else None)
