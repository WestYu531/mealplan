"""Build, check, apply and validate incremental mappings in one command.

Requires the checksum-pinned v1 raw-to-volume pipeline output. Run that pipeline
first on a fresh clone. No LLM, active-catalog change or network call is required.
"""
import argparse,subprocess,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path[:0]=[str(ROOT/'src'),str(ROOT/'scripts')]
if __name__=='__main__':
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--output-dir',type=Path);a=p.parse_args()
 from build_nutrition_expansion import build
 build()
 subprocess.run([sys.executable,str(ROOT/'scripts/check_nutrition_expansion.py')],cwd=ROOT,check=True)
 from apply_nutrition_expansion import run
 from validate_nutrition_expansion import validate
 out=run(a.output_dir);validate(out)
