import copy
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import Mock,patch

ROOT=Path(__file__).resolve().parents[1];sys.path[:0]=[str(ROOT/'src'),str(ROOT/'tests')]
from meal_agent.intent import empty_quantity,empty_intent,IntentResponseError,QUANTITY_PROPERTIES,FIELDS
from meal_agent.local_llm import LocalModelError
from meal_agent.local_parsers import (compile_intent,compile_prep,SPARSE_INTENT_SCHEMA,LocalIntentParser,
                                     LocalPrepParser,ordinary_context,compile_extended,EXTENDED_SCHEMA,CORE_QUANTITY)
from meal_agent.local_parsers import scoped_schema,scoped_prep_schema,legacy_compat
from meal_agent.model_provider import runtime_config,intent_parser,prep_parser
from meal_agent.meal_prep_conversation import empty_prep_intent,fresh_prep_state,UPDATE_PROPERTIES
from meal_agent.service import execute_turn,graph_available
from meal_agent.conversation import new_state


class LocalRuntimeCompilerTests(unittest.TestCase):
    def core(self,**edits):
        return dict(action='plan',days=None,replace_day=None,ownership=None,inventory_mode='keep',items=[],desired_foods=None,
                    replace_protein_group=None,targets=[],target_scope=None,prefer_simple=None,addition_use=None,
                    unsupported_constraints=[],question='')|edits

    def test_extended_wire_covers_controls_and_preserves_explicit_item_identity(self):
        self.assertEqual(set(EXTENDED_SCHEMA['properties']['extra']['properties']['quantity']['properties']),set(QUANTITY_PROPERTIES)-CORE_QUANTITY)
        raw=self.core(ownership='inventory',inventory_mode='patch',items=[{'food':'Atlantic cod','operation':'set','amount':None,
            'unit':None,'input_form':'raw','basis_confirmed':True,'replaces':'cod'}],extra={'quantity':{
                'require_meat':True,'required_add':['cod'],'excluded_add':['mushroom'],'allow_portion_adjustment':True}})
        value=compile_extended(raw,'The cod is raw Atlantic cod.')
        item=value['quantity']['items'][0];self.assertEqual(item['replaces'],'cod');self.assertTrue(item['basis_confirmed'])
        self.assertIsNone(item['quantity']);self.assertEqual(value['quantity']['excluded_add'],['mushroom'])

    def test_extended_wire_unknown_or_conflicting_controls_fail_closed(self):
        for raw in [self.core(extra={'quantity':{'inventory_mode':'clear'}}),self.core(extra={'arbitrary':True}),
                    self.core(action='replace',replace_protein_group='fish',extra={'quantity':{'replacement_groups':['beef']}})]:
            with self.subTest(raw=raw),self.assertRaises(ValueError):compile_extended(raw,'Test')

    def test_nonnumeric_model_amounts_are_not_published_as_user_values(self):
        raw=self.core(targets=[{'nutrient':'protein_g','bound':'max','value':'max','unit':'g'}])
        with self.assertRaises(ValueError):compile_extended(raw,'Correct the maximum unit to grams')

    def test_request_scoping_keeps_main_swaps_out_of_component_controls(self):
        schema=scoped_schema('Swap day 2 with fish',{'has_prior_inventory':True})
        keys=schema['properties']['extra']['properties'].get('quantity',{}).get('properties',{})
        self.assertNotIn('replacement_component',keys);self.assertNotIn('staple_action',keys)
        schema=scoped_schema('Swap day 2 staple to potato',{})
        self.assertIn('replacement_component',schema['properties']['extra']['properties']['quantity']['properties'])

    def test_prep_equipment_cannot_confirm_unmentioned_cold_chain(self):
        from prep_fixture import fixture
        catalog,_,_=fixture()
        schema,keys,updates=scoped_prep_schema('I have an oven and a freezer.',fresh_prep_state(),catalog)
        self.assertIn('equipment',updates);self.assertIn('freezer',updates)
        self.assertNotIn('cold_chain',updates);self.assertNotIn('microwave',updates);self.assertNotIn('quantity',schema['properties'])

    def test_legacy_unmeasured_stock_stays_in_legacy_workflow(self):
        state={'legacy_requested':True,'plan':{'inventory_ingredients':['rice']}}
        raw=self.core(ownership='inventory',inventory_mode='patch',items=[{'food':'chicken','operation':'add','amount':None,'unit':None,'input_form':None}])
        value=legacy_compat(compile_extended(raw,'I also have chicken'),state)
        self.assertEqual(value['planning_mode'],'types');self.assertEqual(value['ingredients'],['rice','chicken']);self.assertIsNone(value['quantity'])

    def test_sparse_defaults_are_neutral_and_every_contract_field_is_representable(self):
        self.assertEqual(set(SPARSE_INTENT_SCHEMA['properties']),set(FIELDS))
        self.assertEqual(set(SPARSE_INTENT_SCHEMA['properties']['quantity']['anyOf'][0]['properties']),set(QUANTITY_PROPERTIES))
        self.assertEqual(compile_intent({'intent':'show'},'Show my menu.'),empty_intent('show'))
        source={'intent':'plan','quantity':{}};before=copy.deepcopy(source)
        self.assertEqual(compile_intent(source,'Help')['quantity'],empty_quantity());self.assertEqual(source,before)

    def test_all_existing_quantity_controls_roundtrip_without_dropping_keys(self):
        # Compiler coverage of fields, not a claim of model NLP accuracy.
        q={**empty_quantity(),'prefer_simple':False,'complete_lunch':True,'staple_action':'set','staple_component_id':'ST01',
           'inventory_mode':'patch','items':[{'ingredient':'cod','operation':'add','quantity':'200','unit':'g','state':'raw','basis_confirmed':True,'replaces':'fish'}],
           'confirm_requested_basis':True,'require_meat':True,'excluded_add':['mushroom'],'excluded_remove':['onion'],
           'target_updates':[{'nutrient':'energy_kcal','bound':'max','value':'700','unit':'kcal'}],
           'target_scope':'per_meal','clear_targets':True,'cancel_pending':True,'allow_portion_adjustment':True,
           'protein_groups':['fish'],'side_action':'set','side_recipe_id':'V01','required_add':['cod'],
           'required_remove':['chicken'],'addition_use':False,'replacement_groups':['fish'],'replacement_ingredients':['cod']}
        value=compile_intent({'intent':'plan','quantity':q},'700 kcal and 200 g cod')
        self.assertEqual(value['quantity'],q)
        q={'replacement_component':{'role':'staple'}}
        self.assertEqual(compile_intent({'intent':'replace','replace_day':2,'quantity':q},'Swap day 2 staple')['quantity']['replacement_component'],{'role':'staple','id':None})

    def test_stock_rows_keep_missing_units_and_forms_unconfirmed(self):
        q=compile_intent({'intent':'plan','quantity':{'items':[{'ingredient':'chicken','operation':'set','quantity':'500'}]}},'I have 500 chicken')['quantity']
        row=q['items'][0];self.assertIsNone(row['unit']);self.assertIsNone(row['state']);self.assertFalse(row['basis_confirmed'])

    def test_unknown_or_conflicting_fields_are_rejected_not_silently_dropped(self):
        for raw in [{'intent':'plan','mystery':True},{'intent':'plan','quantity':{'mystery':True}},
                    {'intent':'plan','quantity':{'items':[{'ingredient':'chicken'}]}},
                    {'intent':'plan','quantity':{'items':[{'ingredient':'chicken','operation':'set','sql':'x'}]}},
                    {'intent':'plan','quantity':{'replacement_component':{'role':'staple'},'replacement_groups':['fish']}}]:
            with self.subTest(raw=raw),self.assertRaises(ValueError):compile_intent(raw,'Test')

    def test_target_unit_only_edit_and_removal_are_not_coerced(self):
        for update in [{'nutrient':'protein_g','bound':'min','unit':'g'}, {'nutrient':'protein_g','bound':'min','value':None,'unit':None}]:
            q=compile_intent({'intent':'plan','quantity':{'target_updates':[update]}},'Use grams')['quantity']
            self.assertIsNone(q['target_updates'][0]['value'])
        value=compile_intent({'intent':'plan','quantity':{'target_updates':[{'nutrient':'protein_g','bound':'min','value':'40','unit':'g'}],'target_scope':'per_day'}},'My whole-day protein target is 40')
        self.assertIsNone(value['quantity']['target_updates'][0]['unit']);self.assertEqual(value['quantity']['target_scope'],'per_day')

    def test_prep_sparse_dates_flags_and_updates_cover_full_contract(self):
        self.assertEqual(compile_prep({'action':'show'},'Show prep'),empty_prep_intent('show'))
        updates={k:None for k in UPDATE_PROPERTIES};updates.update(first_lunch_date='2026-12-07',prep_start='2026-12-06T14:00',
            prep_end='2026-12-06T16:00',strategy='weekend_only',equipment=['oven'],freezer=True,thermometer=False)
        parsed=compile_prep({'action':'plan','updates':updates},'Test')
        self.assertEqual(parsed['updates'],updates);self.assertIsNone(parsed['updates']['cold_chain'])
        with self.assertRaises(ValueError):compile_prep({'action':'plan','updates':{'unknown':'x'}},'Test')


class LocalRuntimeProviderTests(unittest.TestCase):
    def test_default_is_local_and_unknown_or_cloud_provider_never_falls_back(self):
        with tempfile.TemporaryDirectory() as folder,patch.dict(os.environ,{},clear=True):
            self.assertEqual(runtime_config(folder)['served_model'],'mealplan-qwen3-8b-m1')
            for provider in ['vertexai','gemini','auto','typo']:
                with patch.dict(os.environ,{'LLM_PROVIDER':provider}),self.assertRaises(ValueError):intent_parser(folder)

    def test_both_factories_select_local_parsers(self):
        with tempfile.TemporaryDirectory() as folder,patch.dict(os.environ,{'LLM_PROVIDER':'ollama'}):
            self.assertIsInstance(intent_parser(folder),LocalIntentParser)
            self.assertIsInstance(prep_parser(folder),LocalPrepParser)
            self.assertTrue(runtime_config(folder)['production_app_migrated'])

    def test_google_is_not_selected_by_any_application_entry(self):
        for path in ['app.py','src/meal_agent/western_chat_ui.py','src/meal_agent/meal_prep_ui.py','src/meal_agent/model_provider.py']:
            source=(ROOT/path).read_text()
            for forbidden in ['GeminiIntentParser(', 'PrepIntentParser(', 'google.genai','from google import genai']:
                self.assertNotIn(forbidden,source,path)

    def test_model_failure_is_one_call_and_preserves_the_state(self):
        with tempfile.TemporaryDirectory() as folder,patch.dict(os.environ,{'LLM_PROVIDER':'ollama'}):
            parser=intent_parser(folder);parser.client=Mock();parser.client.chat.side_effect=LocalModelError('private-secret-not-for-ui')
            state=new_state();before=copy.deepcopy(state)
            with self.assertRaises(IntentResponseError) as caught:parser.parse('Please plan two lunches.',state)
            self.assertEqual(state,before);parser.client.chat.assert_called_once()
            self.assertNotIn('private-secret',str(caught.exception))

    def test_real_adapter_receives_no_old_numeric_stock_or_personal_profile(self):
        with tempfile.TemporaryDirectory() as folder:
            state=new_state();state.update(nutrition_profile={'weight_kg':99},quantity_pending={'items':[{'ingredient':'chicken','quantity':'987.654','unit':'g'}], 'targets':{'energy_kcal':{'max':'1234'}}})
            context=ordinary_context(Path(folder),state);text=json.dumps(context)
            self.assertNotIn('987.654',text);self.assertNotIn('1234',text);self.assertNotIn('weight_kg',text)
            self.assertIn('chicken',text)

    def test_invalid_model_edit_does_not_commit_a_graph_session(self):
        if not graph_available():self.skipTest('Install LangGraph')
        with tempfile.TemporaryDirectory() as folder,patch.dict(os.environ,{'LLM_PROVIDER':'ollama'}):
            root=Path(folder);parser=intent_parser(root);parser.client=Mock();parser.client.chat.return_value=({'intent':'plan','quantity':{'invented':True}}, {})
            state=new_state();before=copy.deepcopy(state);path=root/'data/processed/sessions/unit.json'
            with self.assertRaises(IntentResponseError):execute_turn('Plan two lunches please',state,parser,None,{},root,path,workflow='langgraph')
            self.assertFalse(path.exists());self.assertEqual(state,before)


if __name__=='__main__':unittest.main()
