import copy
import json
from pathlib import Path
import sys
import tempfile
import unittest

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"src"))
from meal_agent.conversation import new_state
from meal_agent.intent import empty_intent,empty_quantity
from meal_agent.quantity_conversation import handle_quantity_intent
from meal_agent.service import execute_turn
from meal_agent.storage import load_session
from quantified_fixture import catalog_fixture


def item(name,quantity=None,unit=None,state=None,basis=False,operation="set",replaces=None):
    return {"ingredient":name,"operation":operation,"quantity":quantity,"unit":unit,"state":state,
            "basis_confirmed":basis,"replaces":replaces}


def intent(action="plan",q=None,**fields):
    return {**empty_intent(action),"planning_mode":"quantified","quantity":q,**fields}


class QuantityConversationTests(unittest.TestCase):
    def setUp(self):
        self.catalog=catalog_fixture()

    def turn(self,state,parsed):
        return handle_quantity_intent(state,parsed,self.catalog)

    def initial(self,confirmed=False):
        q=empty_quantity()
        q.update(inventory_mode="set",items=[item("chicken_breast_raw","500","g","raw" if confirmed else None,confirmed),
            item("brown_rice_dry","300","g","dry" if confirmed else None,confirmed),
            item("broccoli_raw","500","g","raw" if confirmed else None,confirmed)],require_meat=True,
            target_updates=[{"nutrient":"energy_kcal","bound":"min","value":"400","unit":"kcal"},
                            {"nutrient":"energy_kcal","bound":"max","value":"800","unit":"kcal"},
                            {"nutrient":"protein_g","bound":"min","value":"30","unit":"g"}],target_scope="per_meal")
        return intent(q=q,days=3,ingredient_context="inventory")

    def ready(self):
        outcome=self.turn(new_state(),self.initial(True))
        self.assertEqual(outcome["status"],"planned")
        return outcome["state"]

    def test_first_turn_asks_basis_and_confirmation_retains_all_conditions(self):
        first=self.turn(new_state(),self.initial())
        self.assertEqual(first["status"],"clarification")
        self.assertEqual(len(first["state"]["quantity_pending"]["awaiting_basis"]),3)
        self.assertIsNone(first["state"]["quantity_plan"])
        second=self.turn(first["state"],intent(q={**empty_quantity(),"confirm_requested_basis":True}))
        self.assertEqual(second["status"],"planned")
        request=second["state"]["quantity_plan"]["request"]
        self.assertTrue(request["require_meat"])
        self.assertEqual(request["targets"]["energy_kcal"],{"min":"400","max":"800"})
        self.assertEqual(len(request["inventory"]),3)

    def test_quantity_correction_and_day_change_are_partial_updates(self):
        state=self.ready();original=copy.deepcopy(state)
        updated=self.turn(state,intent(q={**empty_quantity(),"inventory_mode":"patch","items":[item("chicken_breast_raw","300","g")]}))
        self.assertEqual(updated["status"],"planned")
        stock={entry["ingredient"]:entry["quantity"] for entry in updated["state"]["quantity_plan"]["request"]["inventory"]}
        self.assertEqual(stock,{"chicken_breast_raw":"300","brown_rice_dry":"300","broccoli_raw":"500"})
        changed=self.turn(updated["state"],intent(days=2))
        self.assertEqual(changed["status"],"planned")
        request=changed["state"]["quantity_plan"]["request"]
        self.assertEqual(request["days"],2)
        self.assertEqual(request["targets"],state["quantity_plan"]["request"]["targets"])
        self.assertTrue(request["require_meat"])
        self.assertEqual(state,original)

    def test_missing_unit_never_reuses_old_grams_for_a_new_number(self):
        state=self.ready()
        first=self.turn(state,intent(q={**empty_quantity(),"inventory_mode":"patch","items":[item("chicken_breast_raw","300")]}))
        self.assertEqual(first["status"],"clarification")
        self.assertIn("数量和单位",first["message"])
        self.assertEqual(first["state"]["quantity_plan"],state["quantity_plan"])
        second=self.turn(first["state"],intent(q={**empty_quantity(),"inventory_mode":"patch","items":[item("chicken_breast_raw",unit="g")]}))
        self.assertEqual(second["status"],"planned")

    def test_cooked_weight_is_not_fixed_by_a_generic_yes(self):
        q={**empty_quantity(),"inventory_mode":"set","items":[item("brown_rice_dry","300","g","cooked",True)]}
        first=self.turn(new_state(),intent(q=q,days=1,ingredient_context="inventory"))
        self.assertEqual(first["status"],"clarification")
        self.assertIn("熟重",first["message"])
        second=self.turn(first["state"],intent(q={**empty_quantity(),"confirm_requested_basis":True}))
        self.assertEqual(second["status"],"clarification")
        fixed=self.turn(second["state"],intent(q={**empty_quantity(),"inventory_mode":"patch","items":[item("brown_rice_dry",state="dry",basis=True)]}))
        self.assertEqual(fixed["status"],"planned")

    def test_daily_goal_is_not_used_as_a_lunch_goal(self):
        parsed=self.initial(True)
        parsed["quantity"]["target_scope"]="per_day"
        first=self.turn(new_state(),parsed)
        self.assertEqual(first["status"],"clarification")
        self.assertIn("全天",first["message"])
        second=self.turn(first["state"],intent(q={**empty_quantity(),"target_scope":"per_meal"}))
        self.assertEqual(second["status"],"planned")

    def test_goal_units_must_be_explicit_and_unit_only_reply_keeps_value(self):
        state=self.ready()
        first=self.turn(state,intent(q={**empty_quantity(),"target_updates":[
            {"nutrient":"protein_g","bound":"min","value":"35","unit":None}]}))
        self.assertEqual(first["status"],"clarification")
        self.assertIn("目标请明确用g",first["message"])
        self.assertEqual(first["state"]["quantity_plan"],state["quantity_plan"])
        second=self.turn(first["state"],intent(q={**empty_quantity(),"target_updates":[
            {"nutrient":"protein_g","bound":"min","value":None,"unit":"克"}]}))
        self.assertEqual(second["status"],"planned")
        self.assertEqual(second["state"]["quantity_plan"]["request"]["targets"]["protein_g"]["min"],"35")

    def test_identity_clarification_keeps_original_number_and_unit(self):
        q={**empty_quantity(),"inventory_mode":"set","items":[item("chicken","500","g")]}
        first=self.turn(new_state(),intent(q=q,days=1,ingredient_context="inventory"))
        self.assertEqual(first["status"],"clarification")
        q={**empty_quantity(),"inventory_mode":"patch","items":[item("chicken_breast_raw",state="raw",basis=True,replaces="chicken")]}
        result=self.turn(first["state"],intent(q=q))
        self.assertEqual(result["status"],"planned")
        self.assertEqual(result["state"]["quantity_plan"]["request"]["inventory"],
                         [{"ingredient":"chicken_breast_raw","quantity":"500","unit":"g"}])

    def test_target_and_exclusion_edits_keep_other_bounds_and_stock(self):
        state=self.ready()
        q={**empty_quantity(),"target_updates":[{"nutrient":"protein_g","bound":"min","value":"35","unit":"g"}],"excluded_add":["胡萝卜"]}
        result=self.turn(state,intent(q=q))
        self.assertEqual(result["status"],"planned")
        request=result["state"]["quantity_plan"]["request"]
        self.assertEqual(request["targets"]["energy_kcal"],{"min":"400","max":"800"})
        self.assertEqual(request["targets"]["protein_g"]["min"],"35")
        self.assertIn("carrot_raw",request["excluded"])
        self.assertEqual(request["inventory"],state["quantity_plan"]["request"]["inventory"])

    def test_stock_addition_and_removal_do_not_change_diet_exclusions(self):
        state=self.ready()
        result=self.turn(state,intent(q={**empty_quantity(),"inventory_mode":"patch","items":[item("chicken_breast_raw","200","g",operation="add")]}))
        stock={x["ingredient"]:x["quantity"] for x in result["state"]["quantity_plan"]["request"]["inventory"]}
        self.assertEqual(stock["chicken_breast_raw"],"700")
        removed=self.turn(result["state"],intent(q={**empty_quantity(),"inventory_mode":"patch","items":[item("chicken_breast_raw",operation="remove")]}))
        self.assertEqual(removed["status"],"planned")
        request=removed["state"]["quantity_plan"]["request"]
        self.assertEqual(request["excluded"],[])
        self.assertTrue(request["require_meat"])

    def test_desired_food_amount_does_not_become_inventory_or_disappear_on_clear(self):
        parsed=self.initial(True)
        parsed["ingredient_context"]="preference"
        first=self.turn(new_state(),parsed)
        self.assertEqual(first["status"],"unsupported")
        self.assertIsNone(first["state"]["quantity_plan"])
        clear=self.turn(first["state"],intent(q={**empty_quantity(),"inventory_mode":"clear"}))
        self.assertEqual(clear["status"],"unsupported")
        self.assertIsNone(clear["state"]["quantity_plan"])

    def test_replace_recomputes_and_keeps_other_recipe_and_request(self):
        state=self.ready()
        first=self.turn(state,intent("replace"))
        self.assertEqual(first["status"],"clarification")
        second=self.turn(first["state"],intent("replace",replace_day=2))
        self.assertEqual(second["status"],"replaced")
        plan=second["state"]["quantity_plan"]
        self.assertEqual(plan["request"],state["quantity_plan"]["request"])
        for index in [0,2]:
            for field in ["recipe_id","ingredients_g","nutrition","portion_factor"]:
                self.assertEqual(plan["meals"][index][field],state["quantity_plan"]["meals"][index][field])

    def test_infeasible_changes_keep_old_plan_and_cannot_be_ignored_by_swap(self):
        state=self.ready()
        bad=self.turn(state,intent(q={**empty_quantity(),"target_updates":[{"nutrient":"protein_g","bound":"min","value":"1000","unit":"g"}]}))
        self.assertEqual(bad["status"],"infeasible")
        self.assertEqual(bad["state"]["quantity_plan"],state["quantity_plan"])
        swap=self.turn(bad["state"],intent("replace",replace_day=2))
        self.assertEqual(swap["status"],"clarification")
        self.assertEqual(swap["state"]["quantity_plan"],state["quantity_plan"])
        correction=self.turn(bad["state"],intent(q={**empty_quantity(),"target_updates":[{"nutrient":"protein_g","bound":"min","value":"30","unit":"g"}]}))
        self.assertEqual(correction["status"],"planned")

    def test_time_or_unsupported_condition_is_not_silently_dropped(self):
        state=self.ready()
        changed=self.turn(state,intent(max_minutes=30))
        self.assertEqual(changed["status"],"unsupported")
        self.assertEqual(changed["state"]["quantity_plan"],state["quantity_plan"])
        fixed=self.turn(changed["state"],intent(clear_time_limit=True))
        self.assertEqual(fixed["status"],"planned")

    def test_service_saves_and_recovers_quantity_state_and_can_switch_to_types(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory)
            (root/"data/verified").mkdir(parents=True)
            (root/"data/verified/quantified_catalog.json").write_text(json.dumps(self.catalog))
            session=root/"data/processed/sessions/test.json"
            first=execute_turn("完整数量库存",new_state(),None,None,{},root,session,direct_intent=self.initial(True))
            self.assertTrue(first["quantity_changed"])
            self.assertTrue(Path(first["state"]["quantity_plan_path"]).is_file())
            self.assertEqual(load_session(session,{}),first["state"])
            shown=execute_turn("/show",first["state"],None,None,{},root,session)
            self.assertEqual(shown["status"],"shown")
            switched=execute_turn("只查看种类版",shown["state"],None,None,{},root,session,
                                  direct_intent={**empty_intent("show"),"planning_mode":"types"})
            self.assertEqual(switched["state"]["active_mode"],"types")
            again=execute_turn("/show",switched["state"],None,None,{},root,session)
            self.assertEqual(again["state"]["active_mode"],"types")


if __name__=="__main__":
    unittest.main()
