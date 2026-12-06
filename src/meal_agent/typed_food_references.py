"""Typed USDA references: food identity, product form and processing state.

Shared food policies, not hand-selected recipes. Defaults are disclosed project
variants; USDA nutrient values are never generated. Unknown types stay unresolved.
"""
import re,unicodedata
from functools import lru_cache
from fractions import Fraction
from .bulk_food_validation import tokens,VOLUME,UNIT_PATTERN,UNIT_ALIASES
from .recipe_recovery import fraction
from .source_standardization import nutrient_profile

ORGAN={'heart','liver','giblet','gizzard','neck','feet','blood','brain','kidney'}
COOKED=re.compile(r'\b(cooked|boiled|steamed|baked|roasted|grilled|broiled|poached|fried|rotisserie|barbecued)\b')
CANNED=re.compile(r'\b(?:\d+(?:[ /.-]\d+)*\s+(?:\([^)]*\)\s*)?(?:(?:small|medium|large)\s+)?cans?|canned)\b')
PREP_SYNONYMS={'chilie':'chili','grated':'shredded','diced':'chopped','cubes':'chopped','cubed':'chopped','strips':'sliced','slivers':'sliced'}

@lru_cache(maxsize=200000)
def plain(t):return ''.join(c for c in unicodedata.normalize('NFKD',t.casefold()) if not unicodedata.combining(c))
@lru_cache(maxsize=200000)
def words(t):return {PREP_SYNONYMS.get(w,w) for w in tokens(plain(t))}
def state(line):
 s=plain(line['food_text']);raw=plain(line['raw_line'])
 if re.search(r'\b(dry|dried|powder|powdered|dehydrated)\b',s):return 'dry'
 if 'frozen' in s:return 'frozen_cooked' if COOKED.search(s) else 'frozen'
 if 'canned' in s or line['unit'] in {'can','tin'} or CANNED.search(raw):return 'canned'
 if COOKED.search(s):return 'cooked'
 return 'raw'

def strict_volume_density(line,food):
 source=words(line['food_text']);preps={'chopped','sliced','shredded','ground','whole','mashed','crumbs','melted','packed','whipped'};options=[]
 for p in food.get('foodPortions',[]):
  modifier=p['modifier'].casefold().split('(')[0].strip()
  if re.search(r'\b(yields?|refuse|prepared)\b',modifier):continue
  m=UNIT_PATTERN.search(modifier)
  if not m:continue
  u=UNIT_ALIASES.get(m['u'].rstrip('s'),UNIT_ALIASES.get(m['u']))
  if u not in VOLUME:continue
  amount=Fraction(str(p['amount']));inline=fraction(m['n']) if m['n'] else Fraction(1)
  if amount<=0 or not inline or (amount!=1 and inline!=1):continue
  prep=words(modifier)&preps
  if 'whipped' in prep and 'whipped' not in source:continue
  if 'melted' in prep and 'melted' not in source:continue
  if 'mashed' in prep and 'mashed' not in source:continue
  score=20*len(prep&source)-3*len(prep-source)+(4 if u==line['unit'] else 2 if u=='cup' else 0)
  options.append((score,-p['id'],Fraction(str(p['gramWeight']))*VOLUME['cup']/(amount*inline*VOLUME[u]),p))
 if not options:return None
 _,_,g,p=max(options,key=lambda x:(x[0],x[1]));return g,p

class TypedFoods:
 def __init__(self,foods):
  self.foods=foods;self.resolved={};self.missing=[]
  def add(key,pattern,avoid=(),prefer=()):
   pool=[f for f in foods.values() if re.search(pattern,f['description'],re.I) and not any(re.search(x,f['description'],re.I) for x in avoid) and not nutrient_profile(f)['missing_macros']]
   if not pool:self.missing.append((key,pattern));return
   f=min(pool,key=lambda f:(-sum(bool(re.search(x,f['description'],re.I)) for x in prefer),len(f['description']),f['fdcId']));self.resolved[key]=f
  self.add=add
  add('chicken.raw.breast',r'^Chicken, broiler or fryers, breast, skinless, boneless, meat only, raw$')
  add('chicken.raw.whole',r'^Chicken, broilers or fryers, meat and skin, raw$')
  add('chicken.cooked.breast',r'^Chicken, broilers or fryers, breast, meat only, cooked, roasted$')
  add('chicken.raw.breast_skin',r'^Chicken, broilers or fryers, breast, meat and skin, raw$')
  add('chicken.cooked',r'^Chicken, broilers or fryers, meat only, cooked, stewed$')
  add('chicken.raw.thigh',r'^Chicken, broilers or fryers, dark meat, thigh, meat only, raw$')
  add('egg.raw',r'^Egg, whole, raw, fresh$')
  add('egg.boiled',r'^Egg, whole, cooked, hard-boiled$')
  add('egg.scrambled',r'^Egg, whole, cooked, scrambled$')
  add('ham',r'^Pork, cured, ham, boneless,.*(?:roasted|unheated)$',avoid=('extra lean','low sodium'),prefer=('regular','roasted'))
  add('beef.stew',r'^Beef, chuck for stew,.*raw',avoid=('all grades','marinated'),prefer=('select','lean and fat'))
  add('hotdog',r'^Frankfurter, meat$',avoid=('turkey',))
  add('milk',r'^Milk, whole, 3.25% milkfat, with added vitamin D$')
  add('milk.powder',r'^Milk, dry, nonfat, regular, without added vitamin A and vitamin D$')
  add('milk.powder.whole',r'^Milk, dry, whole, without added vitamin D$')
  add('milk.evaporated',r'^Milk, canned, evaporated, with added vitamin D',avoid=('nonfat','lowfat'))
  add('milk.condensed',r'^Milk, canned, condensed, sweetened$')
  add('potato.peeled.raw',r'^Potatoes, flesh,.*raw')
  add('sugar',r'^Sugars, granulated$');add('sugar.brown',r'^Sugars, brown$');add('sugar.powder',r'^Sugars, powdered$')
  add('jelly',r'^Jellies$');add('jam',r'^Jams and preserves$',avoid=('low sugar',))
  add('gelatin.mix',r'^Gelatin desserts, dry mix',avoid=('reduced','calorie','aspartame'))
  add('gelatin.sugarfree',r'^Gelatin desserts, dry mix.*(?:reduced|aspartame)')
  add('gelatin.plain',r'^Gelatins, dry powder, unsweetened$')
  add('mustard',r'^Mustard, prepared, yellow$')
  add('tomato.sauce',r'^Tomato products, canned, sauce$')
  add('pasta.sauce',r'^Sauce, pasta, spaghetti/marinara, ready-to-serve$',avoid=('low sodium',))
  add('wrappers',r'^Wonton wrappers \(includes egg roll wrappers\)$')
  add('v8',r'^Vegetable juice cocktail, canned$',avoid=('low sodium',))
  add('stuffing',r'^Bread, stuffing, dry mix$')
  add('mustard.blackpepper',r'^Spices, pepper, black$');add('mustard.redpepper',r'^Spices, pepper, red or cayenne$');add('mustard.whitepepper',r'^Spices, pepper, white$')
  add('breadcrumb',r'^Bread, crumbs, dry, grated, plain$')
  add('bread.freshcrumb',r'^Bread, white, commercially prepared \(includes soft bread crumbs\)$')
  add('yogurt.plain.nonfat',r'^Yogurt, plain, skim milk$',avoid=('fruit','sweetened'))
  add('yogurt.plain',r'^Yogurt, plain, whole milk$',avoid=('fruit','sweetened'))
  basic={
   'spinach':r'^Spinach,','zucchini':r'^Squash, summer, zucchini, includes skin,','squash':r'^Squash, summer, all varieties,','carrot':r'^Carrots,','potato':r'^Potatoes,','tomato':r'^Tomatoes, red, ripe,','broccoli':r'^Broccoli,','cauliflower':r'^Cauliflower,','cabbage':r'^Cabbage,','onion':r'^Onions,','mushroom':r'^Mushrooms,','greenbean':r'^Beans, snap, green,','corn':r'^Corn, sweet, yellow,','pea':r'^Peas, green,','pepper.bell':r'^Peppers, sweet, green,',
  }
  for root,prefix in basic.items():
   add(root+'.raw',prefix+r'.*\braw\b',avoid=('juice','dehydrated','babyfood'),prefer=('all types','year round average','white, raw','flesh and skin'))
   add(root+'.canned',prefix+r'.*\bcanned\b',avoid=('creamed','cream style','pickled','juice','puree','sauce'),prefer=('regular pack','solids and liquids','packed in tomato juice'))
   add(root+'.drained',prefix+r'.*\bcanned\b.*drained solids',avoid=('pickled','juice','puree','sauce'),prefer=('regular pack',))
   add(root+'.cooked',prefix+r'.*\bcooked\b',avoid=('canned','frozen','fried','dehydrated'),prefer=('boiled','without salt'))
   add(root+'.frozen',prefix+r'.*\bfrozen\b.*\bunprepared\b',avoid=('cooked','boiled','fried','cream'),prefer=('chopped','cut off cob'))
   add(root+'.frozen_cooked',prefix+r'.*\bfrozen\b.*(?:cooked|boiled)',avoid=('cream',),prefer=('without salt',))
  for bean in ['black','pinto','kidney','great northern','navy','lima']:
   for st,term in [('raw','raw'),('cooked','cooked, boiled'),('canned','canned')]:add('bean.'+bean+'.'+st,r'^Beans, '+bean+r'.*'+term,avoid=('with franks','pork'),prefer=('without salt','solids and liquids'))
  add('bean.baked.canned',r'^Beans, baked, canned,',avoid=('franks','pork'),prefer=('vegetarian',))
  for soup in ['potato','chicken','mushroom','celery','cheese']:
   p=r'^Soup, '+(r'cream of '+soup if soup!='cheese' else 'cheese')+r', canned, condensed'
   add('soup.'+soup,p,avoid=('reduced','low sodium'))
 def choose(self,line):
  s=plain(line['food_text']);w=words(s);st=state(line);key=None;note=[]
  if w&ORGAN:return None,[]
  if 'chicken' in w and w&{'wing','leg','drumstick'}:return None,[]
  if ('chicken' in w or w&{'broiler','fryer'} or re.search(r'broiler.?fryer|broiler/fryer',s)) and not w&{'soup','broth','stock','bouillon','gravy','sauce','seasoning','base','flavor','salad','spread','breaded','nugget','patty','sausage','ground'}:
   if st in {'cooked','frozen_cooked'}:key='chicken.cooked.breast' if 'breast' in w else 'chicken.cooked'
   elif st=='canned':return None,[]
   elif 'thigh' in w:key='chicken.raw.thigh'
   elif line['kind'] in {'count','count_or_unit_unspecified'} and line['unit'] not in {'package','packet','bag','box'} and not w&{'breast','thigh','fillet','piece','cutlet','tender','leg','wing','meat','boneless','skinless'}:key='chicken.raw.whole'
   elif re.search(r'cut[ -]?up|quartered|broiler|fryer|whole',s) and not w&{'breast','thigh','meat','boneless','skinless'}:key='chicken.raw.whole'
   else:key='chicken.raw.breast_skin' if re.search(r'skin[ -]on|with skin',s) else 'chicken.raw.breast'
  elif 'egg' in w and not w&{'roll','wrap','wrapper','noodle','substitute','white'}:
   key='egg.boiled' if 'boiled' in s else 'egg.scrambled' if 'scrambled' in s else 'egg.raw' if not COOKED.search(s) else None
  elif w&{'ham'} and not w&{'hock','bone','salad','spread'}:key='ham'
  elif re.search(r'stew(?:ing)? (?:beef|meat)|beef for stew|stew beef',s):key='beef.stew'
  elif re.search(r'hot[ -]?dogs?|frankfurters?',s) and 'relish' not in s:key='hotdog'
  elif ('pet' in w and 'milk' in w) or ('milk' in w and 'evaporated' in w):key='milk.evaporated'
  elif ('eagle' in w and 'brand' in w and 'milk' in w) or ('milk' in w and 'condensed' in w):key='milk.condensed'
  elif 'milk' in w and not w&{'coconut','almond','soy','goat','sheep','oat','rice','buttermilk'}:
   key=('milk.powder.whole' if 'whole' in w else 'milk.powder') if w&{'powder','powdered','dry'} else 'milk' if not w&{'skim','nonfat','fatfree','lowfat','evaporated','condensed'} and not re.search(r'\d\s*%',s) else None
  elif 'yogurt' in w and 'plain' in w:key='yogurt.plain.nonfat' if re.search(r'nonfat|fat[ -]?free|skim',s) else 'yogurt.plain'
  elif 'sugar' in w and not w&{'cookie','cake','mix','substitute'} and not re.search(r'sugar[ -]?free|sugar snap|sugar pea',s):key='sugar.powder' if w&{'powder','powdered','confectioner'} else 'sugar.brown' if w&{'brown','turbinado','raw'} else 'sugar'
  elif re.search(r'jell[ -]?o\b|\bjello\b',s):key='gelatin.sugarfree' if re.search(r'sugar[ -]?free|diet',s) else 'gelatin.mix'
  elif 'gelatin' in w:key='gelatin.plain' if w&{'unflavored','unflavoured','plain','unsweetened'} else 'gelatin.mix'
  elif re.search(r'\b(jell(?:y|ies)|jam|marmalade|preserves)\b',s) and 'pepper' not in w:key='jelly' if 'jelly' in w else 'jam'
  elif 'mustard' in w and not w&{'green','seed','powder','dry'} and ('ground' not in w or 'stone' in w):key='mustard'
  elif re.search(r'spaghetti sauce|marinara|pasta sauce',s):key='pasta.sauce'
  elif 'tomato' in w and 'sauce' in w:key='tomato.sauce'
  elif 'pepperidge' in w and w&{'dressing','stuffing'}:key='stuffing'
  elif 'pepper' in w and not w&{'sauce','bell','green','sweet','fresh','pickled'} and not w&{'chopped','sliced'}:key='mustard.whitepepper' if 'white' in w else 'mustard.redpepper' if w&{'red','cayenne'} else 'mustard.blackpepper'
  elif re.search(r'egg.?roll (?:wrap|wrapper)|wonton (?:wrap|wrapper)',s):key='wrappers'
  elif re.search(r'\bv.?8\b',s) and 'splash' not in s:key='v8'
  elif re.search(r'bread ?crumb',s):key='bread.freshcrumb' if 'fresh' in w or 'soft' in w else 'breadcrumb'
  elif re.search(r'cream of (potato|chicken|mushroom|celery)(?: soup)?',s):key='soup.'+re.search(r'cream of (potato|chicken|mushroom|celery)',s)[1]
  elif 'cheese' in w and 'soup' in w:key='soup.cheese'
  elif 'bean' in w and 'baked' in w:key='bean.baked.canned'
  elif 'bean' in w and 'green' in w:key='greenbean.'+('drained' if st=='canned' and w&{'drained','rinsed'} else st)
  elif 'bean' in w:
   for b in ['great northern','kidney','black','pinto','navy','lima']:
    if b in s:key='bean.'+b+'.'+('cooked' if st=='canned' and w&{'drained','rinsed'} else 'canned' if st=='canned' else 'cooked' if st=='cooked' else 'raw');break
  else:
   root=None
   if 'zucchini' in w:root='zucchini'
   elif 'squash' in w and w&{'yellow','summer'}:root='squash'
   elif 'spinach' in w:root='spinach'
   elif 'carrot' in w:root='carrot'
   elif 'potato' in w and not w&{'chip','flour','starch','flake','instant'}:root='potato'
   elif 'tomato' in w and not w&{'juice','paste','puree','sauce','soup'}:root='tomato'
   elif 'broccoli' in w:root='broccoli'
   elif 'cauliflower' in w:root='cauliflower'
   elif 'cabbage' in w and not w&{'coleslaw','sauerkraut'}:root='cabbage'
   elif 'onion' in w and not w&{'green','spring','scallion','dry','dried','dehydrated','powder','instant','soup','salt','french','fried'}:root='onion'
   elif 'mushroom' in w and not w&{'soup','dried','dry','powder'}:root='mushroom'
   elif 'green' in w and 'bean' in w:root='greenbean'
   elif 'corn' in w and not w&{'meal','cornmeal','flour','starch','cornstarch','syrup','cream','creamed','bread','tortilla','flake','flakes','cereal','muffin','mix'}:root='corn'
   elif 'pea' in w and not w&{'split','dry','dried','snow','snap','sugar'}:root='pea'
   elif 'pepper' in w and w&{'bell','green','sweet'} and not w&{'sauce','powder','ground','chili','chile','jalapeno','cayenne'}:root='pepper.bell'
   if root=='potato' and 'peeled' in w and st=='raw' and 'potato.peeled.raw' in self.resolved:key='potato.peeled.raw'
   elif root:key=root+'.'+('drained' if st=='canned' and w&{'drained','rinsed'} and root+'.drained' in self.resolved else st)
  # A produce word inside a compound product must not become a whole vegetable.
  if key and key.split('.')[0] in {'spinach','zucchini','squash','carrot','potato','tomato','broccoli','cauliflower','cabbage','onion','mushroom','greenbean','corn','pea','pepper'} and key not in {'tomato.sauce'} and w&{'soup','broth','stock','flour','powder','mix','cereal','flake','bread','chip','dressing','pudding','starch'}:key=None
  food=self.resolved.get(key)
  if food:note=['Typed reference policy '+str(key)+': '+food['description']+'. Any unspecified variety/size is a disclosed project reference, not an author fact.']
  return food,note

def typed_defect(line,food):
 s=plain(line['food_text']);w=words(s);d=words(food['description']);desc=food['description'].casefold()
 if re.search(r'corn ?flake|corn chex',s) and not (desc.startswith('cereals') and 'corn' in d):return 'corn_cereal_not_whole_sweet_corn'
 if w&{'chile','chili'} and 'tomato' not in w and desc.startswith('tomato'):return 'chili_pepper_not_tomato_with_chilies'
 if w&{'spaghetti','macaroni','pasta','noodle'} and not w&{'sauce','soup','spinach','tomato','vegetable'} and desc.startswith(('pasta,','spaghetti,','noodles,')) and d&{'spinach','tomato','vegetable'}:return 'plain_pasta_not_vegetable_enriched_variant'
 if w&{'bouillon','broth','stock'} and not d&{'bouillon','broth','stock'}:return 'broth_product_class_mismatch'
 if 'bouillon' in w and not d&{'dry','powder','dehydrated','cube','granule'}:return 'dry_bouillon_not_diluted_broth'
 if re.search(r'knorr.*vegetable.*soup',s) and 'vegetable' not in d:return 'vegetable_soup_mix_not_onion_mix'
 if desc.startswith('fat,') and 'fat' not in w:return 'extracted_fat_is_not_muscle_meat'
 if 'separable fat' in desc and 'lean' not in d and 'fat' not in w:return 'extracted_fat_is_not_muscle_meat'
 for organ in ORGAN:
  if organ in d and organ not in w:return 'unrequested_organ:'+organ
 for product in ['spread','relish','frank','frankfurter','meatball','entree']:
  if product in d and product not in w and not (product=='frankfurter' and re.search(r'hot.?dog',s)):return 'unrequested_prepared_product:'+product
 if 'juice' in d and not w&{'juice','juiced','juicing','squeezed'} and 'packed in' not in desc and 'juice pack' not in desc and not re.search(r'\bv.?8\b',s):return 'whole_food_is_not_extracted_juice'
 if w&{'jelly','jam','marmalade','preserves'} and not d&{'jelly','jellie','jam','preserve'}:return 'fruit_preserve_is_not_fruit'
 if 'sauce' in w and not d&{'sauce','gravy','dressing'}:return 'sauce_is_not_a_prepared_entree'
 if 'coleslaw' in w and 'mix' in w and ('kfc' in d or desc.startswith('salads,') or 'coleslaw' in d):return 'raw_slaw_mix_not_prepared_dressed_salad'
 if 'mustard' in w and not w&{'green','seed','powder','dry'} and 'greens' in desc:return 'prepared_mustard_not_mustard_greens'
 if re.search(r'cream of (?:potato|chicken|mushroom|celery)',s) and state(line)=='canned' and 'prepared' in d and not w&{'prepared','diluted','ready'}:return 'condensed_can_not_prepared_diluted_soup'
 fresh={'vegetable','pea','corn','bean','chicken','beef','pork','lamb','salmon','cod','spinach','zucchini','carrot','potato','tomato','broccoli','cauliflower','cabbage','onion','mushroom','egg'}
 product={'bacon','ham','sausage','frankfurter','soup','sauce','juice','paste','puree','powder','flour','starch','chip','mix','stuffing','salad','dressing','spread','salt'}
 if w&fresh and not w&product:
  st=state(line)
  if st=='raw' and d&{'canned','frozen','cooked','boiled','fried','roasted','scrambled','dried','dehydrated'}:return 'plain_raw_food_not_processed_default'
  if st=='canned' and d&{'raw','uncooked'}:return 'can_is_not_raw_uncooked_food'
  if st=='frozen' and d&{'cooked','boiled','fried','roasted'}:return 'unprepared_frozen_food_not_cooked_default'
 if re.search(r'\b(greek)\b',s) and 'yogurt' in w and 'greek' not in d:return 'explicit_greek_yogurt_type_missing'
 if re.search(r'fat[ -]?free|nonfat|skim',s) and 'milk' in w and not d&{'nonfat','skim','fatfree'}:return 'nonfat_milk_not_whole_milk'
 if 'sugar' in w and desc.startswith('sugar-apples'):return 'sugar_is_not_sugar_apple_fruit'
 if 'milk' in w and w&{'powdered','dry','powder'} and (not desc.startswith('milk,') or not d&{'dry','powder','powdered'}):return 'powdered_milk_is_not_a_dessert_mix'
 if 'plain' in w and 'yogurt' in w and d&{'fruit','vanilla','chocolate'}:return 'plain_yogurt_not_flavored_yogurt'
 if re.search(r'egg.?roll (?:wrap|wrapper)',s) and 'wrapper' not in d:return 'wrapper_is_not_bread_roll'
 if re.search(r'jell[ -]?o\b|\bjello\b',s) and not d&{'gelatin','gelatins'}:return 'gelatin_dessert_is_not_ice_cream_or_fruit'
 return None
