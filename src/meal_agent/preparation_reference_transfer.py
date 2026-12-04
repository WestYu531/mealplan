"""Reuse known food profiles across cuts/preparation descriptions.

Only removable culinary size/cut words vary. Physical state, species, product
identity and weighing form remain guarded. A different cut density is explicitly
an estimate; generic product/food variants are declared project defaults.
"""
import re
from collections import defaultdict,Counter
from .bulk_food_validation import tokens,convert
from .local_food_estimates import compatible,apply_estimate,reference_volume_density
from .volume_standards import identity

REMOVE={'finely','coarsely','freshly','divided','chopped','minced','diced','sliced','cubed','grated','shredded','crushed','cut','up','into','small','medium','large','extra','jumbo','thin','thick','roughly','thinly','softened','melted','beaten','lightly','firmly','packed','loosely','tightly','halved','quartered','wedges','pieces','piece','about','approximately','hot','warm','cold','fresh','leaf','peeled','trimmed','stemmed','seeded','deseeded','crumbled'}
def family(text):
 text=re.sub(r'\([^)]*\)',' ',text)
 text=re.sub(r'\band\s+(?=(?:finely|coarsely|chopped|diced|minced|sliced|shredded|grated|cubed|peeled|trimmed|seeded)\b)','',text,flags=re.I)
 return ' '.join(sorted(tokens(text)-REMOVE))

class PreparationTransfer:
 def __init__(self,cloud,converters,entries,foods,local=None,defaults=None):
  self.foods=foods;self.groups=defaultdict(Counter)
  for k,p in cloud.items():self.groups[family(k[0])][p['fdc_id']]+=1
  for converter in converters:
   for k,r in converter.aliases.items():self.groups[family(k)][r['fdc_id']]+=20
  for p in list((local or {}).values())+list((defaults or {}).values()):
   self.groups[family(p['source_compatible_variant'])][p['fdc_id']]+=10
  for e in entries:
   # Candidate lists are not an approved mapping. Include only if an exact
   # family already has that food from a frozen table/cached checked choice.
   pass
 def convert(self,line,parser):
  if line['quantity_rational'] is None:return None
  if line['kind'] in {'count','count_or_unit_unspecified'} and family(line['food_text']) in {'chicken','beef','pork','lamb','fish','sausage'}:return None
  options=self.groups.get(family(line['food_text']),{})
  for fid,_ in sorted(options.items(),key=lambda x:(-x[1],x[0])):
   food=self.foods[fid]
   if compatible(line['food_text'],'',food,line['kind'],1):continue
   p=dict(case_id=0,status='project_estimate',fdc_id=fid,unit='gram',grams_per_unit_estimate=1,edible_fraction_estimate=1,assumptions=['Project food-reference default reuses a cached/tabled same-food identity after removing size or cutting words. Household preparation density is an estimate, not an author measurement.'],project_rule_version='preparation-reference-transfer-1',source_compatible_variant=line['food_text'],project_query_hint='',source_case_kind=line['kind'],source_author_facts_replaced=False)
   if line['kind']=='volume':
    density=reference_volume_density(line,food)
    if density is None:continue
    p.update(unit='cup',grams_per_unit_estimate=str(density[0]))
   elif line['kind'] in {'count','count_or_unit_unspecified'}:p['unit']='__require_source_portion__'
   r=apply_estimate(line,p,food,parser)
   if r:return r
  return None
