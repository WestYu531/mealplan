"""Validate and activate M4 document screening; no model or network calls."""
from pathlib import Path
import json
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))
from meal_agent.meal_prep_data import activate_prep_library,review_markdown


def main():
    library=activate_prep_library(ROOT)
    folder=ROOT/'data/processed/meal-prep-review-v1';folder.mkdir(parents=True,exist_ok=True)
    (folder/'review.md').write_text(review_markdown(library))
    (folder/'review.json').write_text(json.dumps(library,ensure_ascii=False,indent=2)+'\n')
    counts={role:sum(r['eligible_for_m4'] and r['role']==role for r in library['reviews']) for role in ['protein_dish','vegetable_side','staple_component']}
    print(json.dumps({'activated':True,'screened':len(library['reviews']),
        'project_candidates':counts,'kitchen_tested':0,'review':str(folder/'review.md'),'library_sha256':library['library_sha256']}))


if __name__=='__main__':main()
