"""Validate cached model choices against source food attributes and quantities.

No model-provided grams/nutrients are consumed. Existing data are immutable.
This is automated reference coverage, not a claim of independent food accuracy.
"""
import re
from fractions import Fraction
from .count_standards import decimal_text,MASS
from .source_standardization import nutrient_profile
from .recipe_recovery import fraction
from .allrecipes_audit import NUMBER

VOLUME={'cup':Fraction(240),'tablespoon':Fraction(15),'teaspoon':Fraction(5),'fluid_ounce':Fraction(30),'milliliter':Fraction(1),'liter':Fraction(1000),'pint':Fraction(480),'quart':Fraction(960),'gallon':Fraction(3840)}
UNIT_ALIASES={'cups':'cup','cup':'cup','tablespoon':'tablespoon','tablespoons':'tablespoon','tbsp':'tablespoon','teaspoon':'teaspoon','teaspoons':'teaspoon','tsp':'teaspoon','fl oz':'fluid_ounce','fluid ounce':'fluid_ounce','fluid ounces':'fluid_ounce','ml':'milliliter','liter':'liter','litre':'liter','quart':'quart','pint':'pint','gallon':'gallon'}
UNIT_PATTERN=re.compile(r'(?:(?P<n>'+NUMBER+r')\s*)?(?P<u>fluid ounces?|fl oz|tablespoons?|teaspoons?|tbsp|tsp|cups?|ml|liters?|litres?|quarts?|pints?|gallons?)\b')
CRITICAL=['chicken','beef','pork','lamb','salmon','tuna','shrimp','cod','broccoli','carrot','onion','tomato','potato','spinach','mushroom','cheddar','mozzarella','parmesan','almond','walnut','pecan','cashew','peanut','coconut','olive','sesame','rice','oat','barley','rye','honey','sugar','butter','margarine','milk','cream','cheese','soup','broth','flour','yogurt','juice','extract','paste','powder','pepper']


def tokens(text):
 text=text.casefold().replace('soymilk','soy milk').replace('almondmilk','almond milk').replace('yoghurt','yogurt').replace('prawns','shrimp').replace('prawn','shrimp').replace('catsup','ketchup')
 irregular={'tomatoes':'tomato','potatoes':'potato','leaves':'leaf','halves':'half'}
 return {irregular.get(w,w[:-1] if len(w)>3 and w.endswith('s') and not w.endswith('ss') else w) for w in re.findall('[a-z]+',text)}


def incompatible(source,food):
 source=source.casefold();s=tokens(source);d=tokens(food['description']);desc=food['description'].casefold()
 for term in CRITICAL:
  if term in s and term not in d:return 'explicit_food_identity_not_supported:'+term
 if re.search(r'\b(cooked|boiled|baked|roasted|fried|steamed)\b',source) and not re.search(r'\b(cooked|boiled|baked|roasted|fried|steamed)\b',desc):return 'explicit_cooked_state_not_supported'
 if re.search(r'\b(raw|uncooked)\b',source) and not re.search(r'\b(raw|uncooked|unprepared)\b',desc):return 'explicit_raw_state_not_supported'
 if 'frozen' in s and 'frozen' not in d:return 'explicit_frozen_state_not_supported'
 if 'fresh' in s and ({'frozen','canned'}&d):return 'explicit_fresh_form_not_supported'
 for typ,source_terms in [('soup',{'soup','broth','stock','bouillon'}),('babyfood',{'babyfood'}),('salad dressing',{'salad','dressing'})]:
  if desc.startswith(typ) and not(s&source_terms):return 'prepared_food_category_not_requested'
 for attr in ['brown','white']:
  if attr in s and ({'rice','sugar'}&s) and attr not in d:return 'explicit_grain_or_sugar_type_not_supported'
 if 'dry' in s and ({'milk','rice','pasta','bean','lentil'}&s) and not({'dry','raw','uncooked','unprepared'}&d):return 'explicit_dry_input_form_not_supported'
 for attr in ['evaporated','unsweetened','sweetened','concentrated']:
  if attr in s and attr not in d:return 'explicit_food_attribute_not_supported:'+attr
 if 'dijon' in s and 'dijon' not in d:return 'explicit_dijon_type_not_supported'
 if 'skinless' in s and 'meat and skin' in desc:return 'explicit_skinless_form_not_supported'
 if 'boneless' in s and re.search(r'\bbone[ -]in\b',desc):return 'explicit_boneless_form_not_supported'
 if re.search(r'\bdrained\b',source) and 'drained' not in d:return 'explicit_drained_state_not_supported'
 if re.search(r'\b(bone[ -]in|skin[ -]on)\b',source):return 'explicit_bone_or_skin_yield_not_resolved'
 for number in re.findall(r'(\d+(?:\.\d+)?)\s*%',source):
  if not re.search(r'(?<!\d)'+re.escape(number)+r'\s*%',desc):return 'explicit_percentage_not_supported'
 if re.search(r'\b(fat[ -]?free|nonfat|skim)\b',source) and not re.search(r'\b(fat[ -]?free|nonfat|skim)\b',desc):return 'explicit_nonfat_attribute_not_supported'
 if re.search(r'\b(unsalted|no salt|without salt)\b',source) and not re.search(r'\b(unsalted|no salt|without salt)\b',desc):return 'explicit_salt_attribute_not_supported'
 if re.search(r'\b(substitute|imitation)\b',desc) and not re.search(r'\b(substitute|imitation)\b',source):return 'substitute_food_not_requested'
 if re.search(r'\b(condensed)\b',source) and 'condensed' not in d:return 'explicit_condensed_form_not_supported'
 return None


def convert(line,proposal,food):
 if not line['quantity_clue']:return {'status':'unresolved','reason':'source_quantity_not_definite'}
 if proposal.get('structural_validation')!='passed' or proposal.get('status') not in {'exact_reference','declared_default'}:return {'status':'unresolved','reason':'no_source_constrained_proposal'}
 reason=incompatible(line['food_text'],food)
 if reason:return {'status':'unresolved','reason':reason}
 profile=nutrient_profile(food)
 if profile['missing_macros']:return {'status':'unresolved','reason':'reference_macros_incomplete'}
 kind=line['kind'];quantity=Fraction(line['quantity_rational']);p=None;basis=None
 if kind in {'count','count_or_unit_unspecified','volume'} and MASS.search(line['raw_line']):return {'status':'unresolved','reason':'explicit_source_weight_needs_scope_resolution'}
 if kind=='mass':
  if line['source_input_mass_g_rational'] is None:return {'status':'unresolved','reason':'source_mass_missing'}
  grams=Fraction(line['source_input_mass_g_rational']);basis='source_input_mass_reference_estimate'
 elif kind=='package_mass':
  if re.search(r'\b(drained|rinsed|bone|bones|whole chicken)\b',line['food_text']):return {'status':'unresolved','reason':'package_gross_to_edible_yield_not_resolved'}
  grams=Fraction(line['package_gross_mass_g_rational']);basis='source_nominal_package_contents_as_sold_reference_estimate'
 else:
  matches=[p for p in food.get('foodPortions',[]) if p['id']==proposal.get('portion_id')]
  if len(matches)!=1:return {'status':'unresolved','reason':'source_food_portion_missing'}
  p=matches[0];modifier=p['modifier'].casefold();amount=Fraction(str(p['amount']));weight=Fraction(str(p['gramWeight']))
  if amount<=0 or weight<=0:return {'status':'unresolved','reason':'invalid_source_food_portion'}
  if re.search(r'\b(yields?|prepared|refuse)\b',modifier):return {'status':'unresolved','reason':'portion_yield_or_preparation_basis_needs_review'}
  if kind=='volume':
   m=UNIT_PATTERN.search(modifier)
   if not m:return {'status':'unresolved','reason':'volume_portion_dimension_mismatch'}
   unit=UNIT_ALIASES.get(m['u'].rstrip('s'),UNIT_ALIASES.get(m['u']))
   if unit not in VOLUME or line['unit'] not in VOLUME:return {'status':'unresolved','reason':'volume_unit_not_supported'}
   inline=fraction(m['n']) if m['n'] else Fraction(1)
   if amount!=1 and inline!=1:return {'status':'unresolved','reason':'ambiguous_double_portion_amount'}
   grams=quantity*VOLUME[line['unit']]/(amount*inline*VOLUME[unit])*weight;basis='source_food_specific_volume_reference_estimate'
  elif kind in {'count','count_or_unit_unspecified'}:
   lead_count=bool(re.match(r'^(?:small|medium|large|jumbo|piece|slice|head|bunch|leaf|clove|breast|thigh|drumstick|wing|chop|fillet|egg|potato|carrot|onion|tomato|can|package|packet|bag)\b',modifier))
   if not lead_count and (UNIT_PATTERN.search(modifier) or re.search(r'\b(oz|ounces?|grams?|g|lb|pounds?|serving|nlea)\b',modifier)):return {'status':'unresolved','reason':'count_portion_dimension_mismatch'}
   unit=line['unit'];equiv={'can':['can'],'package':['package','packet','bag'],'packet':['packet','package'],'bag':['bag','package'],'slice':['slice'],'piece':['piece','fillet','chop','wing','breast','thigh'],'clove':['clove'],'head':['head'],'bunch':['bunch'],'sprig':['sprig'],'stalk':['stalk']}
   if unit and (unit not in equiv or not any(re.search(r'\b'+re.escape(x)+r's?\b',modifier) for x in equiv[unit])):return {'status':'unresolved','reason':'count_package_type_mismatch'}
   if not unit and not any(re.search(r'\b'+x+r's?\b',modifier) for x in ['small','medium','large','piece','head','bunch','leaf','clove','breast','thigh','drumstick','wing','chop','fillet','egg','potato','carrot','onion','tomato','slice','stalk','sprig','stick','cube','patty','link','frankfurter','unit','fruit']):return {'status':'unresolved','reason':'unrecognized_food_specific_count'}
   for size in ['small','medium','large','jumbo']:
    if re.search(r'\b'+size+r'\b',line['food_text']) and not re.search(r'\b'+size+r'\b',modifier):return {'status':'unresolved','reason':'explicit_count_size_mismatch'}
   factor=Fraction(1)
   if re.search(r'\bdozen\b',line['food_text']):factor*=12
   if re.search(r'\bhalf|halves\b',line['food_text']):factor*=Fraction(1,2)
   grams=quantity*factor*weight/amount;basis='source_household_count_default_estimate'
  else:return {'status':'unresolved','reason':'unsupported_source_kind'}
 if grams<=0:return {'status':'unresolved','reason':'nonpositive_mass'}
 return {'status':'reference_nutrition_estimate_available','fdc_id':food['fdcId'],'reference_description':food['description'],'reference_url':f"https://fdc.nal.usda.gov/food-details/{food['fdcId']}/nutrients",'grams_rational':str(grams),'grams_estimate':decimal_text(grams),'nutrition_estimate':{k:decimal_text(grams*Fraction(v)/100) for k,v in profile['per_100g'].items()},'reference_nutrients':profile,'basis':basis,'source_portion':p,'model_case_id':proposal['case_id'],'model_status':proposal['status'],'assumptions':proposal.get('assumptions',[]),'weight_is_estimate':kind!='mass','food_profile_is_reference_estimate':True,'independently_reviewed':False,'source_author_facts_replaced':False}
