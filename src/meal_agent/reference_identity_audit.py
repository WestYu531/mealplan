"""Additional all-row food identity checks, including named-brand proxies."""
import re
from .bulk_food_validation import tokens
BRANDS={
 'cool whip':('topping','frozen'), 'bisquick':('biscuit','mix'),
 'miracle whip':('mayonnaise','type'), 'velveeta':('cheese','process'),
 'cheez whiz':('cheese','spread'), 'eagle brand':('milk','condensed','sweetened'),
 'ro-tel':('tomato','chili'), 'rotel':('tomato','chili'),
 'rice krispies':('cereal','rice'), 'rice chex':('cereal','rice'),
 'corn flakes':('cereal','corn'), 'cornflakes':('cereal','corn'),
 'oleo':('margarine',), 'tater tots':('potato',),
}
FOODS=set('apple apricot artichoke asparagus avocado banana beet blackberry blueberry cabbage cantaloupe cauliflower celery cherry chestnut chickpea cucumber date eggplant grape grapefruit kale kiwi leek lemon lettuce lima mango melon mint mustard nectarine orange parsley peach pear pea pepper pineapple plum pomegranate prune radish raisin raspberry rhubarb rutabaga squash strawberry turnip watermelon yam zucchini bean garlic ginger mustard lentil couscou quinoa bulgur rye barley oat bread cracker cereal pasta noodle chocolate cocoa molasses maple ketchup mayonnaise vinegar mustard vanilla coffee tea coconut sesame walnut pecan cashew almond peanut pistachio hazelnut macadamia prune broccoli carrot potato spinach mushroom tofu tempeh seitan cranberry kale brussel sprout okra olive collard escarole endive chard'.split())
ALIASES={'garbanzo':'chickpea','scallion':'onion','aubergine':'eggplant','courgette':'zucchini','cilantro':'coriander','prune':'plum','mayo':'mayonnaise','dijon':'mustard','macaroni':'pasta','spaghetti':'pasta','noodle':'pasta','oatmeal':'oat','catsup':'ketchup','oleo':'margarine','tahini':'sesame','hamburger':'beef','hamburg':'beef','chuck':'beef','breadcrumb':'bread','sherry':'wine','sprouted':'sprout','mungbean':'bean'}
GENERIC={'a','an','the','of','for','with','and','or','in','up','into','to','fresh','freshly','finely','coarsely','chopped','minced','diced','sliced','crushed','grated','shredded','cut','large','small','medium','extra','thin','thick','raw','cooked','canned','frozen','dried','dry','whole','plain','regular','boneless','skinless','peeled','seeded','firmly','packed','divided','can','package','packet','jar','carton','container','tub','box','bag','bottle','stick','piece','clove','head','stalk','bunch','sprig','ounce','oz','g','lb','pound','about','softened','melted','beaten','drained','rinsed','optional','taste','needed'}
def defect(source,description):
 original_source_tokens=tokens(source)
 s={ALIASES.get(w,w) for w in original_source_tokens};d={ALIASES.get(w,w) for w in tokens(description)};lower=source.casefold()
 if original_source_tokens&{'hamburger','hamburg'}:s.add('ground')
 if 'cherry' in s and 'tomato' in s:s.remove('cherry')
 for bag in [s,d]:
  if 'waterchestnut' in bag:bag.remove('waterchestnut');bag.update({'water','chestnut'})
 registered_brand=False
 for name,required in BRANDS.items():
  if name in lower:
   if not set(required)<=d:return 'named_product_proxy_wrong_food_class:'+name
   registered_brand=True;s|=set(required)
 for food in FOODS:
  if food in s and food not in d:
   if food=='chestnut' and 'water' in s and 'waterchestnut' in d:continue
   return 'explicit_food_anchor_missing:'+food
 if 'water' in s and 'chestnut' in s and not ('waterchestnut' in d or {'water','chestnut'}<=d):return 'water_chestnut_is_not_tree_nut'
 if s&{'chicken','duck','goose'}:
  for part in ['breast','thigh','wing','drumstick']:
   if part in s and part not in d:return 'explicit_poultry_part_missing:'+part
 if 'ground' in s and s&{'beef','pork','lamb','chicken'} and 'ground' not in d:return 'ground_meat_not_a_whole_cut'
 if 'steak' in s and d&{'ground','canned'}:return 'steak_not_ground_or_canned_food'
 if 'fresh' in s and not s&{'cooked','boiled','fried','roasted','baked'} and d&{'cooked','boiled','fried','roasted','baked'}:return 'fresh_input_with_cooked_reference'
 if 'processed' in s and 'cheese' in s and not d&{'processed','process'}:return 'processed_cheese_not_plain_cheese'
 for special in ['bran','germ','meatless','dehydrated']:
  if special in d and special not in s:return 'unrequested_special_form:'+special
 if d&{'mix','dinner','babyfood'} and not s&{'mix','dinner','babyfood'}:return 'composite_preparation_for_plain_input'
 animals={'chicken','beef','pork','lamb','turkey','duck','goose','venison','bison','goat','rabbit','salmon','tuna','shrimp','cod','crab','lobster'}
 allowed_species=s&animals
 if not allowed_species and s&{'bacon','ham','pancetta','prosciutto','sausage'}:allowed_species={'pork'}
 if (d&animals)-allowed_species:return 'additional_animal_species'
 for addition in ['cheese','chocolate','cocoa','peanut','almond','coconut','ham','bacon','sausage']:
  if addition=='cheese' and s&{'parmesan','mozzarella','cheddar','ricotta','feta','swiss','gouda','provolone','brie','gruyere','asiago','pecorino','monterey'}:continue
  if addition in d and addition not in s:return 'unrequested_rich_food_addition:'+addition
 # Do not accept an opaque brand/product merely because a model supplied an ID.
 substantive=s-GENERIC
 if not registered_brand and substantive and not substantive&d:return 'no_food_identity_anchor_or_registered_brand'
 return None
