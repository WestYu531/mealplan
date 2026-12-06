"""Repeated swaps retain soft stock diversity without turning stock into a quota."""
import copy,json,sys,unittest,zlib
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path[:0]=[str(ROOT/'src'),str(ROOT/'tests')]
from expansion_fixture import expanded_catalog
from meal_agent.quantified import (catalog_digest,validate_request,compose_meal,make_plan,
                                  validate_plan,replace_quantified)
from meal_agent.inventory_priority import stocked_main_coverage
import test_planning_repository as repository_fixture
from meal_agent.planning_repository import candidate_ids,pack


class RepeatedSwapTests(unittest.TestCase):
    def setUp(self):
        self.catalog=expanded_catalog();mains=[]
        for group,n in [('chicken',10),('beef',8)]:
            source=next(r for r in self.catalog['recipes'] if r.get('group')==group and r['role']=='protein_dish')
            for i in range(n):
                r=copy.deepcopy(source);r['id']=f'fixture-{group}-{i}';r['title']=f'Fixture {group} {i}';mains.append(r)
        self.catalog['recipes']=mains+[r for r in self.catalog['recipes'] if r['role']=='vegetable_side']
        self.catalog['catalog_sha256']=catalog_digest(self.catalog)
        self.request=validate_request(dict(days=3,complete_lunch=False,inventory=[
            dict(ingredient='chicken_breast',quantity='600',unit='g'),
            dict(ingredient='beef_sirloin',quantity='600',unit='g')],excluded=[],targets={}),self.catalog)

    def plan(self,ids=None,required=False):
        request=copy.deepcopy(self.request)
        if required:request['required_ingredients']=['beef_sirloin']
        by={r['id']:r for r in self.catalog['recipes']}
        meals=[{**compose_meal(by[k],'1',self.catalog,request),'day':day} for day,k in enumerate(ids or ['fixture-chicken-0','fixture-chicken-1','fixture-beef-0'],1)]
        plan=make_plan(meals,request,self.catalog);validate_plan(plan,self.catalog);return plan

    def test_repeated_generic_swaps_keep_both_stocked_main_proteins_when_feasible(self):
        plan=self.plan()
        for _ in range(6):
            before=copy.deepcopy(plan);result=replace_quantified(self.catalog,plan,3)
            self.assertEqual(result['status'],'replaced');plan=result['plan'];validate_plan(plan,self.catalog)
            self.assertIn('beef_sirloin',plan['meals'][2]['ingredients_g'])
            self.assertEqual(plan['meals'][:2],before['meals'][:2])
            self.assertEqual(plan['request']['inventory'],before['request']['inventory'])
            self.assertNotEqual(plan['meals'][2]['recipe_id'],before['meals'][2]['recipe_id'])

    def test_all_chicken_menu_can_recover_stocked_beef_on_an_ordinary_swap(self):
        plan=self.plan(['fixture-chicken-0','fixture-chicken-1','fixture-chicken-2'])
        result=replace_quantified(self.catalog,plan,2)
        self.assertEqual(result['status'],'replaced')
        self.assertIn('beef_sirloin',result['plan']['meals'][1]['ingredients_g'])

    def test_explicit_chicken_request_can_override_soft_beef_coverage(self):
        result=replace_quantified(self.catalog,self.plan(),3,protein_groups=['chicken'])
        self.assertEqual(result['status'],'replaced')
        self.assertIn('chicken_breast',result['plan']['meals'][2]['ingredients_g'])

    def exhaust_beef(self,plan):
        plan['history']=[dict(old_recipe_id='fixture-beef-0',new_recipe_id=f'fixture-beef-{i}') for i in range(1,8)]
        return plan

    def test_history_exhaustion_is_not_an_implicit_hard_beef_requirement(self):
        result=replace_quantified(self.catalog,self.exhaust_beef(self.plan()),3)
        self.assertEqual(result['status'],'replaced');validate_plan(result['plan'],self.catalog)
        self.assertIn('chicken_breast',result['plan']['meals'][2]['ingredients_g'])

    def test_explicit_required_beef_is_not_relaxed_when_alternatives_are_exhausted(self):
        plan=self.exhaust_beef(self.plan(required=True));before=copy.deepcopy(plan)
        result=replace_quantified(self.catalog,plan,3)
        self.assertEqual(result['status'],'no_alternative');self.assertEqual(result['plan'],before)

    def test_coverage_counts_actual_owned_profile_and_main_role(self):
        score=stocked_main_coverage(self.catalog,self.request['inventory'])
        plan=self.plan();self.assertEqual(score(plan['meals']),(-2,-2))
        altered=copy.deepcopy(plan['meals']);altered[2]['ingredients_g'].pop('beef_sirloin')
        self.assertEqual(score(altered),(-1,-2))


class RepositoryRefillTests(unittest.TestCase):
    setUp=repository_fixture.RepositoryTests.setUp

    def test_history_is_excluded_before_per_protein_retrieval_limits(self):
        source=next(r for r in self.rows if r.get('group')=='beef')
        beef=next(k for k in source['ingredients'] if self.catalog['foods'][k]['group']=='beef')
        exclude={r['id'] for r in self.rows if r.get('group')=='beef'}
        import sqlite3
        with sqlite3.connect(self.root/'indexes/planning-v1/recipes.sqlite') as c:
            for i in range(36):
                r=copy.deepcopy(source);r['id']=f'fixture-beef-{i:03}'
                c.execute('INSERT INTO recipes VALUES(?,?,?,?,?)',(r['id'],r['title'],r['role'],r['group'],zlib.compress(pack(r).encode())))
                c.executemany('INSERT INTO ingredients VALUES(?,?,?)',[(r['id'],k,float(g)) for k,g in r['ingredients'].items()])
                if i<35:exclude.add(r['id'])
        request=dict(days=3,inventory=[dict(ingredient=beef,quantity='1000')],required_ingredients=[],excluded=[])
        ids=candidate_ids(self.root,request,limit=2,exclude_ids=exclude)
        self.assertIn('fixture-beef-035',ids);self.assertFalse(set(ids)&exclude)

    def test_stocked_category_is_recalled_when_no_source_matches_the_exact_cut(self):
        import sqlite3
        request=dict(days=3,inventory=[dict(ingredient='fixture-beef-cut',quantity='500'),dict(ingredient='chicken_breast',quantity='600')],required_ingredients=[],excluded=[])
        source=next(r for r in self.rows if r.get('group')=='chicken' and 'chicken_breast' in r['ingredients'])
        with sqlite3.connect(self.root/'indexes/planning-v1/recipes.sqlite') as c:
            template=json.loads(c.execute("SELECT value FROM metadata WHERE key='catalog'").fetchone()[0])
            template['foods']['fixture-beef-cut']=copy.deepcopy(template['foods']['beef_sirloin'])
            c.execute("UPDATE metadata SET value=? WHERE key='catalog'",(pack(template),))
            for i in range(30):
                r=copy.deepcopy(source);r['id']=f'fixture-chicken-{i:03}'
                c.execute('INSERT INTO recipes VALUES(?,?,?,?,?)',(r['id'],r['title'],r['role'],r['group'],zlib.compress(pack(r).encode())))
                c.executemany('INSERT INTO ingredients VALUES(?,?,?)',[(r['id'],k,float(g)) for k,g in r['ingredients'].items()])
        ids=candidate_ids(self.root,request,limit=4)
        beef_ids={r['id'] for r in self.rows if r.get('group')=='beef'}
        self.assertTrue(set(ids)&beef_ids)

    def test_banned_current_main_does_not_suppress_fresh_reviewed_stock_candidates(self):
        from meal_agent.reviewed_support import supplement_mains
        old=next(r for r in self.rows if r['id']=='western:C02')
        request=dict(days=1,inventory=[dict(ingredient='chicken_thigh',quantity='500')],required_ingredients=[],excluded=[])
        rows=supplement_mains(self.root,[old],request,self.base,exclude_ids={old['id']})
        self.assertTrue(any('chicken_thigh' in r['ingredients'] for r in rows))
        self.assertNotIn(old['id'],{r['id'] for r in rows})


if __name__=='__main__':unittest.main()
