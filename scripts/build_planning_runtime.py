"""Build the versioned 100k runtime repository; no model calls."""
import argparse,json,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'src'))
from meal_agent.planning_repository import build
if __name__=='__main__':
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--release',type=Path,default=ROOT/'data/delivery/mealplan-100k-v1');a=p.parse_args();print(json.dumps(build(ROOT,a.release),indent=2))
