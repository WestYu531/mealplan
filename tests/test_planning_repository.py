"""Small local fixtures cover runtime versioning, retrieval and plan preservation."""
import copy
import json
from pathlib import Path
import shutil
import sqlite3
import sys
import tempfile
import unittest
import zlib

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))
from meal_agent.planning_repository import (DB_PATH,POLICY_VERSION,bind,candidate_ids,
    prepare_candidates,load_runtime_catalog,registry,model_foods,pack,food_group)
from meal_agent.quantified import (load_catalog,catalog_digest,plan_quantified,
    validate_plan,replace_quantified,load_active_catalog)
from meal_agent.quantified_storage import save_quantified,load_quantified
from meal_agent.planning_discovery import search


class RepositoryTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name)
        from expansion_fixture import expanded_catalog
        base=expanded_catalog()
        folder=self.root/'data/verified';folder.mkdir(parents=True)
        (folder/'western_catalog.json').write_text(json.dumps(base))
        self.base=base
        rows=[copy.deepcopy(r) for r in base['recipes'] if r['role']=='protein_dish']
        self.rows=rows
        template=copy.deepcopy(base)
        template.update(catalog_family='source_runtime_en_v1',recipes=[r for r in base['recipes'] if r['role']=='vegetable_side'],
            runtime_repository={'dataset_sha256':'a'*64,'policy_version':POLICY_VERSION,'recipe_count':len(rows)})
        template['ingredient_lexicon']['supports_explicit_prepared_profiles']=True
        template['catalog_sha256']=catalog_digest(template)
        target=self.root/DB_PATH;target.parent.mkdir(parents=True)
        with sqlite3.connect(target) as c:
            c.executescript('CREATE TABLE metadata(key TEXT PRIMARY KEY,value TEXT); CREATE TABLE recipes(id TEXT PRIMARY KEY,title TEXT,role TEXT,protein_group TEXT,payload BLOB); CREATE TABLE ingredients(recipe_id TEXT,food_id TEXT,grams REAL); CREATE VIRTUAL TABLE recipe_fts USING fts5(recipe_id UNINDEXED,title,ingredients,methods);')
            info={'schema_version':POLICY_VERSION,'dataset_sha256':'a'*64,'recipe_count':len(rows),'main_candidates':len(rows)}
            c.executemany('INSERT INTO metadata VALUES(?,?)',[('manifest',pack(info)),('catalog',pack(template))])
            for r in rows:
                c.execute('INSERT INTO recipes VALUES(?,?,?,?,?)',(r['id'],r['title'],r['role'],r['group'],zlib.compress(pack(r).encode())))
                c.executemany('INSERT INTO ingredients VALUES(?,?,?)',[(r['id'],k,float(g)) for k,g in r['ingredients'].items()])
                c.execute('INSERT INTO recipe_fts VALUES(?,?,?,?)',(r['id'],r['title'],' '.join(r['ingredients']),' '.join(r['steps'])))
        self.catalog=load_runtime_catalog(self.root)
        self.request={'days':3,'inventory':[{'ingredient':'chicken_breast','quantity':'700','unit':'g'},{'ingredient':'broccoli','quantity':'600','unit':'g'}], 'complete_lunch':True,'required_ingredients':['chicken_breast']}

    def test_required_new_food_gets_retrieval_opportunity(self):
        request={**self.request,'required_ingredients':['salmon']}
        ids=candidate_ids(self.root,{**request,'excluded':[]},limit=4)
        self.assertTrue(any(r['id'] in ids and 'salmon' in r['ingredients'] for r in self.rows))

    def test_stocked_fish_gets_opportunity_without_becoming_mandatory(self):
        request={**self.request,'required_ingredients':[], 'inventory':[{'ingredient':'chicken_breast','quantity':'700','unit':'g'},{'ingredient':'salmon','quantity':'200','unit':'g'}],'excluded':[]}
        ids=candidate_ids(self.root,request,limit=4)
        self.assertTrue(any(r['id'] in ids and 'salmon' in r['ingredients'] for r in self.rows))
        self.assertEqual(request['required_ingredients'],[])

    def test_exclusion_is_enforced_before_candidate_limit(self):
        ids=candidate_ids(self.root,{**self.request,'excluded':['chicken_breast']},limit=4)
        self.assertTrue(ids)
        self.assertTrue(all('chicken_breast' not in r['ingredients'] for r in self.rows if r['id'] in ids))

    def test_version_change_rejects_without_mutating_catalog(self):
        before=copy.deepcopy(self.catalog)
        self.catalog['runtime_repository']['dataset_sha256']='b'*64
        with self.assertRaisesRegex(ValueError,'version changed'):prepare_candidates(self.catalog,self.request)
        self.assertEqual(self.catalog['recipes'],before['recipes'])

    def test_save_restore_and_failed_swap_preserve_valid_snapshot(self):
        plan=plan_quantified(self.catalog,self.request);validate_plan(plan,self.catalog)
        name,_=save_quantified(self.root,plan,self.catalog)
        self.assertEqual(load_quantified(self.root,name),plan)
        restored=load_active_catalog(self.root,plan)
        self.assertEqual(restored['catalog_sha256'],self.catalog['catalog_sha256'])
        before=copy.deepcopy(restored)
        result=replace_quantified(restored,plan,1,protein_groups=['legume'])
        self.assertEqual(result['status'],'no_alternative')
        self.assertEqual(restored,before);validate_plan(result['plan'],restored)

    def test_failed_replan_keeps_displayed_snapshot_usable(self):
        plan=plan_quantified(self.catalog,self.request);before=copy.deepcopy(self.catalog)
        failed=plan_quantified(self.catalog,{**self.request,'excluded':['chicken_breast']})
        self.assertEqual(failed['status'],'search_limited')
        self.assertEqual(self.catalog,before);validate_plan(plan,self.catalog)
        with self.assertRaises(ValueError):replace_quantified(self.catalog,plan,1,protein_groups=['invented'])
        self.assertEqual(self.catalog,before)

    def test_old_catalog_plan_remains_restorable(self):
        plan=plan_quantified(self.base,self.request)
        self.assertEqual(load_active_catalog(self.root,plan),self.base)

    def test_sparse_model_context_and_explicit_prepared_form(self):
        used={'900001':{'description':'Chicken, breast, cooked','food_category':'Poultry Products','per_100g':self.base['foods']['chicken_breast']['per_100g']}}
        foods,_=registry(self.base,used)
        self.assertEqual(foods['fdc_900001']['source_form'],'cooked')
        self.assertEqual(foods['fdc_900001']['state'],'as_sold')
        self.assertNotEqual(foods['fdc_900001']['fdc_id'],foods['chicken_breast']['fdc_id'])
        catalog={**self.catalog,'foods':foods}
        context=model_foods(catalog,'cooked chicken breast',{})
        self.assertIn('fdc_900001',context)
        self.assertLessEqual(len(context),len(self.base['foods'])+12)

    def test_confirmed_display_labels_do_not_reopen_identity_question(self):
        from meal_agent.western_data_quality import classify_ingredient
        lex=self.catalog['ingredient_lexicon']
        for key in ['chicken_breast','broccoli','pasta']:
            result=classify_ingredient(self.catalog['foods'][key]['label'],lex,self.catalog['foods'])
            self.assertEqual(result['status'],'exact')
            self.assertEqual(result['food_id'],key)

    def test_usda_aggregate_categories_do_not_change_species(self):
        category='Lamb, Veal, and Game Products'
        self.assertEqual(food_group('Lamb, ground, raw',category),'lamb')
        self.assertEqual(food_group('Veal, ground, raw',category),'beef')
        self.assertEqual(food_group('Game meat, deer, raw',category),'other_protein')
        self.assertEqual(food_group('Crustaceans, crab, raw','Finfish and Shellfish Products'),'other_protein')

    def test_unverified_time_filter_never_silently_ignored(self):
        with self.assertRaisesRegex(ValueError,'time'):search(self.root,{'max_minutes':20})

    def test_final_source_check_is_independent_of_candidate_search(self):
        from meal_agent.quantified import catalog_digest
        plan=plan_quantified(self.catalog,self.request)
        target=next(r for r in self.catalog['recipes'] if r['id']==plan['meals'][0]['recipe_id'])
        target.update(source_dataset='mealplan-100k-v1',original_ingredients=['raw chicken'],steps=['https://example.org/recipe'])
        self.catalog['catalog_sha256']=catalog_digest(self.catalog)
        plan['catalog_sha256']=self.catalog['catalog_sha256']
        with self.assertRaisesRegex(ValueError,'quality/exclusion'):
            validate_plan(plan,self.catalog)

    def test_required_food_survives_rejection_of_first_sources(self):
        fish=copy.deepcopy(next(r for r in self.rows if 'salmon' in r['ingredients']))
        chicken=copy.deepcopy(next(r for r in self.rows if 'chicken_breast' in r['ingredients']))
        target=self.root/DB_PATH
        with sqlite3.connect(target) as c:
            for i in range(40):
                r=copy.deepcopy(chicken);r['id']=f'!chicken-{i:03}'
                c.execute('INSERT INTO recipes VALUES(?,?,?,?,?)',(r['id'],r['title'],r['role'],r['group'],zlib.compress(pack(r).encode())))
                c.executemany('INSERT INTO ingredients VALUES(?,?,?)',[(r['id'],k,float(v)) for k,v in r['ingredients'].items()])
            for i in range(3):
                r=copy.deepcopy(fish);r.update(id=f'!bad-fish-{i}',source_dataset='mealplan-100k-v1',steps=['https://example.org/incomplete'])
                c.execute('INSERT INTO recipes VALUES(?,?,?,?,?)',(r['id'],r['title'],r['role'],r['group'],zlib.compress(pack(r).encode())))
                c.executemany('INSERT INTO ingredients VALUES(?,?,?)',[(r['id'],k,float(v)) for k,v in r['ingredients'].items()])
        ids=candidate_ids(self.root,{**self.request,'required_ingredients':['salmon'],'excluded':[]},limit=4)
        self.assertIn(fish['id'],ids)
        self.assertFalse(any(k.startswith('!bad-fish') for k in ids))

    def test_historical_quality_policy_keeps_saved_snapshot_loadable(self):
        plan=plan_quantified(self.catalog,self.request)
        for policy in ['source-quality-1','source-quality-2']:
            historical=copy.deepcopy(plan);historical['source_quality_policy']=policy
            name,_=save_quantified(self.root,historical,self.catalog)
            self.assertEqual(load_quantified(self.root,name),historical)
        unknown=copy.deepcopy(plan);unknown['source_quality_policy']='source-quality-unknown'
        with self.assertRaises(ValueError):validate_plan(unknown,self.catalog)

if __name__=='__main__':unittest.main()
