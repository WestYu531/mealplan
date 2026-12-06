"""Rebuild the runtime in an empty directory from frozen data; no web/model calls."""
import argparse
import json
from pathlib import Path
import sys
import tempfile
ROOT=Path(__file__).resolve().parents[1];sys.path[:0]=[str(ROOT/'src'),str(ROOT/'scripts')]
from runtime_support import install
from meal_agent.planning_repository import build,DB_PATH,digest,metadata


def verify(root,support):
    with tempfile.TemporaryDirectory(prefix='mealplan-rebuild-') as tmp:
        isolated=Path(tmp);install(isolated,support)
        report=build(isolated,root/'data/delivery/mealplan-100k-v1')
        actual=digest(isolated/DB_PATH);expected=digest(root/DB_PATH)
        return {'passed':actual==expected and report==metadata(root),'runtime_sha256':actual,'installed_runtime_sha256':expected,
                'source_dataset_sha256':report['dataset_sha256'],'recipe_count':report['recipe_count'],
                'empty_directory_rebuild':True,'web_requests':0,'paid_model_calls':0,'support_package_sha256':digest(support)}

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--support',type=Path,default=ROOT/'data/delivery/mealplan-runtime-support-v1.tar.gz');p.add_argument('--output',type=Path,required=True);a=p.parse_args()
    if a.output.exists():p.error('Keep previous reproduction evidence; use a new output file.')
    report=verify(ROOT,a.support);a.output.parent.mkdir(parents=True,exist_ok=True);a.output.write_text(json.dumps(report,indent=2)+'\n');print(json.dumps(report));raise SystemExit(0 if report['passed'] else 2)
