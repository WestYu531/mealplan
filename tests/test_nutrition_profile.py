"""Four-input arithmetic, goal switches, and ownership of automatic bounds."""
import copy
import sys
from pathlib import Path
import unittest
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/'src'),str(ROOT/'tests')]
from meal_agent.nutrition_profile import estimate,validate_profile,profile_edit,restored_targets
from meal_agent.health_guidance import mentioned_goal,standalone_goal,update_goal

PROFILE={'sex':'male','age':30,'height_cm':175,'weight_kg':70}


class NutritionProfileTests(unittest.TestCase):
    def test_published_resting_equation_is_computed_locally(self):
        male=estimate(PROFILE,'maintenance')
        female=estimate({**PROFILE,'sex':'female'},'maintenance')
        self.assertEqual(male['resting_energy_kcal'],'1648.75')
        self.assertEqual(female['resting_energy_kcal'],'1482.75')
        self.assertEqual(male['daily_energy_kcal'],'2308.250')
        self.assertEqual(male['lunch_targets'],{'energy_kcal':{'min':'654','max':'885'},'protein_g':{'min':'19'}})
        self.assertEqual(male['assumptions']['activity_factor'],'1.4')

    def test_four_modes_and_no_profile_needed_for_eat_well(self):
        estimates=[estimate(PROFILE,g) for g in ['fat_loss','maintenance','muscle_gain']]
        self.assertEqual([e['lunch_targets']['protein_g']['min'] for e in estimates],['28','19','38'])
        self.assertLess(float(estimates[0]['daily_energy_kcal']),float(estimates[1]['daily_energy_kcal']))
        self.assertGreater(float(estimates[2]['daily_energy_kcal']),float(estimates[1]['daily_energy_kcal']))
        self.assertIsNone(estimate(None,'eat_well'))
        state,intent=profile_edit({},None,'eat_well')
        self.assertNotIn('nutrition_profile',state)
        self.assertEqual(intent['quantity']['target_updates'],[])

    def test_missing_invalid_nonfinite_and_out_of_scope_inputs_are_not_guessed(self):
        for p in [None,{}, {**PROFILE,'sex':None},{**PROFILE,'age':None},
                  {**PROFILE,'age':True},{**PROFILE,'age':16},{**PROFILE,'age':90},
                  {**PROFILE,'height_cm':'NaN'},{**PROFILE,'weight_kg':'Infinity'},
                  {**PROFILE,'weight_kg':None},{**PROFILE,'height_cm':175,'activity':'invented'}]:
            with self.subTest(profile=p),self.assertRaises(ValueError):estimate(p,'fat_loss')

    def test_automatic_loss_is_blocked_for_low_weight_or_low_daily_estimate(self):
        for p in [{**PROFILE,'weight_kg':45},{'sex':'female','age':70,'height_cm':145,'weight_kg':45}]:
            with self.assertRaises(ValueError):estimate(p,'fat_loss')

    def test_stronger_manual_limits_and_other_nutrients_are_preserved(self):
        state={'quantity_plan':{'request':{'targets':{'protein_g':{'min':'40'},'fat_g':{'max':'25'},'energy_kcal':{'max':'750'}}}}}
        old=copy.deepcopy(state);new,intent=profile_edit(state,PROFILE,'fat_loss')
        self.assertEqual(new['health_goal']['proposed_targets'],{'protein_g':{'min':'40'},'fat_g':{'max':'25'},'energy_kcal':{'min':'588','max':'750'}})
        self.assertEqual(state,old)
        self.assertTrue(intent['quantity']['allow_portion_adjustment'])
        self.assertEqual(new['nutrition_profile']['weight_kg'],'70')

    def test_conflicting_manual_limits_are_reported_not_relaxed(self):
        state={'quantity_plan':{'request':{'targets':{'energy_kcal':{'max':'400'}}}}}
        with self.assertRaises(ValueError):profile_edit(state,PROFILE,'muscle_gain')

    def test_no_goal_withdraws_only_automatic_bounds(self):
        seed={'quantity_plan':{'request':{'targets':{'fat_g':{'max':'25'}}}}}
        state,_=profile_edit(seed,PROFILE,'fat_loss')
        targets=state['health_goal']['proposed_targets']
        outcome={'state':copy.deepcopy(state),'quantity_changed':True}
        outcome['state']['quantity_plan']={'request':{'targets':copy.deepcopy(targets)}}
        update_goal(state,outcome,'Use profile suggestions',{'quantity':{'target_updates':[]}})
        applied=outcome['state']
        self.assertEqual(applied['health_goal']['status'],'targets_applied')
        new,intent=profile_edit(applied,None,'eat_well')
        self.assertEqual(new['health_goal']['proposed_targets'],{'fat_g':{'max':'25'}})
        removed={(u['nutrient'],u['bound']) for u in intent['quantity']['target_updates'] if u['value'] is None}
        self.assertEqual(removed,{('energy_kcal','min'),('energy_kcal','max'),('protein_g','min')})

    def test_pending_initial_profile_can_be_withdrawn_before_a_menu_exists(self):
        state,_=profile_edit({},PROFILE,'fat_loss')
        state['quantity_pending']={'targets':copy.deepcopy(state['health_goal']['proposed_targets']),'target_scope':'per_meal',
            'target_units':{'energy_kcal':{'min':'kcal','max':'kcal'},'protein_g':{'min':'g'}}}
        state,intent=profile_edit(state,None,'eat_well')
        self.assertEqual(state['health_goal']['proposed_targets'],{})
        self.assertEqual(len(intent['quantity']['target_updates']),3)
        self.assertTrue(all(u['value'] is None for u in intent['quantity']['target_updates']))

    def test_explicit_manual_edit_is_not_later_removed_as_an_auto_target(self):
        state={'health_goal':{'purpose':'fat_loss','status':'targets_applied',
            'generated_bounds':[{'nutrient':'protein_g','bound':'min','value':'28','previous':None}]},
            'quantity_plan':{'request':{'targets':{'protein_g':{'min':'28'}}}}}
        outcome={'state':copy.deepcopy(state),'quantity_changed':True}
        update_goal(state,outcome,'Set my protein minimum to 28 g',{'quantity':{'target_updates':[{'nutrient':'protein_g','bound':'min','value':'28','unit':'g'}]}})
        self.assertEqual(outcome['state']['health_goal']['generated_bounds'],[])
        self.assertEqual(restored_targets(outcome['state']),{'protein_g':{'min':'28'}})

    def test_unresolved_existing_units_are_not_silently_changed(self):
        for units in [{},{'protein_g':{'min':'ml'}}]:
            state={'quantity_pending':{'targets':{'protein_g':{'min':'30'}},'target_scope':'per_meal','target_units':units}}
            with self.assertRaises(ValueError):profile_edit(state,PROFILE,'fat_loss')

    def test_malformed_pending_values_fail_safely(self):
        for value in ['NaN','thirty']:
            state={'quantity_pending':{'targets':{'protein_g':{'min':value}},'target_scope':'per_meal','target_units':{'protein_g':{'min':'g'}}}}
            with self.assertRaises(ValueError):profile_edit(state,PROFILE,'fat_loss')

    def test_other_purposes_are_recognized_but_food_edits_are_not_consumed(self):
        for text,goal in [('Maintain my weight','maintenance'),('Build muscle','muscle_gain'),('Just eat well','eat_well'),('好好吃饭','eat_well')]:
            self.assertEqual(mentioned_goal(text),goal);self.assertTrue(standalone_goal(text))
        self.assertFalse(standalone_goal('Build muscle and do not use beef'))


if __name__=='__main__':unittest.main()
