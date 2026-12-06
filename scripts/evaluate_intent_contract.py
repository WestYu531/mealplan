"""Run a frozen live intent contract with schema-checked expectations and a shared budget."""
import argparse,json,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path[:0]=[str(ROOT/'src'),str(ROOT/'scripts')]
from meal_agent.intent import FIELDS,QUANTITY_PROPERTIES
from meal_agent.planning_repository import digest
from evaluate_independent import intent_eval
from acceptance_budget import AcceptanceBudget

def validate_expectations(contract):
 for case in contract['intent']:
  expected=case['expected']
  if set(expected.get('fields',{}))-set(FIELDS):raise ValueError('Unknown top-level expectation field in '+case['id'])
  if set(expected.get('qfields',{}))-set(QUANTITY_PROPERTIES):raise ValueError('Unknown quantity expectation field in '+case['id'])
 return contract
if __name__=='__main__':
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--contract',type=Path,required=True);p.add_argument('--output-dir',type=Path,required=True);p.add_argument('--budget-ledger',type=Path,required=True);a=p.parse_args();c=validate_expectations(json.loads(a.contract.read_text()))
 if a.output_dir.exists():raise ValueError('Preserve the first live run; choose a new experiment.')
 a.output_dir.mkdir(parents=True);snapshot=dict(contract_sha256=digest(a.contract),production_code_sha256={str(f.relative_to(ROOT)):digest(f) for f in sorted((ROOT/'src/meal_agent').glob('*.py'))})
 (a.output_dir/'preregistration.json').write_text(json.dumps(snapshot,indent=2)+'\n')
 intent_eval(ROOT,a.output_dir,c,AcceptanceBudget(a.budget_ledger,'1'))
