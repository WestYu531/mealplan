"""Labeled same-food preparation proxies, never author weight measurements."""
import copy,json,re
from collections import defaultdict
from .volume_standards import VolumeNutrition
from .nutrition_expansion import ExpandedNutrition
from .package_food_standards import PackageFoods
from .bulk_food_validation import incompatible

PREPARATION={'chopped','minced','diced','grated','shredded','sliced','torn','cubed','finely','coarsely','divided'}

def food_key(text):
    # Keep fresh/dried/cooked, species, fat percentages, packing and colors.
    words=re.findall(r'[a-z0-9]+',text.casefold())
    return ' '.join(sorted(w for w in words if w not in PREPARATION))

class PreparationProxy:
    def __init__(self,root):
        self.groups=defaultdict(list)
        for cls,name in [(VolumeNutrition,'volume_weight_standards.json'),(ExpandedNutrition,'nutrition_expansion_table_v1.json'),(PackageFoods,'package_food_standard_table_v1.json')]:
            table=json.loads((root/'config'/name).read_text())
            for r in table['rules']:
                for alias in r['aliases']:
                    self.groups[food_key(alias)].append((cls,table,r,alias))

    def convert(self,line):
        if line['kind'] not in {'mass','volume'} or not line['quantity_clue']:return None
        candidates=self.groups.get(food_key(line['food_text']),[])
        # Multiple nutrient profiles are ambiguous, even when words coincide.
        if len({r['fdc_id'] for _,_,r,_ in candidates})!=1:return None
        for cls,table,rule,alias in candidates:
            if incompatible(line['food_text'],{'description':rule['expected_description']}):continue
            changed=copy.copy(line);changed['food_text']=alias
            result=cls(table).convert(changed)
            if result['status']!='reference_nutrition_estimate_available':continue
            result.update(basis='project_same_food_preparation_reference_proxy',
                original_food_text=line['food_text'],reference_preparation_alias=alias,
                project_rule_version='same-food-preparation-proxy-1',
                assumptions=['Same food identity and source attributes; available preparation-specific reference used as an approximation.'],
                model_status='deterministic_project_proxy',source_author_facts_replaced=False,
                independently_reviewed=False,food_profile_is_reference_estimate=True)
            if line['kind']=='volume':result['weight_is_estimate']=True
            q=line.get('source_quantity_choice',{})
            if q.get('quantity_is_project_estimate') or q.get('source_quantity_is_approximate'):
                result['weight_is_estimate']=True;result['quantity_choice_evidence']=copy.deepcopy(q)
            return result
        return None
