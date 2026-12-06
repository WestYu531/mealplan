"""Source feasibility must preserve missingness and distinguish units from gram evidence."""
import csv
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/'src'),str(ROOT/'scripts')]
from meal_agent.allrecipes_audit import LineAuditor, analyze_recipe, instructions, source_url, number
from meal_agent.data_coverage import file_digest
from audit_allrecipes import source_key, group_rows, run
POLICY=json.loads((ROOT/'config/allrecipes_audit_policy.json').read_text())
FOODS={'broccoli':{'label':'Broccoli, raw','aliases':['broccoli']}}


def row(**updates):
    return {'title':'Broccoli','url':'https://www.allrecipes.com/recipe/1/broccoli/','category':'side-dish',
        'ingredients':'1 cup broccoli','directions':'Cook broccoli.','instructions_list':"['Cook broccoli.']",
        'servings':'2','calories':'20','protein_g':'2','fat_g':'1','carbohydrates_g':'3',**updates}


class AllrecipesAuditTests(unittest.TestCase):
    def setUp(self): self.parser=LineAuditor(POLICY,FOODS)

    def test_complete_lines_keep_mass_volume_count_and_package_separate(self):
        cases={'½ cup milk':'volume','1 1/2 pounds mushrooms':'mass','1 (8 ounce) box macaroni':'package_mass',
            '2 large eggs':'count_or_unit_unspecified','2 cloves garlic':'count','salt to taste':'unquantified',
            '1-2 cups milk':'range_or_alternative','1 to 2 cups milk':'range_or_alternative','0 g salt':'invalid_quantity'}
        for text,kind in cases.items():
            with self.subTest(text=text):
                parsed=self.parser.analyze(text);self.assertEqual(parsed['kind'],kind)
                self.assertFalse(parsed['edible_grams_verified'])
        self.assertTrue(self.parser.analyze('1 pinch salt to taste')['vague_or_optional'])
        self.assertTrue(self.parser.analyze('2 tablespoons butter or margarine')['alternative'])

    def test_alias_is_not_an_exact_food_profile_and_missing_food_is_visible(self):
        parsed=self.parser.analyze('100 g broccoli')
        self.assertEqual(parsed['alias_candidate_ids_for_review_only'],['broccoli'])
        self.assertIsNone(parsed['exact_full_profile_id'])
        self.assertEqual(self.parser.analyze('100 g Broccoli, raw')['exact_full_profile_id'],'broccoli')
        result=analyze_recipe(row(ingredients='100 g'),self.parser)
        self.assertFalse(result['all_lines_have_food_text'])
        self.assertFalse(result['precise_calculation_ready'])

    def test_directions_remain_available_if_structured_list_missing(self):
        result=analyze_recipe(row(instructions_list=''),self.parser)
        self.assertFalse(result['instruction_list_valid']);self.assertTrue(result['method_text_available'])
        self.assertIsNone(instructions("__import__('os').system('echo untrusted')"))
        self.assertIsNone(instructions("['valid', None]"))

    def test_url_identity_and_invalid_source_urls(self):
        one=row();two=row(url='https://www.allrecipes.com/recipe/1/renamed/?tracking=1')
        self.assertEqual(source_key(one),source_key(two))
        groups,invalid=group_rows([one,two,row(url='https://example.com/recipe/1')])
        self.assertEqual(len(groups),1);self.assertEqual(invalid,1)
        self.assertEqual(len(next(iter(groups.values()))['variants']),2)
        self.assertIsNone(source_url('https://www.allrecipes.com@evil.example/recipe/1'))
        for value in ['', 'NaN', '-1', '1,2']:self.assertIsNone(number(value))
        self.assertEqual(number('1,152'),1152)
        self.assertIsNone(number('0',integer=True))

    def test_fixed_sample_conflicts_and_repeated_report_do_not_change_source(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);(root/'config').mkdir();(root/'data/verified').mkdir(parents=True)
            for name in ['western_catalog.json','meal_prep_library.json']:(root/'data/verified'/name).write_text('{}')
            (root/'scripts').mkdir();(root/'src/meal_agent').mkdir(parents=True)
            for name in ['scripts/audit_allrecipes.py','src/meal_agent/allrecipes_audit.py','src/meal_agent/calculability_audit.py']:(root/name).write_text('# fixture')
            source=root/'fixture.csv'
            with source.open('w',newline='') as handle:
                writer=csv.DictWriter(handle,fieldnames=POLICY['required_fields']);writer.writeheader()
                writer.writerows([row(),row(title='Conflicting title'),row(url='https://www.allrecipes.com/recipe/2/second/',instructions_list='')])
            policy={**POLICY,'sample_size':2,'expected_sha256':file_digest(source),'expected_bytes':source.stat().st_size}
            (root/'config/allrecipes_audit_policy.json').write_text(json.dumps(policy))
            with patch('audit_allrecipes.obtain',return_value=source),patch('audit_allrecipes.load_active_catalog',return_value={'foods':FOODS}):
                out1,report=run(root,root/'data/processed/m5-data/a')
                out2,again=run(root,root/'data/processed/m5-data/b')
                self.assertEqual(report['full_raw_rows'],3);self.assertEqual(report['unique_source_keys'],2)
                self.assertEqual(report['duplicate_keys_with_critical_field_conflicts'],1)
                self.assertEqual(report['sample_counts']['duplicate_source_conflict'],1)
                self.assertEqual(report['sequential_sample_gates']['structurally_complete_source'],1)
                self.assertEqual(report['precise_calculation_qualified'],0)
                self.assertEqual((out1/'sample-1000.json').read_bytes(),(out2/'sample-1000.json').read_bytes())
                self.assertEqual((out1/'report.json').read_bytes(),(out2/'report.json').read_bytes())
                self.assertEqual(file_digest(source),policy['expected_sha256'])

if __name__=='__main__':unittest.main()
