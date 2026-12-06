"""Incremental, explicit input-food estimates; never replace previous evidence."""
import copy,json
from pathlib import Path
from .volume_standards import VolumeNutrition

class ExpandedNutrition(VolumeNutrition):
 @classmethod
 def load(cls,root):return cls(json.loads((Path(root)/'config/nutrition_expansion_table_v1.json').read_text()))
 def convert(self,line):
  rule=self.match(line['food_text'])
  if line['kind']=='volume' and rule and not rule['resolved_portions']:
   return {'status':'unresolved','reason':'food_profile_known_but_volume_density_missing','standard_id':rule['id']}
  if line['kind']=='package_mass':
   if not line['quantity_clue'] or not rule or not rule.get('package_as_sold'):
    return {'status':'unresolved','reason':'package_food_or_edible_basis_not_supported'}
   if line['package_gross_mass_g_rational'] is None:return {'status':'unresolved','reason':'package_mass_missing'}
   substitute=copy.copy(line);substitute['kind']='mass';substitute['source_input_mass_g_rational']=line['package_gross_mass_g_rational']
   result=super().convert(substitute)
   if result['status']=='reference_nutrition_estimate_available':
    result.update(basis='declared_package_food_weight_as_sold_estimate',weight_is_estimate=True,
      package_weight_policy='Project convention: parenthetical package ounces/grams represent nominal food contents as sold, excluding container; no draining, bone or cooked-yield conversion. Original source gross/label-weight field is retained.')
   return result
  return super().convert(line)
