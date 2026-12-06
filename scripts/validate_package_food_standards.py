"""Reconcile every record and independently check new input nutrient equations."""
import argparse,gzip,json,sys
from fractions import Fraction
from itertools import zip_longest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path[:0]=[str(ROOT/'src'),str(ROOT/'scripts')]
from meal_agent.package_food_standards import PackageFoods
from meal_agent.count_standards import decimal_text
from apply_package_food_standards import FIELD,SUMMARY,summarize,existing_nutrients
from audit_recipenlg import digest

def validate(folder):
 report=json.loads((folder/'report.json').read_text());source=ROOT/report['input_dataset'];assert digest(source)==report['input_sha256']
 for name,h in report['implementation_sha256'].items():assert digest(ROOT/name)==h,name
 for name,h in report['protected_active_hashes'].items():assert digest(ROOT/name)==h,name
 w=PackageFoods.load(ROOT);assert w.table['catalog_sha256']==report['catalog_sha256'];assert digest(ROOT/w.table['source_archive'])==w.table['source_sha256']
 n=mapped=equations=after=before=packages=0
 with gzip.open(source,'rt') as old,gzip.open(folder/'source-recipe-batches-package-standardized.jsonl.gz','rt') as new:
  for a,b in zip_longest(old,new):
   assert a is not None and b is not None;l=json.loads(a);r=json.loads(b);n+=1
   assert r[SUMMARY]==summarize(r);after+=r[SUMMARY]['all_core_and_high_impact_mapped'];before+=l['expanded_major_ingredient_nutrition_reference_estimate']['all_core_and_high_impact_mapped'];r.pop(SUMMARY);meta=r.pop('package_food_standardization');line_mapped=0
   for left,right in zip(l['normalized_ingredients'],r['normalized_ingredients'],strict=True):
    result=right.pop(FIELD,None)
    if existing_nutrients(left):assert result is None
    else:
     expected=w.convert(left)
     if expected['status']=='reference_nutrition_estimate_available':
      assert result==expected;mapped+=1;line_mapped+=1;rule=next(rule for rule in w.table['rules'] if rule['id']==result['standard_id'])
      if left['kind']=='mass':g=Fraction(left['source_input_mass_g_rational'])
      elif left['kind']=='package_mass':
       assert rule['package_as_sold'];g=Fraction(left['package_gross_mass_g_rational']);packages+=1;assert result['weight_is_estimate']
      elif left['kind'] in {'count','count_or_unit_unspecified'}:
       from meal_agent.count_standards import MASS,MASS_G
       from meal_agent.calculability_audit import fraction_text
       import re
       c=Fraction(left['quantity_rational']);assert c==Fraction(result['count_rational']);g=c*Fraction(rule['resolved_count_default']['grams_per_unit_rational'])
       if result['source_explicit_weight_override']:
        hs=list(MASS.finditer(fraction_text(left['raw_line'])));assert len(hs)==1;h=hs[0];stated=sum((Fraction(x) for x in h[1].split()),Fraction(0))*Fraction(MASS_G[h[2]])
        if re.search(r'\b(?:each|apiece|per (?:can|stick|packet|cube))\b',left['raw_line'].casefold()):g=c*stated
        else:g=stated
      else:
       e=result['portion_evidence'];p=rule['resolved_portions'][e['base_unit']];g=Fraction(left['quantity_rational'])*Fraction(p['reference_grams'])/Fraction(p['reference_amount'])*w.units[left['unit']]/w.units[e['base_unit']]
      assert Fraction(result['grams_estimate_rational'])==g
      for key,value in rule['reference_nutrients']['per_100g'].items():assert result['nutrition_estimate'][key]==decimal_text(g*Fraction(value)/100);equations+=1
     else:assert result is None
   assert line_mapped==meta['estimated_new_lines'];assert meta['table_sha256']==w.table['catalog_sha256'];assert l==r
 c=report['counts'];assert n==c['recipes_processed'] and mapped==c['new_nutrient_mapped_lines'] and before==3118 and after==c['all_major_reference_estimates_after'] and packages==c.get('new_package_mass_lines',0)
 result={'recipes_compared':n,'new_estimates_replayed':mapped,'independent_nutrient_equations_checked':equations,'all_old_source_fields_and_estimates_preserved':True,'all_major_coverage_summaries_replayed':True,'active_catalogs_unchanged':True,'old_complete_major_count':before,'new_complete_major_count':after,'qualified_new_recipes':0}
 (folder/'validation.json').write_text(json.dumps(result,indent=2)+'\n');m=json.loads((folder/'manifest.json').read_text());m['outputs_sha256']['validation.json']=digest(folder/'validation.json');(folder/'manifest.json').write_text(json.dumps(m,indent=2)+'\n');print(json.dumps(result));return result
if __name__=='__main__':
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('folder',type=Path);validate(p.parse_args().folder)
