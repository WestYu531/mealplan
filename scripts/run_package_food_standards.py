"""Build, check, apply and validate food-specific package/ingredient standards.

--from-base also builds the preceding 87-rule expansion after a fresh raw replay.
Without it, reuse a verified prior expansion via --input-dir or the pinned local
release. No active catalog changes, model calls or network access are performed.
"""
import argparse,subprocess,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path[:0]=[str(ROOT/'src'),str(ROOT/'scripts')]
if __name__=='__main__':
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--input-dir',type=Path);p.add_argument('--output-dir',type=Path);p.add_argument('--from-base',action='store_true');a=p.parse_args()
 if a.from_base and a.input_dir:p.error('--from-base and --input-dir are mutually exclusive')
 if a.from_base:
  from build_nutrition_expansion import build as build_prior
  from apply_nutrition_expansion import run as run_prior
  from validate_nutrition_expansion import validate as validate_prior
  build_prior();subprocess.run([sys.executable,str(ROOT/'scripts/check_nutrition_expansion.py')],cwd=ROOT,check=True);a.input_dir=run_prior();validate_prior(a.input_dir)
 from build_package_food_standards import build
 from apply_package_food_standards import run
 from validate_package_food_standards import validate
 build();subprocess.run([sys.executable,str(ROOT/'scripts/check_package_food_standards.py')],cwd=ROOT,check=True);out=run(a.output_dir,a.input_dir);validate(out)
