"""Real Streamlit application plus real local inference, isolated data/session writes."""
import argparse
import copy
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile
from unittest.mock import patch
from streamlit.testing.v1 import AppTest

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))
from meal_agent.grounded_answers import digest


def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--output-dir',type=Path,required=True);a=p.parse_args();out=a.output_dir
 if out.exists():raise SystemExit('Preserve previous checks; use a new output directory.')
 out.mkdir(parents=True)
 rows=[]
 with tempfile.TemporaryDirectory(prefix='mealplan-rag-ui-') as folder:
  root=Path(folder);shutil.copytree(ROOT/'config',root/'config')
  (root/'data/verified').mkdir(parents=True)
  shutil.copy2(ROOT/'data/verified/western_catalog.json',root/'data/verified/western_catalog.json')
  (root/'indexes').mkdir();(root/'indexes/planning-v1').symlink_to(ROOT/'indexes/planning-v1',target_is_directory=True)
  with patch.dict(os.environ,{'MEALPLAN_PROJECT_ROOT':str(root)}):
   app=AppTest.from_file(str(ROOT/'app.py'),default_timeout=120)
   app.query_params['mode']='recipes';app.run();assert not app.exception
   app.text_area(key='finder_query').set_value('baked chicken breast')
   next(b for b in app.button if b.label=='Find recipes').click().run();assert not app.exception
   previous=copy.deepcopy(app.session_state['finder_state'])
   app.text_input(key='finder_rag_question').set_value('How is the chicken cooked in these recipes?')
   next(b for b in app.button if b.label=='Answer with evidence').click().run();assert not app.exception
   answer=app.session_state['finder_rag_answer']['result']
   assert answer['status']=='answered' and answer['claims']
   assert any('#evidence-' in m.value for m in app.markdown)
   assert app.get('link_button') and app.get('download_button')
   assert previous==app.session_state['finder_state']
   (out/'search-answer.json').write_text(json.dumps(answer,indent=2))
   rows.append(dict(id='recipe_search_ui',passed=True,citations=len(answer['claims']),search_state_unchanged=True))
   app=AppTest.from_file(str(ROOT/'app.py'),default_timeout=120).run();assert not app.exception
   app.button(key='western_chat_example').click().run();assert not app.exception
   previous=copy.deepcopy(app.session_state['meal_state']);assert previous['quantity_plan']
   session_files={str(f.relative_to(root)):f.read_bytes() for f in (root/'data/processed/sessions').glob('*.json')}
   app.text_input(key='planner_rag_question').set_value('How much protein and energy are in each of my saved lunches?')
   next(b for b in app.button if b.label=='Answer with evidence').click().run();assert not app.exception
   answer=app.session_state['planner_rag_answer']['result']
   assert len(answer['claims'])==3 and all(c['kind']=='computed_plan_fact' for c in answer['claims'])
   assert app.session_state['meal_state']==previous
   assert all((root/f).read_bytes()==body for f,body in session_files.items())
   assert any(b.label=='Open nutrient reference' for b in app.get('link_button'))
   (out/'plan-answer.json').write_text(json.dumps(answer,indent=2))
   rows.append(dict(id='saved_plan_ui',passed=True,citations=3,session_bytes_unchanged=True,plan_unchanged=True))
 summary=dict(passed=all(r['passed'] for r in rows),checks=rows,model_generations=2,paid_api_calls=0,user_sessions_touched=False)
 (out/'summary.json').write_text(json.dumps(summary,indent=2)+'\n');print(json.dumps(summary))


if __name__=='__main__':main()
