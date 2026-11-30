"""M1 gates: synthetic source/nutrient fixtures, real contracts, no network."""
import copy
import importlib.util
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
import hashlib
import io

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))
sys.path.insert(0,str(ROOT/'scripts'))
from meal_agent.recipe_dataset import compile_dataset, content_digest
from meal_agent.western_catalog import adapt_western_dataset
from meal_agent.western_data_quality import audit_western_data, classify_ingredient
from meal_agent.quantified import catalog_digest, load_active_catalog, plan_quantified
from meal_agent.quantified_storage import save_quantified, load_quantified
from activate_western_catalog import activate
from check_western_data import report_markdown
import check_western_data


class WesternDataQualityTests(unittest.TestCase):
    def setUp(self):
        folder=ROOT/'config/western_recipes_en_v1'
        names=['recipes','foods','sources','ingredient_lexicon','planning_policy','staple_components','data_contract']
        self.config={name:json.loads((folder/(name+'.json')).read_text()) for name in names}
        self.references={(food['source'],food['fdc_id']):{'description':food['expected_description'],
            'foodNutrients':[{'nutrient':{'id':n,'unitName':u},'amount':v} for n,u,v in
                [(1008,'kcal',200),(1003,'g',10),(1004,'g',5),(1005,'g',20)]]}
            for food in self.config['foods'].values()}
        self.snapshots={}
        for source in self.config['sources']['sources']:
            body=json.dumps({'recipe_data':{'title':source['title'],'url':source['url']}})
            source['sha256']=hashlib.sha256(body.encode()).hexdigest()
            self.snapshots[source['key']]=body
        self.dataset=compile_dataset(self.config['recipes'],self.config['foods'],self.config['sources'],self.references,self.snapshots)
        self.archives=copy.deepcopy(self.config['data_contract']['archive_sha256'])

    def audit(self):
        c=self.config
        return audit_western_data(self.dataset,c['recipes'],c['foods'],c['sources'],self.references,self.snapshots,
             c['ingredient_lexicon'],c['planning_policy'],c['staple_components'],c['data_contract'],self.archives)

    def test_valid_release_reports_pairing_gaps_without_certifying_lunches(self):
        result=self.audit()
        self.assertTrue(result['activation_allowed'])
        s=result['summary']
        self.assertEqual(s['calculation_ready_recipes'],40)
        self.assertEqual((s['main_dishes'],s['vegetable_sides'],s['ingredient_rows']),(34,6,365))
        self.assertEqual((s['mains_missing_staple'],s['mains_missing_vegetable']),(24,9))
        self.assertEqual(s['method_review_flags'],0)
        self.assertTrue(all(not r['standalone_lunch_certified'] for r in result['recipe_readiness']))
        rows={r['id']:r for r in result['recipe_readiness']}
        self.assertEqual(rows['B04']['staple_food_ids'],[]) # Patties do not imply buns.
        self.assertEqual(rows['C03']['staple_food_ids'],[]) # Coating flour/crumbs are not a staple portion.
        self.assertIn('pasta',rows['C04']['staple_food_ids'])
        self.assertEqual(rows['V01']['missing_components'],['protein_main','staple'])
        self.assertIn('not nutritional',self.config['planning_policy']['basis'])
        self.assertIn('offline',report_markdown(result))

    def test_categories_and_food_forms_are_never_silently_converted_to_stock(self):
        lex=self.config['ingredient_lexicon']
        for term in ['chicken','鸡肉','vegetables','fish','salmon','ground beef','rice']:
            with self.subTest(term=term):
                row=classify_ingredient(term,lex)
                self.assertEqual(row['status'],'clarification_required')
                self.assertNotIn('food_id',row)
        self.assertEqual(classify_ingredient('rice',lex)['candidate_food_ids'],[])
        self.assertEqual(classify_ingredient('  CHICKEN  BREAST ',lex)['food_id'],'chicken_breast')
        self.assertTrue(classify_ingredient('chicken breast',lex)['basis_confirmation_required'])
        for term in ['cooked chicken breast','熟鸡胸肉','steamed broccoli']:
            self.assertEqual(classify_ingredient(term,lex)['status'],'unsupported_form')
        self.assertEqual(classify_ingredient('dragon fruit',lex)['status'],'unknown')

    def test_alias_collision_and_state_mismatch_block_release(self):
        lex=self.config['ingredient_lexicon']['foods']
        lex['chicken_thigh']['aliases'].append('chicken breast')
        result=self.audit()
        self.assertFalse(result['activation_allowed'])
        self.assertTrue(any(i['code']=='lexicon_integrity' for i in result['issues']))
        lex['chicken_thigh']['aliases'].pop()
        lex['pasta']['state']='raw'
        self.assertFalse(self.audit()['activation_allowed'])

    def test_missing_negative_and_wrong_unit_macros_are_not_zero_filled(self):
        key=('sr_legacy',self.config['foods']['pasta']['fdc_id'])
        original=copy.deepcopy(self.references[key])
        for change in ['missing','negative','wrong_unit']:
            with self.subTest(change=change):
                self.references[key]=copy.deepcopy(original)
                nutrients=self.references[key]['foodNutrients']
                if change=='missing': nutrients.pop(1)
                elif change=='negative': nutrients[1]['amount']=-1
                else: nutrients[1]['nutrient']['unitName']='mg'
                result=self.audit()
                self.assertFalse(result['activation_allowed'])
                self.assertTrue(any(i['scope']=='food' and i['id']=='pasta' for i in result['issues']))

    def test_recipe_macro_tampering_and_stale_formulation_block_release(self):
        original=copy.deepcopy(self.dataset)
        self.dataset['recipes'][0]['nutrition_per_base_serving']['energy_kcal']='0'
        self.dataset['dataset_sha256']=content_digest(self.dataset)
        self.assertFalse(self.audit()['activation_allowed'])
        self.dataset=original
        self.config['recipes']['recipes'][0]['ingredients_g']['olive_oil']='20'
        self.assertFalse(self.audit()['activation_allowed'])

    def test_bad_units_or_gram_amounts_block_calculation(self):
        original=copy.deepcopy(self.dataset)
        for change in ['basis','missing','negative']:
            with self.subTest(change=change):
                self.dataset=copy.deepcopy(original)
                if change=='basis': self.dataset['foods']['chicken_breast']['weight_basis']='cooked grams'
                else: self.dataset['recipes'][0]['ingredients_g']['chicken_breast']=None if change=='missing' else '-1'
                self.dataset['dataset_sha256']=content_digest(self.dataset)
                result=self.audit()
                self.assertFalse(result['activation_allowed'])
                self.assertFalse(result['recipe_readiness'][0]['calculation_ready'])

    def test_snapshot_identity_and_citation_mismatch_are_blocked(self):
        source=self.config['sources']['sources'][0]
        source['url']='https://en.wikibooks.org/wiki/Cookbook:Other_Recipe'
        result=self.audit()
        self.assertFalse(result['activation_allowed'])
        self.assertTrue(any(i['id']=='C01' and i['severity']=='blocking' for i in result['issues']))

    def test_changed_usda_archive_blocks_reproducibility(self):
        self.archives['foundation']='0'*64
        result=self.audit()
        self.assertFalse(result['activation_allowed'])
        self.assertEqual(result['summary']['calculation_ready_recipes'],0)

    def test_staples_use_exact_existing_food_profiles_and_expose_allergens(self):
        result=self.audit()
        components={c['id']:c for c in result['staple_components']}
        self.assertEqual(components['ST01']['ingredients_g'],{'pasta':'70'})
        self.assertEqual(components['ST01']['nutrition_per_base_serving']['energy_kcal'],'140')
        self.assertEqual(components['ST01']['declared_allergens'],['wheat'])
        self.assertIn('barley_gluten',components['ST02']['declared_allergens'])
        self.assertEqual(components['ST03']['food_references']['potato']['state'],'raw')
        self.config['staple_components']['components'][0]['ingredients_g']['pasta']='NaN'
        self.assertFalse(self.audit()['activation_allowed'])

    def test_method_keyword_flags_are_review_items_not_claims_of_validation(self):
        self.dataset['recipes'][0]['instructions'][0]='Heat the oven.'
        self.config['recipes']['recipes'][0]['instructions'][0]='Heat the oven.'
        # The other steps do not mention the carrot or potato by name.
        result=self.audit()
        self.assertTrue(any(i['code']=='method_mention_not_found' for i in result['issues']))
        self.assertEqual(result['summary']['kitchen_validated_recipes'],0)

    def test_activation_blocks_invalid_data_without_touching_live_catalog(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory)
            folder=root/'data/verified'
            folder.mkdir(parents=True)
            live=folder/'western_catalog.json'
            live.write_text('preserve this existing file')
            with patch('activate_western_catalog.audit_project',return_value=({'activation_allowed':False},{})):
                with self.assertRaises(ValueError): activate(root)
            self.assertEqual(live.read_text(),'preserve this existing file')
            self.assertFalse((folder/'catalog-archive').exists())

    def test_activation_archives_previous_catalog_and_old_plan_still_restores(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory)
            folder=root/'data/verified';folder.mkdir(parents=True)
            previous=adapt_western_dataset(self.dataset)
            previous['recipes'][0]['steps'][0]='Previous method version.'
            previous['catalog_sha256']=catalog_digest(previous)
            (folder/'western_catalog.json').write_text(json.dumps(previous))
            old=plan_quantified(previous,{'days':1,'protein_groups':['chicken']})
            identifier,_=save_quantified(root,old,previous)
            processed=root/'data/processed/western-recipes-en-v1';processed.mkdir(parents=True)
            (processed/'dataset.json').write_text(json.dumps(self.dataset))
            with patch('activate_western_catalog.audit_project',return_value=(self.audit(),self.config)):
                _,current=activate(root)
            self.assertNotEqual(current['catalog_sha256'],previous['catalog_sha256'])
            self.assertEqual(load_active_catalog(root),current)
            self.assertEqual(load_quantified(root,identifier),old)
            (folder/'western_catalog.json').write_text('broken current file')
            self.assertEqual(load_active_catalog(root,old),previous)
            with self.assertRaises(ValueError): load_active_catalog(root,{'catalog_sha256':'../../etc/passwd'})

    def test_cli_missing_inputs_remove_stale_pass_outputs_and_return_failure(self):
        with tempfile.TemporaryDirectory() as directory:
            folder=Path(directory)/'report';folder.mkdir()
            for name in ['quality_report.json','planning_readiness.json','ingredient_dictionary.csv']:
                (folder/name).write_text('old passing report')
            with patch.object(sys,'argv',['check_western_data.py','--output-dir',str(folder),'--overwrite']), \
                 patch('check_western_data.audit_project',side_effect=FileNotFoundError('Missing source archive')), \
                 patch('sys.stdout',new_callable=io.StringIO):
                self.assertEqual(check_western_data.main(),2)
            self.assertFalse((folder/'quality_report.json').exists())
            self.assertFalse((folder/'planning_readiness.json').exists())
            self.assertFalse((folder/'ingredient_dictionary.csv').exists())
            self.assertFalse(json.loads((folder/'input-error.json').read_text())['activation_allowed'])

    def test_cli_refuses_a_protected_data_output_directory(self):
        with patch.object(sys,'argv',['check_western_data.py','--output-dir',str(ROOT/'data/verified/new-report'),'--overwrite']), \
             patch('check_western_data.audit_project') as run, patch('sys.stderr',new_callable=io.StringIO):
            with self.assertRaises(SystemExit) as stopped: check_western_data.main()
            self.assertEqual(stopped.exception.code,2)
            run.assert_not_called()


if __name__=='__main__': unittest.main()
