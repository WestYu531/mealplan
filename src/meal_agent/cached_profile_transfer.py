"""Reuse an unambiguous cached food identity across supported source units.

Weights/nutrients come from the pinned USDA archive, never generated numbers.
Preparation densities are labeled approximations. Explicit forms remain guarded.
"""
import copy,re
from collections import defaultdict
from .bulk_food_validation import convert,incompatible,tokens

class CachedProfileTransfer:
    def __init__(self,proposals,foods):
        self.foods=foods;self.groups=defaultdict(dict)
        for key,p in proposals.items():self.groups[key[0]].setdefault(p['fdc_id'],p)

    def convert(self,line,mapping_key):
        profiles={fid:p for fid,p in self.groups.get(mapping_key,{}).items() if incompatible(line['food_text'],self.foods[fid]) is None}
        if len(profiles)!=1:return None
        fid,p=next(iter(profiles.items()));food=self.foods[fid]
        choices=[None] if line['kind'] in {'mass','package_mass'} else sorted(food.get('foodPortions',[]),key=lambda x:(-len(tokens(x['modifier'])&tokens(line['food_text'])),x['id']))
        for portion in choices:
            proposal=copy.deepcopy(p);proposal.update(portion_id=portion['id'] if portion else None,status='declared_default',structural_validation='passed')
            result=convert(line,proposal,food)
            if result['status']!='reference_nutrition_estimate_available':continue
            result.update(basis='cached_same_food_profile_supported_unit_transfer',
                original_cached_case_id=p['case_id'],project_rule_version='cached-profile-transfer-1',
                assumptions=list(p.get('assumptions',[]))+['Reused the same cached food identity; household measure and preparation density are reference estimates, not author measurements.'],
                model_status='cached_identity_project_unit_transfer',independently_reviewed=False)
            q=line.get('source_quantity_choice',{})
            if q.get('quantity_is_project_estimate') or q.get('source_quantity_is_approximate'):
                result['weight_is_estimate']=True;result['quantity_choice_evidence']=copy.deepcopy(q)
            return result
        return None
