"""Food-specific package sizes and ordinary food reference estimates.

Unspecified counts are explicitly estimated, never converted to measured facts.
"""
import copy,json,re
from fractions import Fraction
from pathlib import Path
from .nutrition_expansion import ExpandedNutrition
from .count_standards import MASS,MASS_G,catalog_digest
from .volume_standards import identity
from functools import lru_cache
from .calculability_audit import fraction_text

class PackageFoods(ExpandedNutrition):
 @staticmethod
 def key(text):
  # For crumbs, 'fresh' identifies soft bread; it is not a disposable adverb.
  words=re.findall(r'[a-z0-9]+',text.casefold())
  return ('fresh-crumb-form ' if 'fresh' in words and ('crumbs' in words or 'breadcrumbs' in words) else '')+identity(text)
 def __init__(self,table):
  if table.get('schema_version')!='volume-nutrition-standards-1' or table.get('catalog_sha256')!=catalog_digest(table):raise ValueError('Invalid package standard checksum/version')
  self.table=table;self.aliases={};self.units={u:Fraction(v) for u,v in table['volume_ml'].items()}
  for r in table['rules']:
   for a in r['aliases']:
    k=self.key(a)
    if k in self.aliases and self.aliases[k]['id']!=r['id']:raise ValueError('Ambiguous package alias: '+a)
    self.aliases[k]=r
 @lru_cache(maxsize=131072)
 def match(self,text):return self.aliases.get(self.key(text))
 @classmethod
 def load(cls,root):return cls(json.loads((Path(root)/'config/package_food_standard_table_v1.json').read_text()))
 def convert(self,line):
  if line['kind'] not in {'count','count_or_unit_unspecified'}:return super().convert(line)
  if not line['quantity_clue']:return {'status':'unresolved','reason':'not_a_definite_count'}
  text=fraction_text(line['food_text']);unit=line['unit']
  # Strip only explicit mass parentheses, preserving form/fat/state qualifiers.
  def hint(m):
   inner=re.sub(r'\s+(?:each|apiece|total|combined|per (?:can|stick|packet|cube))$','',m[1]).strip()
   return ' ' if MASS.fullmatch(inner) else m[0]
  text=re.sub(r'\(([^()]*)\)',hint,text)
  prefix=re.match(r'^(sticks?|envelopes?|packets?|cubes?)\b\s*(.*)$',text)
  if prefix:
   inferred={'stick':'stick','sticks':'stick','envelope':'packet','envelopes':'packet','packet':'packet','packets':'packet','cube':'cube','cubes':'cube'}[prefix[1]]
   if unit is not None and unit!=inferred:return {'status':'unresolved','reason':'conflicting_count_unit'}
   unit=inferred;text=prefix[2]
  if unit=='stick':
   text=re.sub(r',?\s*(?:melted|softened|cut up)$','',text).strip()
   text=re.sub(r'^(?:melted|softened)\s+','',text)
  rule=self.match(text)
  if not rule and unit=='cube':rule=self.match(text+' cube')
  if rule and unit is None and re.search(r'\bcubes?\b',text):unit='cube'
  if rule is None:return {'status':'unresolved','reason':'count_food_or_form_not_supported'}
  default=rule.get('resolved_count_default')
  if not default or unit!=default['unit']:return {'status':'unresolved','reason':'count_unit_has_no_food_specific_default'}
  count=Fraction(line['quantity_rational']);grams=count*Fraction(default['grams_per_unit_rational']);override=False
  hints=list(MASS.finditer(fraction_text(line['raw_line'])))
  if hints:
   if len(hints)!=1:return {'status':'unresolved','reason':'multiple_explicit_weight_hints'}
   h=hints[0];g=sum((Fraction(x) for x in h[1].split()),Fraction(0))*Fraction(MASS_G[h[2]])
   raw=line['raw_line'].casefold()
   if re.search(r'\b(?:each|apiece|per (?:can|stick|packet|cube))\b',raw):grams=count*g
   elif count==1 or re.search(r'\b(?:total|combined)\b',raw):grams=g
   else:return {'status':'unresolved','reason':'explicit_weight_scope_ambiguous'}
   override=True
  substitute=copy.copy(line);substitute.update(kind='mass',food_text=rule['aliases'][0],source_input_mass_g_rational=str(grams))
  result=super().convert(substitute)
  assert result['status']=='reference_nutrition_estimate_available'
  result.update(basis='source_stated_package_count_weight' if override else 'food_specific_standard_package_count_estimate',weight_is_estimate=not override,count_rational=str(count),count_unit=unit,count_default_evidence=copy.deepcopy(default),source_explicit_weight_override=override,inventory_basis='Original package/item count; standardized grams are estimates unless source weight is stated. Actual source package size is not measured.')
  return result
