"""Explicit common-product reference variants and uniform container conventions.

Selections and unspecified package sizes are project prescriptions, not recovered
brand facts. Source-stated weights always take precedence. Macro values come
only from the pinned USDA reference.
"""
import copy,re
from fractions import Fraction
from .bulk_food_validation import VOLUME,tokens
from .local_food_estimates import reference_volume_density,compatible
from .source_standardization import nutrient_profile
from .count_standards import decimal_text
from .preparation_reference_transfer import family
from .reference_identity_audit import defect

REGISTRY=[
 (169709,['minute rice','uncooked minute rice']),
 (169736,['lasagna noodles','lasagne noodles']),
 (171430,['cooking spray','vegetable cooking spray','nonstick cooking spray']),
 (171403,['miracle whip']), (171254,['cheez whiz']), (173448,['velveeta']),
 (171247,['parmesan cheese','grated parmesan cheese','parmesan','grated fresh parmesan cheese']),
 (173414,['grated cheese','shredded cheese','cheese','cheddar cheese','shredded cheddar cheese']),
 (175036,['corn tortillas']), (167535,['flour tortillas']),
 (171541,['cheddar cheese soup','cheese soup']),
 (174524,['salsa','picante sauce','taco sauce']),
 (170067,['water chestnuts','sliced water chestnuts','water chestnuts, sliced']),
 (168184,['mandarin oranges, drained']), (169106,['mandarin oranges']),
 (173258,['ritz crackers']), (171723,['dried cranberries','craisins']),
 (169248,['lettuce','iceberg lettuce']), (168462,['baby spinach leaves','baby spinach','spinach leaves']),
 (168878,['hot cooked rice','cooked rice']),
 (172934,['bulk pork sausage','pork sausage','sausage']),
 (170868,['cool whip','whipped topping']),
]
CONTAINERS={'can','package','packet','jar','box','bag','carton','container','tub','bottle','tin'}
CLEAN_CONTAINERS=re.compile(r'\b(?:small|large|medium|can|cans|package|packages|pkg|pkgs|jar|jars|box|boxes|bag|bags|carton|cartons|container|containers|tub|tubs|bottle|bottles|tin|tins|stick|sticks)\b')
def food_key(t):return family(CLEAN_CONTAINERS.sub(' ',t))

class ProjectFoodRegistry:
 def __init__(self,foods):
  self.foods=foods;self.aliases={food_key(a):fid for fid,aliases in REGISTRY for a in aliases}
 def profile(self,line):
  fid=self.aliases.get(food_key(line['food_text']));return self.foods.get(fid)
 def convert(self,line,food=None):
  f=food or self.profile(line)
  if f is None or not line['quantity_clue']:return None
  source=line['food_text'];reason=compatible(source,'',f,line['kind'],1)
  if reason=='prepared_food_category_not_requested' and 'miracle whip' in source.casefold():reason=None
  if reason or defect(source,f['description']):return None
  profile=nutrient_profile(f)
  if profile['missing_macros']:return None
  kind=line['kind'];q=Fraction(line['quantity_rational']);g=None;notes=[];portion=None;basis='project_registered_reference_variant'
  if kind=='mass':g=Fraction(line['source_input_mass_g_rational'])
  elif kind=='package_mass':
   if re.search(r'\b(drained|rinsed|bone)\b',source):return None
   g=Fraction(line['package_gross_mass_g_rational'])
  elif kind=='volume':
   density=reference_volume_density(line,f)
   if density is None:return None
   grams_per_cup,portion=density;g=q*VOLUME[line['unit']]/VOLUME['cup']*grams_per_cup
  elif kind in {'count','count_or_unit_unspecified'}:
   # Common named individual foods that the older strict parser did not list.
   names={'tortilla','cracker','roll','bun','link','patty','strip','slice'}&tokens(source)
   choices=[]
   for p in f.get('foodPortions',[]):
    desc=p['modifier'].casefold()
    if not names&tokens(desc) or re.search(r'\b(yields?|refuse|prepared|cup|tablespoon|teaspoon|oz|ounce|g|gram|lb|serving|nlea)\b',desc):continue
    if Fraction(str(p['amount']))<=0:continue
    choices.append(p)
   if choices:
    portion=min(choices,key=lambda p:p['id']);g=q*Fraction(str(portion['gramWeight']))/Fraction(str(portion['amount']));notes.append('Pinned USDA portion for the named individual food.')
   else:return None
  if g is None or not 0<g<=100000:return None
  return dict(status='reference_nutrition_estimate_available',fdc_id=f['fdcId'],grams_rational=str(g),reference_description=f['description'],reference_nutrients=profile,nutrition_estimate={k:decimal_text(g*Fraction(v)/100) for k,v in profile['per_100g'].items()},basis=basis,weight_is_estimate=kind!='mass',assumptions=['Explicit project reference variant: '+f['description']+'. This is a reference proxy, not an author brand/variant fact.']+notes,source_portion=portion,project_rule_version='common-food-registry-1',source_author_facts_replaced=False)

 def container(self,line,food):
  if line['kind'] not in {'count','count_or_unit_unspecified'} or not line['quantity_clue']:return None
  text=line['food_text'].casefold();unit=line['unit'];match=re.search(r'\b(can|package|packet|jar|box|bag|carton|container|tub|bottle|tin|stick)s?\b',text)
  if unit not in CONTAINERS and not match:return None
  unit=unit if unit in CONTAINERS else match[1];s=tokens(text);d=tokens(food['description']);q=Fraction(line['quantity_rational']);small='small' in s;large='large' in s;grams=None;yield_fraction=Fraction(1)
  if unit=='stick' and s&{'butter','margarine','oleo'}:grams=Fraction('113.3980925')
  elif unit=='can':
   if 'soup' in d:grams=Fraction(305 if not large else 652)
   elif 'pineapple' in d:grams=Fraction(227 if small else 567)
   elif 'tomato' in d:grams=Fraction(170 if 'paste' in d else 227 if small else 794 if large else 411)
   elif 'tuna' in d:grams=Fraction(142 if not large else 340)
   elif 'waterchestnut' in d:grams=Fraction(227)
   elif 'mushroom' in d:grams=Fraction(113 if small else 227)
   elif 'orange' in d or 'tangerine' in d:grams=Fraction(312 if not large else 425)
   elif 'corn' in d or 'bean' in d or 'pea' in d:grams=Fraction(227 if small else 794 if large else 425)
  elif unit in {'package','box','bag'}:
   if s&{'pasta','noodle','noodles','macaroni','spaghetti','lasagna','rice'}:grams=Fraction('226.796185' if small else '453.59237')
   elif 'frozen' in s and (('vegetable' in d) or ('vegetable' in (food.get('foodCategory',{}).get('description','').casefold()))):grams=Fraction('283.49523125' if small or 'spinach' in s or unit=='box' else '907.18474' if large else '453.59237')
   elif 'cream' in s and 'cheese' in s:grams=Fraction('85.048569375' if small else '226.796185')
  elif unit in {'carton','container','tub'}:
   if s&{'cream','topping','whip','yogurt'}:grams=Fraction('453.59237' if large else '226.796185')
  elif unit=='jar' and s&{'cheez','whiz','cheese'}:grams=Fraction('453.59237' if large else '226.796185')
  if grams is None:return None
  if re.search(r'\b(drained|rinsed)\b',text):
   if 'drained' not in d and not ('cooked' in d and 'boiled' in d and not {'liquid','liquids'}&d):return None
   yield_fraction=Fraction('0.6' if s&{'pineapple','mushroom','orange','tangerine'} else '0.65')
  if defect(text,food['description']):return None
  g=q*grams*yield_fraction;profile=nutrient_profile(food)
  if profile['missing_macros']:return None
  return dict(status='reference_nutrition_estimate_available',fdc_id=food['fdcId'],grams_rational=str(g),reference_description=food['description'],reference_nutrients=profile,nutrition_estimate={k:decimal_text(g*Fraction(v)/100) for k,v in profile['per_100g'].items()},basis='explicit_uniform_project_container_prescription',weight_is_estimate=True,edible_yield_fraction=float(yield_fraction),assumptions=[f'Project version specifies ONE {unit} as {decimal_text(grams)} g nominal edible food contents before draining, with edible fraction {yield_fraction}. The original brand/package weight is unknown; this is an explicit project recipe adaptation, not an author measurement.'],project_rule_version='project-container-prescriptions-1',source_author_facts_replaced=False)
