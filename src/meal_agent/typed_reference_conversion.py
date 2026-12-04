"""Recalculate input mass from source quantities for a typed USDA food reference."""
import copy,re
from fractions import Fraction
from .typed_food_references import TypedFoods,strict_volume_density,typed_defect,plain,state,words
from .source_standardization import nutrient_profile
from .count_standards import CountWeights,decimal_text,MASS,MASS_G
from .bulk_food_validation import VOLUME
from .project_food_registry import ProjectFoodRegistry

class TypedConversion:
 def __init__(self,foods):
  self.foods=foods;self.types=TypedFoods(foods);self.registry=ProjectFoodRegistry(foods)
  self.count=None
 def bind_counts(self,count):self.count=count
 def whole_bird(self,l,f):
  w=words(l['food_text']);return f['fdcId']==self.types.resolved.get('chicken.raw.whole',{}).get('fdcId') and not w&{'boneless','skinless','meat','breast','thigh','fillet','cutlet','leg','wing'}
 def convert(self,l,food=None,previous=None):
  if not l['quantity_clue'] or l['quantity_rational'] is None:return None
  if food is None:food,notes=self.types.choose(l)
  else:notes=[]
  if food is None:return None
  if typed_defect(l,food):return None
  profile=nutrient_profile(food)
  if profile['missing_macros']:return None
  q=Fraction(l['quantity_rational']);kind=l['kind'];grams=None;portion=None;basis=None;estimated=True;yield_fraction=Fraction(1);source_mass=False
  # Parenthetical explicit weights outrank a generic count/volume default.
  hints=list(MASS.finditer(plain(l['raw_line']))) if kind in {'count','count_or_unit_unspecified','volume'} else []
  if hints:
   if len(hints)!=1:return None
   h=hints[0];mass=sum((Fraction(x) for x in h[1].split()),Fraction(0))*Fraction(MASS_G[h[2]]);raw=plain(l['raw_line'])
   if re.search(r'\b(each|apiece|per (?:can|package|piece|cup))\b',raw):grams=q*mass
   elif q==1 or kind=='volume' or re.search(r'\b(total|combined)\b',raw):grams=mass
   elif re.search(r'\b(cans?|packages?|pkgs?|boxes?|cartons?|containers?|bags?|jars?|packets?|tubs?|sticks?|bottles?)\b',raw[h.end():]):grams=q*mass
   else:return None
   basis='source_explicit_mass_hint_with_typed_food';source_mass=True
  elif kind=='mass':
   if l['source_input_mass_g_rational'] is None:return None
   grams=Fraction(l['source_input_mass_g_rational']);basis='source_input_mass_with_typed_food';estimated=False;source_mass=True
  elif kind=='package_mass':
   if l['package_gross_mass_g_rational'] is None:return None
   grams=Fraction(l['package_gross_mass_g_rational']);basis='source_nominal_package_mass_with_typed_food';source_mass=True
  elif kind=='volume':
   if l['unit'] not in VOLUME:return None
   density=strict_volume_density(l,food)
   if density is not None:
    gpc,portion=density;grams=q*VOLUME[l['unit']]/VOLUME['cup']*gpc;basis='USDA_typed_food_and_preparation_volume_portion'
   elif food['fdcId'] in {f['fdcId'] for k,f in self.types.resolved.items() if k.startswith('chicken.')}:
    # A frozen density prescription, not a USDA raw-cup measurement.
    grams=q*VOLUME[l['unit']]/VOLUME['cup']*140;basis='project_diced_chicken_140g_per_cup_density';notes+=['Project density prescription: one 240 ml cup diced chicken = 140 g edible input. Not an author or USDA raw-volume measurement.']
   else:return None
  elif kind in {'count','count_or_unit_unspecified'}:
   raw=plain(l['food_text']);container=l['unit'] in {'can','tin','package','packet','jar','box','bag','carton','container','tub','bottle'} or bool(re.search(r'\b(cans?|packages?|pkgs?|packets?|jars?|boxes?|bags?|cartons?|containers?|tubs?|bottles?)\b',raw))
   if container:
    if re.search(r'soup can.*milk',raw):
     d=strict_volume_density(dict(l,unit='cup'),food)
     if d:grams=q*Fraction(300,240)*d[0];basis='project_empty_soup_can_300ml_measure'
    if grams is None:
     unit=l['unit'];m=re.search(r'\b(can|package|packet|jar|box|bag|carton|container|tub|bottle)s?\b',raw)
     if unit not in {'can','package','packet','jar','box','bag','carton','container','tub','bottle'}:unit=m[1] if m else None
     choices=[]
     for p in food.get('foodPortions',[]):
      desc=plain(p['modifier'])
      if unit and re.search(r'\b'+unit+r's?\b',desc) and not re.search(r'\b(nlea|serving)\b',desc):choices.append(p)
     if choices:
      portion=min(choices,key=lambda p:p['id']);grams=q*Fraction(str(portion['gramWeight']))/Fraction(str(portion['amount']));basis='USDA_food_specific_container_portion'
    if grams is None:
     r=self.registry.container(l,food)
     if r is not None:return r
    if grams is None:
     w=words(raw);nominal=None
     if re.search(r'jell[ -]?o\b|\bjello\b|gelatin dessert',raw):
      small='large' not in w;sugarfree=bool(re.search(r'sugar[ -]?free|\bdiet\b',raw));nominal=Fraction('8.5048569375' if small else '17.009713875') if sugarfree else Fraction('85.048569375' if small else '170.09713875')
     elif unit in {'package','packet','bag','box'} and (w&{'tortilla','wrapper','meat','beef','pork','bacon','ham','chicken','butter','margarine','oleo'}):nominal=Fraction('453.59237')
     elif unit=='can' and w&{'milk'}:
      nominal=Fraction('396.89332375') if 'condensed' in food['description'].casefold() or 'eagle' in w else Fraction('147.8676478125' if 'small' in w else '354.88235475')
     if nominal is not None:grams=q*nominal;basis='explicit_project_food_specific_container_standard';notes+=['Project unspecified container nominal edible contents '+str(nominal)+' g per '+str(unit)+'. Not an author package measurement.']
    if grams is None:return None
   if grams is not None:pass
   elif self.whole_bird(l,food):grams=q*1500;basis='project_whole_broiler_1500g_gross_before_bone_yield';notes+=['Project unspecified whole broiler: 1,500 g gross per bird, before the separately recorded edible-yield estimate.']
   else:
    c=self.count.convert(l) if self.count else {}
    if c.get('status')=='count_weight_estimate_available':
     g=c.get('grams_rational',c.get('grams_estimate_rational'))
     if g is not None:grams=Fraction(g);basis='frozen_item_weight_standard_with_typed_food';notes+=c.get('assumptions',[])
    if grams is None:
     # Match individual-food measures, never a generic serving or an ounce.
     sw=words(l['food_text']);wanted=({'squash','zucchini','cucumber','cabbage','avocado','wrapper','tortilla','cracker','roll','bun','link','patty','strip','slice','ear','clove','head','stalk','bunch','breast','thigh','fillet','chop','egg','onion','tomato','carrot','potato','lemon','lime','orange','apple','banana','piece'}&sw)
     if l['unit'] in {'piece','slice','head','stalk','bunch','clove'}:wanted.add(l['unit'])
     options=[]
     for p in food.get('foodPortions',[]):
      desc=plain(p['modifier']);pw=words(desc)
      if re.search(r'\b(yields?|refuse|serving|nlea|cup|tablespoon|teaspoon|oz|ounce|gram|g|pound|lb)\b',desc):continue
      subpieces={'slice','piece','strip','cube','wedge','spear','half'}
      if not (words(l['food_text'])&subpieces) and pw&subpieces:continue
      if not wanted&pw and not (l['unit'] is None and wanted and pw&{'small','medium','large','fruit','whole'}):continue
      score=10*len(wanted&pw)+len(sw&pw)+(3 if 'medium' in pw else 0)
      for size in ['small','medium','large']:
       if size in sw and size not in pw:score-=30
      options.append((score,-p['id'],p))
     if options:
      portion=max(options,key=lambda x:(x[0],x[1]))[2];grams=q*Fraction(str(portion['gramWeight']))/Fraction(str(portion['amount']));basis='USDA_named_individual_food_portion_with_typed_food'
    if grams is None:
     r=self.registry.container(l,food)
     if r is not None:return r
    if grams is None and re.search(r'jell[ -]?o\b|\bjello\b|gelatin dessert',plain(l['food_text'])):
     small=not re.search(r'\blarge\b',l['food_text']);sugarfree=bool(re.search(r'sugar[ -]?free|\bdiet\b',l['food_text']));unitgrams=Fraction('8.5048569375' if small else '17.009713875') if sugarfree else Fraction('85.048569375' if small else '170.09713875');grams=q*unitgrams;basis='project_gelatin_dessert_packet_prescription';notes+=['Project US gelatin-dessert packet: regular 3 oz small / 6 oz large; sugar-free 0.3 oz small / 0.6 oz large. Unknown original package size is not asserted.']
    if grams is None and re.search(r'soup can.*milk',plain(l['food_text'])):
     d=strict_volume_density(dict(l,unit='cup'),food)
     if d:grams=q*Fraction(300,240)*d[0];basis='project_empty_soup_can_300ml_measure';notes+=['Project empty soup-can measure: 300 ml; not an author measured volume.']
  if grams is None and kind in {'count','count_or_unit_unspecified'} and words(l['food_text'])&{'squash','zucchini'}:
   unitgrams=118 if 'small' in words(l['food_text']) else 323 if 'large' in words(l['food_text']) else 196;grams=q*unitgrams;basis='project_whole_summer_squash_count_standard';notes+=['Project whole summer squash edible item: small 118 g, medium/default 196 g, large 323 g; related zucchini item standard, not a measured author squash weight.']
  if grams is None or not 0<grams<=100000:return None
  if self.whole_bird(l,food):
   yield_fraction=Fraction('0.65');grams*=yield_fraction;estimated=True;notes+=['Project whole-bird edible fraction 0.65 excludes bones; not a measured author yield.']
  elif source_mass and (l['kind']=='package_mass' or (kind in {'count','count_or_unit_unspecified'} and re.search(r'\b(can|package|pkg|jar|container)s?\b',plain(l['raw_line'])))) and (re.search(r'\b(drained|rinsed)\b',l['food_text']) or 'drained solids' in food['description'].casefold()):
   if 'undrained' in l['food_text']:return None
   yield_fraction=Fraction('0.6' if words(l['food_text'])&{'pineapple','mushroom','orange','tangerine'} else '0.65');grams*=yield_fraction;estimated=True;notes+=['Project nominal-package-to-edible drained fraction '+str(yield_fraction)+'. Not a measured author drained weight.']
  return dict(status='reference_nutrition_estimate_available',fdc_id=food['fdcId'],reference_description=food['description'],reference_nutrients=profile,grams_rational=str(grams),grams_estimate=decimal_text(grams),nutrition_estimate={k:decimal_text(grams*Fraction(v)/100) for k,v in profile['per_100g'].items()},basis=basis,weight_is_estimate=estimated,source_portion=portion,edible_yield_fraction=float(yield_fraction),assumptions=notes,project_rule_version='typed-food-conversion-1',typed_identity_validated=True,source_author_facts_replaced=False)
