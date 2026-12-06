"""Offline invariants for recovery: evidence is never silently invented."""
import json
from pathlib import Path
import sys
import tempfile
import unittest

ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/'src'),str(ROOT/'scripts')]
from meal_agent.recipe_recovery import Recovery, methods_digest, unique_subsequence
from meal_agent.recipenlg_audit import title_key
from recover_recipe_evidence import compressed_text


class RecoveryChecks(unittest.TestCase):
    def setUp(self):
        self.recovery=Recovery(json.loads((ROOT/'config/recipe_recovery_policy.json').read_text()),json.loads((ROOT/'config/main_ingredient_candidate_policy.json').read_text()))

    def reference(self,**changes):
        return {'title_key':title_key('Chicken and rice'),'servings':2,'ingredients':['chicken breast','rice'],
                'quantities':['500','1'],'kind':'food_names','source':'foodcom','row':1,
                'method_hash':methods_digest(['Cook chicken and rice.']),**changes}

    def test_unambiguous_abbreviations_and_attached_units(self):
        for raw,unit in [('1 c. rice','cup'),('1c rice','cup'),('1 tbl. oil','tablespoon'),('1 tsp. pepper','teaspoon'),('2 lb. chicken','pound')]:
            with self.subTest(raw=raw):
                self.assertEqual(self.recovery.line(raw)['unit'],unit)
        self.assertEqual(self.recovery.line('2 garlic cloves')['kind'],'count_or_unit_unspecified')

    def test_t_does_not_become_tablespoon_or_teaspoon(self):
        for raw in ['1 t. olive oil','1 T olive oil']:
            line=self.recovery.line(raw)
            self.assertTrue(line['unit_ambiguous'])
            self.assertFalse(line['quantity_clue'])
            self.assertIsNone(line['source_input_mass_g_rational'])

    def test_exact_mass_is_not_edible_mass(self):
        line=self.recovery.line('1 lb. bone-in chicken thighs')
        self.assertEqual(line['source_input_mass_g_rational'],'45359237/100000')
        self.assertIsNone(line['edible_mass_g'])
        self.assertEqual(self.recovery.line('1 fl oz milk')['kind'],'volume')

    def test_package_mass_is_gross_and_cannot_be_assumed_drained(self):
        line=self.recovery.line('2 (16 oz.) cans chickpeas, drained')
        self.assertEqual(line['kind'],'package_mass')
        self.assertEqual(line['package_gross_mass_g_rational'],'45359237/50000')
        self.assertIsNone(line['source_input_mass_g_rational'])
        self.assertIsNone(line['edible_mass_g'])

    def test_alternatives_and_vague_amounts_do_not_get_mass(self):
        for raw in ['1 lb chicken or beef','1-2 lb chicken','1 lb chicken, optional']:
            line=self.recovery.line(raw)
            self.assertFalse(line['quantity_clue'])
            self.assertIsNone(line['source_input_mass_g_rational'])

    def test_source_identity_match_is_not_quantity_alignment(self):
        result=self.recovery.compare('Chicken and rice',['500 g chicken breast','1 c. rice'],self.reference(quantities=['500']))
        self.assertEqual(result['status'],'reference_quantity_alignment_unavailable')
        self.assertFalse(result['numeric_quantities_agree'])

    def test_matching_names_and_amounts_are_recorded_but_conflicts_are_blocked(self):
        lines=['500 g chicken breast','1 c. rice']
        self.assertTrue(self.recovery.compare('Chicken and rice',lines,self.reference())['numeric_quantities_agree'])
        self.assertEqual(self.recovery.compare('Chicken and rice',lines,self.reference(quantities=['400','1']))['status'],'numeric_quantity_conflict')
        self.assertEqual(self.recovery.compare('Chicken and rice',lines,self.reference(ingredients=['beef','rice']))['status'],'ingredient_identity_mismatch')

    def test_numeric_agreement_does_not_erase_cooking_form(self):
        lines=['500 g cooked chicken breast','1 c. rice']
        self.assertEqual(self.recovery.compare('Chicken and rice',lines,self.reference())['status'],'ingredient_identity_mismatch')
        self.assertNotEqual(self.recovery.identity('bone-in chicken'),self.recovery.identity('boneless chicken'))

    def test_optional_mass_is_not_used_in_reference_mass_comparison(self):
        ref=self.reference(kind='full_lines',ingredients=['1 lb chicken, optional'])
        result=self.recovery.compare('Chicken and rice',['1 lb chicken, optional'],ref)
        self.assertEqual(result['status'],'quantity_semantics_unresolved')
        self.assertFalse(result['numeric_quantities_agree'])

    def test_legacy_fraction_corruption_is_only_a_proposal(self):
        ref=self.reference(ingredients=['rice'],quantities=['1/2'])
        outcome=self.recovery.compare('Chicken and rice',['12 c rice'],ref,legacy=True)
        self.assertEqual(outcome['status'],'legacy_fraction_repair_proposed')
        self.assertFalse(outcome['numeric_quantities_agree'])
        self.assertEqual(outcome['fraction_damage_proposals'][0]['reference'],'1/2')

    def test_partial_source_names_need_exact_methods_and_all_numbers(self):
        ref=self.reference(ingredients=['rice'])
        lines=['500 g chicken breast','1 c rice']
        steps=['Cook chicken and rice.']
        outcome=self.recovery.compare('Chicken and rice',lines,ref,steps=steps)
        self.assertEqual(outcome['status'],'partial_names_and_full_quantity_sequence_agree')
        self.assertEqual(outcome['known_reference_name_positions'],[1])
        self.assertTrue(outcome['numeric_quantities_agree'])
        self.assertEqual(self.recovery.compare('Chicken and rice',lines,ref,steps=['A different method.'])['status'],'partial_names_methods_differ')
        self.assertEqual(self.recovery.compare('Chicken and rice',lines,self.reference(ingredients=['rice'],quantities=['500']),steps=steps)['status'],'partial_names_full_quantity_count_mismatch')
        self.assertEqual(self.recovery.compare('Chicken and rice',lines,self.reference(ingredients=['rice'],quantities=['400','1']),steps=steps)['status'],'numeric_quantity_conflict')

    def test_partial_reference_name_mapping_must_be_unique(self):
        self.assertIsNone(unique_subsequence(['rice'],['rice','rice']))
        self.assertEqual(unique_subsequence(['chicken','rice'],['chicken','onion','rice']),[0,2])
        self.assertIsNone(unique_subsequence(['beef'],['chicken','rice']))

    def test_deterministic_compression_has_no_filename_or_clock_dependency(self):
        with tempfile.TemporaryDirectory() as folder:
            a=Path(folder)/'a.gz';b=Path(folder)/'b.gz'
            for p in [a,b]:
                with compressed_text(p) as text:
                    text.write('source evidence\n')
            self.assertEqual(a.read_bytes(),b.read_bytes())


if __name__=='__main__':
    unittest.main()
