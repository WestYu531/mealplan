from pathlib import Path
import sys
import unittest
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'src'))
from meal_agent.local_literal_edits import ordinary_literal,prep_literals,component_literal,project_owned_literals
from meal_agent.intent import empty_intent,empty_quantity


class LiteralEditTests(unittest.TestCase):
    def test_projection_keeps_user_farming_or_cut_qualifiers_without_new_weights(self):
        for food,phrase in [('Atlantic salmon','raw edible farmed Atlantic salmon'),('beef','raw boneless top sirloin beef')]:
            value={**empty_intent('plan'),'ingredient_context':'inventory','quantity':{**empty_quantity(),'items':[{'ingredient':food,'operation':'add','quantity':'200','unit':'g','state':'raw','basis_confirmed':False,'replaces':None}]}}
            changes=project_owned_literals(value,f'I found 200 g of {phrase}, without skin or bones. Add it to my stock and use it in at least one lunch.')
            self.assertIn('source_food_qualifiers',changes);self.assertTrue(value['quantity']['addition_use'])
            self.assertEqual(value['quantity']['items'][0]['quantity'],'200')
            self.assertIn('farmed' if 'salmon' in food else 'top sirloin',value['quantity']['items'][0]['ingredient'])
    def test_component_binding_uses_the_requested_title_and_keeps_day_scope(self):
        options={'staples':[{'id':'ST01','title':'Plain pasta'},{'id':'ST03','title':'Plain boiled russet potato'}]}
        value=component_literal("Replace Thursday's added staple with Plain boiled russet potato; keep the main.",options,prep=True)
        self.assertEqual(value,{'day':4,'role':'staple','id':'ST03'})
        self.assertIsNone(component_literal("Replace Thursday's added staple with Plain pasta.",options))
        value=component_literal('On day 2, replace only the separate staple with Plain pasta. Keep the main, vegetable side, stock and all other conditions.',options)
        self.assertEqual(value,{'day':2,'role':'staple','id':'ST01'})
        self.assertIsNone(component_literal('Replace day 2 staple with Plain pasta and exclude milk.',options))
    def test_standalone_controls_do_not_consume_compound_food_edits(self):
        value=ordinary_literal('Remove all numeric nutrient targets. Keep all stock and the menu length.',{})
        self.assertTrue(value['quantity']['clear_targets']);self.assertEqual(value['quantity']['items'],[])
        self.assertIsNone(ordinary_literal('Remove all targets and add 200g cod.',{}))
        value=ordinary_literal('Make this a dish-only plan, without automatic staple or vegetable additions.',{})
        self.assertFalse(value['quantity']['complete_lunch'])
        self.assertIsNone(ordinary_literal('Make this dish-only and avoid onions.',{}))

    def test_unit_correction_cannot_invent_or_replace_an_amount(self):
        state={'quantity_pending':{'target_units':{'protein_g':{'max':None}}}}
        parsed=ordinary_literal('Only update the protein maximum unit to grams; retain its value.',state)
        self.assertEqual(parsed['quantity']['target_updates'],[{'nutrient':'protein_g','bound':'max','value':None,'unit':'g'}])
        self.assertIsNone(ordinary_literal('Only update the protein maximum unit to grams and require cod.',state))

    def test_identity_link_requires_the_literal_pending_name_and_keeps_weight_missing(self):
        state={'quantity_pending':{'items':[{'ingredient':'cod','quantity':'200'}]}}
        value=ordinary_literal('The cod is raw Atlantic cod. Keep its existing weight.',state)
        item=value['quantity']['items'][0];self.assertEqual(item['replaces'],'cod');self.assertEqual(item['ingredient'],'raw Atlantic cod')
        self.assertIsNone(item['quantity']);self.assertFalse(item['basis_confirmed'])
        self.assertIsNone(ordinary_literal('The fish is raw salmon. Keep its existing weight.',state))

    def test_prep_dates_are_exact_literals_not_model_repairs_or_assumed_windows(self):
        parsed=prep_literals('First lunch is Monday 2026-12-07 at 12:30 in America/Los_Angeles. Prepare on 2026-12-06 from 14:00 to 16:00.')
        self.assertEqual(parsed['prep_end'],'2026-12-06T16:00');self.assertEqual(parsed['first_lunch_date'],'2026-12-07')
        self.assertEqual(prep_literals('Prepare sometime Sunday.'),{})
        with self.assertRaises(ValueError):prep_literals('Prepare on 2026-12-06 from 16:00 to 14:00.')

    def test_negative_or_conflicting_prep_preferences_are_not_silently_chosen(self):
        self.assertNotIn('strategy',prep_literals('I do not want weekend-only cooking.'))
        with self.assertRaises(ValueError):prep_literals('Use weekend-only and split-week.')
        self.assertEqual(prep_literals('Use a weekend-only session. I prefer moderate repetition.'),{'strategy':'weekend_only','repetition':'moderate'})


if __name__=='__main__':unittest.main()
