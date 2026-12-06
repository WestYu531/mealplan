import json,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'src'))
from meal_agent.planning_vectors import build
if __name__=='__main__':print(json.dumps(build(ROOT)))
