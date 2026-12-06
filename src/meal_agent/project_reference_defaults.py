"""Deterministic, disclosed reference defaults for well-identified ingredients.

These select a project reference, not an assertion of the author's hidden brand.
Weights come from source amounts and pinned USDA portions; unmatched count units
are not guessed by this module. Semantic similarity alone never grants a match.
"""
import re
from .bulk_food_validation import tokens,CRITICAL
from .local_food_estimates import compatible,EXTRA_FOODS,reference_volume_density
from .source_standardization import nutrient_profile
from .volume_standards import identity

# Ingredients whose USDA category names differ from ordinary cooking names.
SYNONYMS={'scallion':'onion','spring':'green','bell':'sweet','garbanzo':'chickpea','cilantro':'coriander','aubergine':'eggplant','courgette':'zucchini','prawn':'shrimp','catsup':'ketchup','oleo':'margarine','mayo':'mayonnaise','spaghetti':'pasta','macaroni':'pasta','noodle':'pasta','hamburger':'beef','bisquick':'biscuit','velveeta':'cheese'}
STOP=set('a an the of for with and or in up into to drained rinsed cut finely coarsely chopped minced diced shredded grated sliced crushed fresh freshly small medium large extra jumbo whole boneless skinless seeded peeled cubed softened melted firmly packed divided about approximately thin thinly thick roughly roughly beaten low fat regular lean meat dry raw uncooked cooked frozen canned can package packet jar box head clove ounce oz pound lb cup tablespoon teaspoon optional tightly lightly loosely ready serve prepared brand plain all purpose'.split())
PROTEINS={'chicken','beef','pork','lamb','turkey','duck','goose','venison','bison','goat','rabbit','quail','salmon','tuna','shrimp','cod','crab','lobster','scallop','mussel','oyster','herring','mackerel','haddock','halibut','tilapia','trout','sardine','anchovy','snapper','flounder','sole','squid','octopus','clam','crayfish'}

def normalized(t):return {SYNONYMS.get(w,w) for w in tokens(t)}
def profile_reason(source,query,food,score):
    s=normalized(source);q=normalized(query);d=normalized(food['description']);desc=food['description'].casefold()
    reason=compatible(source,query,food,'mass',1)
    if reason:return reason
    if 'turkey' in d:return 'turkey_excluded'
    if d&PROTEINS and (d&PROTEINS)-(q&PROTEINS):return 'additional_animal_species'
    if 'meatless' in d and 'meatless' not in s:return 'unrequested_meat_substitute'
    if 'babyfood' in d:return 'babyfood_not_generic_reference'
    if 'dried' in d and not (s&{'dried','dry','powder','dehydrated'}):return 'unrequested_dried_form'
    if ({'raw','uncooked'}&q) and ({'cooked','prepared','fried','boiled','roasted','baked'}&d) and not ({'raw','uncooked','unprepared'}&d):return 'raw_default_conflict'
    if not q&{'cooked','boiled','fried','roasted','baked','stewed','prepared'} and d&{'fried','roasted','boiled','baked','cooked'}:return 'unspecified_fresh_food_not_default_cooked'
    # Named project hints define the otherwise unspecified variant/brand proxy.
    core=q-STOP-{'contents','long','grain','edible','portion','english','enriched','standard','nutrition','reference','proxy','yellow','red','green','white','brown'}
    if not core or not core<=d:return 'identity_words_not_all_supported'
    if float(score)<.72:return 'semantic_score_below_guarded_threshold'
    return None

def proposal(entry,foods):
    c=entry['case'];source=c['source_food'];q=entry['query']
    for candidate in entry['candidates']:
        f=foods[candidate['fdc_id']]
        if profile_reason(source,q,f,candidate['score']):continue
        if nutrient_profile(f)['missing_macros']:continue
        p=dict(case_id=c['case_id'],status='project_estimate',fdc_id=f['fdcId'],unit='gram',grams_per_unit_estimate=1,edible_fraction_estimate=1,assumptions=['Project reference variant selected by identity-word, attribute and food-category guards; it is a proxy, not an author brand claim. Household weights, if used, come from the pinned USDA portions.'],project_rule_version='guarded-source-reference-defaults-1',source_compatible_variant=source,project_query_hint=q,source_case_kind=c['kind'],source_author_facts_replaced=False,deterministic_reference=True)
        if c['kind']=='volume':
            v=reference_volume_density(dict(food_text=source,unit='cup'),f)
            if v is None:continue
            p.update(unit='cup',grams_per_unit_estimate=str(v[0]))
        elif c['kind'] in {'count','count_or_unit_unspecified'}:
            # Application will use source USDA count portions. Deliberately
            # different unit prevents treating a placeholder 1 g as item mass.
            p.update(unit='__require_usda_count_portion__')
        return p
    return None
