"""Real selection and continued edits, not just recognition of preference words."""
import copy
import sys
from pathlib import Path
import unittest

ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/'src'),str(ROOT/'tests')]
from test_complete_lunch import m3_catalog
from test_western_chat import intent, item
from meal_agent.conversation import new_state
from meal_agent.intent import empty_quantity, validate_quantity
from meal_agent.meal_preferences import simple_utterance, menu_preference_score
from meal_agent.quantity_conversation import handle_quantity_intent
from meal_agent.quantified import plan_quantified, validate_plan, replace_quantified, validate_request
from meal_agent.complete_lunch import meal_options
from meal_agent.inventory_priority import inventory_priority
from meal_agent.quantified import number
from meal_agent.workspace_routing import route_request, local_answer


class MealPreferenceTests(unittest.TestCase):
    def setUp(self): self.catalog=m3_catalog()

    def seed(self):
        state=new_state()
        state.update(active_mode='quantified',conversation_family='western_en_v2',language='en')
        state['quantity_plan']=plan_quantified(self.catalog,{'days':3,'inventory':[],
            'complete_lunch':True,'required_ingredients':['zucchini'],
            'targets':{'protein_g':{'min':'15'}}})
        self.assertEqual(state['quantity_plan']['status'],'estimated')
        return state

    def turn(self,state,q=None,**kwargs):
        return handle_quantity_intent(state,intent(q,**kwargs),self.catalog)

    def test_plain_style_edit_but_not_mixed_or_negated_requests(self):
        for text in ['can you help choose some easy meal','Make it simpler','简单一点','I want easy meals']:
            self.assertIs(simple_utterance(text),True)
        for text in ['easy meals under 20 minutes','easy meals without chicken','not simple meals',
                     'Plan easy meals with chicken','make day 2 simpler','I have some simple syrup']:
            self.assertIsNone(simple_utterance(text))
        self.assertIs(simple_utterance('Clear simplicity preference'),False)

    def test_one_day_menu_actually_minimizes_proxy_among_feasible_options(self):
        request=validate_request({'days':1,'inventory':[],'complete_lunch':True,
                                 'prefer_simple':True},self.catalog)
        plan=plan_quantified(self.catalog,request)
        options=[m for r in self.catalog['recipes'] if r['role']=='protein_dish'
                 for m in meal_options(r,'1',self.catalog,request)]
        self.assertEqual(menu_preference_score(plan['meals'],request),
                         min(menu_preference_score([m],request) for m in options))
        validate_plan(plan,self.catalog)

    def test_old_blocked_label_recovers_without_losing_confirmed_conditions(self):
        state=self.seed();old=copy.deepcopy(state)
        # This is the old parser response shown in the user's screenshot.
        result=self.turn(state,unsupported_constraints=['easy meal preference'])
        self.assertEqual(result['status'],'planned')
        self.assertIsNone(result['state']['quantity_pending'])
        req=result['state']['quantity_plan']['request']
        self.assertTrue(req['prefer_simple'])
        for key in ['inventory','targets','required_ingredients','days']:
            self.assertEqual(req[key],old['quantity_plan']['request'][key])
        self.assertIn('cooking time is not verified',result['message'])
        self.assertEqual(state,old)

    def test_time_and_unknown_constraints_are_never_reinterpreted_as_simplicity(self):
        state=self.seed()
        blocked=self.turn(state,{'prefer_simple':True},max_minutes=20,
                          unsupported_constraints=['easy meal preference','oven only'])
        self.assertEqual(blocked['status'],'unsupported')
        self.assertEqual(blocked['state']['quantity_plan'],state['quantity_plan'])
        self.assertEqual(blocked['state']['quantity_pending']['unsupported_constraints'],['oven only'])
        self.assertEqual(blocked['state']['quantity_pending']['max_minutes'],20)

    def test_continued_inventory_targets_swaps_and_clear_keep_preference(self):
        out=self.turn(self.seed(),{'prefer_simple':True});state=out['state']
        out=self.turn(state,{'inventory_mode':'patch','items':[item('chicken breast','500','g','raw',True)]})
        self.assertEqual(out['status'],'planned')
        self.assertIsNone(out['state']['quantity_pending'])
        out=self.turn(out['state'],{'addition_use':True})
        self.assertEqual(out['status'],'planned');state=out['state']
        out=self.turn(state,{'target_updates':[{'nutrient':'protein_g','bound':'min','value':'20','unit':'g'}],
                             'target_scope':'per_meal'})
        self.assertEqual(out['status'],'planned');state=out['state']
        before=copy.deepcopy(state['quantity_plan']);out=self.turn(state,action='replace',replace_day=2)
        self.assertIn(out['status'],['replaced','no_alternative'])
        plan=out['state']['quantity_plan'];validate_plan(plan,self.catalog)
        self.assertTrue(plan['request']['prefer_simple'])
        self.assertEqual(plan['request']['inventory'],before['request']['inventory'])
        self.assertEqual(plan['request']['targets'],before['request']['targets'])
        for i in [0,2]:
            self.assertEqual({k:v for k,v in plan['meals'][i].items() if k!='allocation'},
                             {k:v for k,v in before['meals'][i].items() if k!='allocation'})
        out=self.turn(out['state'],{'prefer_simple':False})
        self.assertEqual(out['status'],'planned')
        self.assertFalse(out['state']['quantity_plan']['request']['prefer_simple'])

    def test_vague_health_and_budget_questions_do_not_mutate_saved_state(self):
        state=self.seed();before=copy.deepcopy(state)
        for text in ['make it healthier','cheap meals','健康一点','便宜一点']:
            self.assertEqual(route_request(text),'preference_help')
            self.assertIn('unchanged',local_answer('preference_help',state,text))
        self.assertEqual(state,before)
        self.assertEqual(route_request('Make it healthier with minimum 30 g protein per lunch'),'planner')

    def test_previous_cached_quantity_shapes_remain_loadable(self):
        old=empty_quantity();old.pop('prefer_simple');validate_quantity(old)
        for bad in ['yes',1]:
            with self.assertRaises(ValueError): validate_quantity({**old,'prefer_simple':bad})

    def test_existing_stock_has_priority_over_simplicity(self):
        request=validate_request({'days':1,'inventory':[{'ingredient':'beef_sirloin','quantity':'200','unit':'g'}],
                                 'complete_lunch':True,'prefer_simple':True},self.catalog)
        plan=plan_quantified(self.catalog,request)
        options=[m for r in self.catalog['recipes'] if r['role']=='protein_dish'
                 for m in meal_options(r,'1',self.catalog,request)]
        score=inventory_priority(self.catalog,request['inventory'])
        self.assertEqual(score({k:number(v) for k,v in plan['meals'][0]['ingredients_g'].items()}),
                         min(score({k:number(v) for k,v in m['ingredients_g'].items()}) for m in options))

    def test_show_does_not_migrate_pending_preference_into_a_menu_edit(self):
        from meal_agent.quantity_conversation import _slots
        state=self.seed();state['quantity_pending']=_slots(state,self.catalog)
        state['quantity_pending']['unsupported_constraints']=['easy meal preference']
        before=copy.deepcopy(state)
        result=self.turn(state,action='show')
        self.assertEqual(result['status'],'shown')
        self.assertEqual(result['state']['quantity_plan'],before['quantity_plan'])
        self.assertEqual(result['state']['quantity_pending'],before['quantity_pending'])


if __name__=='__main__': unittest.main()
