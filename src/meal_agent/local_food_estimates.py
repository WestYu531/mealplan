"""Check and apply explicitly labeled project food/weight estimates.

Author facts are immutable; compatible references and estimated weights are
separate fields. No model-supplied nutrient values are consumed.
"""
import copy,math,re
from fractions import Fraction
from .bulk_food_validation import incompatible,tokens,VOLUME,CRITICAL,UNIT_PATTERN,UNIT_ALIASES,convert as source_convert
from .source_standardization import nutrient_profile
from .count_standards import decimal_text,MASS,MASS_G
from .recipe_recovery import Recovery,fraction as parse_fraction

EXTRA_FOODS={'duck','goose','venison','bison','crab','lobster','scallop','mussel','oyster','cucumber','zucchini','apple','banana','pumpkin','pineapple','peach','lentil','cracker','cocoa','chocolate','swiss','feta','ricotta','sausage','bacon','ham','protein','whey'}
EXTRA_FOODS|={'goat','rabbit','quail','herring','mackerel','haddock','halibut','tilapia','trout','sardine','anchovy','snapper','flounder','sole','squid','octopus','clam','crayfish'}

def compatible(source,query,food,case_kind,edible_fraction):
    desc=food['description'].casefold();s=tokens(source);d=tokens(desc)
    if re.search(r'\b(?:packed|canned|in)\s+(?:olive\s+)?oil\b',source,re.I) and 'oil' not in d:return 'explicit_oil_packing_medium_missing'
    if 'with added solution' in desc and not re.search(r'\b(solution|brined|enhanced)\b',source,re.I):return 'unrequested_added_solution_reference'
    q=tokens(query)
    if ({'raw','uncooked'}&q) and ({'cooked','boiled','fried','baked','roasted','prepared'}&d) and not ({'raw','uncooked','unprepared'}&d):return 'declared_raw_project_default_conflicts_with_cooked_reference'
    if ('stock' in s or 'broth' in s) and not ('stock' in d or 'broth' in d):return 'broth_or_stock_is_not_a_solid_vegetable'
    if ({'stock','broth'}&s) and 'vegetable' in s and 'vegetable' not in d:return 'vegetable_broth_reference_required'
    if ({'stock','broth'}&s) and 'fish' in s and 'fish' not in d:return 'fish_broth_reference_required'
    if 'fresh' in s and ({'dry','dried','dehydrated','powdered'}&d):return 'explicit_fresh_form_is_not_dried'
    if 'dried' in s and not ({'dry','dried','dehydrated'}&d):return 'explicit_dried_form_missing'
    for word in EXTRA_FOODS:
        if word in s and word not in d:return 'explicit_food_type_mismatch:'+word
    if 'vinegar' in s and not desc.startswith('vinegar'):return 'vinegar_is_not_wine_or_dressing'
    if 'wine' in s and 'vinegar' not in s and 'vinegar' in d:return 'wine_is_not_vinegar'
    if 'cool whip' in source.casefold() and not ('topping' in desc and 'frozen' in desc):return 'frozen_dessert_topping_required'
    if 'rice krispies' in source.casefold() and not (desc.startswith('cereals ready-to-eat') and 'rice' in d):return 'breakfast_cereal_required'
    if source.strip().casefold()=='rice' and not ('rice' in d and ('raw' in d or 'uncooked' in d)):return 'declared_uncooked_rice_default_required'
    if ('cream' in s and 'cheese' not in s and 'soup' not in s) and desc.startswith('cheese'):return 'liquid_cream_is_not_cream_cheese'
    if ('mayo' in s or 'mayonnaise' in s) and 'type' not in s and 'mayonnaise type' in desc:return 'mayonnaise_is_not_mayonnaise_type_dressing'
    if 'yogurt' in s and 'greek' in s and 'greek' not in d:return 'explicit_greek_yogurt_type_missing'
    if re.search(r'whole[ -]?wheat',source,re.I) and not re.search(r'whole[ -]?(?:wheat|grain)',desc):return 'explicit_whole_grain_type_missing'
    if re.search(r'\blow[ -]fat\b',source,re.I) and not re.search(r'\b(low[ -]fat|reduced[ -]fat|nonfat|fat[ -]free)\b',desc):return 'explicit_low_fat_attribute_missing'
    if re.search(r'\bskin[ -]on\b',source,re.I) and 'meat and skin' not in desc:return 'skin_on_reference_missing_skin'
    reason=incompatible(source,food)
    if reason=='explicit_dijon_type_not_supported' and desc.startswith('mustard, prepared'):reason=None
    if reason=='explicit_food_identity_not_supported:rice' and 'vinegar' in s and desc.startswith('vinegar'):reason=None
    if reason=='explicit_food_identity_not_supported:powder' and 'dry' in d and (desc.startswith('milk,') or desc.startswith('cocoa,')):reason=None
    if reason=='explicit_percentage_not_supported' and re.search(r'\b0\s*%',source) and ({'nonfat','skim'}&d) and float(nutrient_profile(food)['per_100g'].get('fat_g','100'))<.5:reason=None
    if reason=='explicit_bone_or_skin_yield_not_resolved' and edible_fraction<1:reason=None
    return reason

def validate_proposal(parsed,entry,foods):
    p=copy.deepcopy(parsed);case=entry['case'];allowed={x['fdc_id'] for x in entry['candidates']}
    if p.get('case_id')!=case['case_id']:return None,'wrong_case_id'
    if p.get('status')!='project_estimate':return None,'model_unresolved'
    if type(p.get('fdc_id')) is not int or p['fdc_id'] not in allowed:return None,'foreign_food_id'
    if isinstance(p.get('assumptions'),str):p['assumptions']=[p['assumptions']]
    if not p.get('assumptions') or not all(isinstance(x,str) and x.strip() for x in p['assumptions']):return None,'missing_assumptions'
    try:
        grams=float(p['grams_per_unit_estimate']);fraction=float(p['edible_fraction_estimate'])
        if not math.isfinite(grams) or not math.isfinite(fraction) or not 0<grams<=10000 or not 0<fraction<=1:return None,'invalid_weight_or_yield'
    except (TypeError,ValueError,KeyError):return None,'invalid_numeric_fields'
    if case['kind'] in {'mass','package_mass'}:p.update(unit='gram',grams_per_unit_estimate=1)
    if case['kind']=='volume' and p.get('unit')!='cup':return None,'wrong_volume_basis'
    if case['kind'] in {'count','count_or_unit_unspecified'} and p.get('unit')!=(case['unit'] or 'item'):return None,'wrong_count_basis'
    food=foods[p['fdc_id']]
    # Material alternatives may select a source-listed option, not a new food.
    variants=[case['source_food']]
    if ' or ' in case['source_food'].casefold() and 'without' not in case['source_food'].casefold():
        variants=re.split(r'\bor\b',case['source_food'],flags=re.I)
        all_food=tokens(case['source_food'])&(set(CRITICAL)|EXTRA_FOODS|{'oil','wine','vinegar','broth','stock','gravy','bread','bean','pea'})
        modifiers={'fresh','frozen','red','white','brown','dry','cooked','uncooked','raw','small','medium','large','olive','canola','vegetable','beef','chicken','mushroom'}
        enriched=[]
        for v in variants:
            words=tokens(v)
            if words and words<=modifiers:
                shared=all_food-words
                if len(shared)==1:v=v+' '+next(iter(shared))
            enriched.append(v)
        variants=enriched
    failures=[compatible(v.strip(),entry['query'],food,case['kind'],fraction) for v in variants]
    if all(failures):return None,';'.join(sorted(set(failures)))
    if nutrient_profile(food)['missing_macros']:return None,'missing_source_macros'
    p.update(project_rule_version='local-food-estimates-1',source_compatible_variant=variants[failures.index(None)].strip(),project_query_hint=entry['query'],source_case_kind=case['kind'],source_author_facts_replaced=False)
    return p,None

def reference_volume_density(line,food):
    options=[];source_words=tokens(line['food_text']);preps={'chopped','diced','sliced','grated','shredded','ground','whole','mashed','cubes','halves','crumbs'}
    for p in food.get('foodPortions',[]):
        modifier=p['modifier'].casefold()
        if re.search(r'\b(yields?|refuse|prepared)\b',modifier):continue
        m=UNIT_PATTERN.search(modifier)
        if not m:continue
        unit=UNIT_ALIASES.get(m['u'].rstrip('s'),UNIT_ALIASES.get(m['u']))
        if unit not in VOLUME:continue
        inline=parse_fraction(m['n']) if m['n'] else Fraction(1);amount=Fraction(str(p['amount']))
        if not inline or amount<=0 or (amount!=1 and inline!=1):continue
        grams=Fraction(str(p['gramWeight']))*VOLUME['cup']/(amount*inline*VOLUME[unit])
        if grams<=0:continue
        prep=tokens(modifier)&preps;score=10*len(prep&source_words)-len(prep-source_words)+(3 if unit==line['unit'] else 1 if unit=='cup' else 0)
        options.append((score,-p['id'],grams,p))
    if not options:return None
    _,_,grams,portion=max(options,key=lambda x:(x[0],x[1]));return grams,portion

def apply_estimate(line,p,food,parser):
    l=copy.deepcopy(line);extra=[]
    if not l['quantity_clue']:
        if l['alternative'] and not l['vague_or_optional'] and not l['unit_ambiguous']:
            # Same quantitative prefix applies only when the other option does
            # not carry a distinct numeric amount. Otherwise leave unresolved.
            rest=re.split(r'\bor\b',l['food_text'],maxsplit=1,flags=re.I)
            if len(rest)!=2 or re.search(r'\d',rest[1]):return None
            variant=p['source_compatible_variant'];l['food_text']=variant;l['quantity_clue']=True
            if l['kind']=='mass':l['source_input_mass_g_rational']=str(Fraction(l['quantity_rational'])*parser.mass_units[l['unit']])
            extra.append('Source-listed material alternative selected for this single project version: '+variant)
        else:return None
    fraction=Fraction(str(p['edible_fraction_estimate']));qty=Fraction(l['quantity_rational']);kind=l['kind'];weight=Fraction(str(p['grams_per_unit_estimate']))
    if compatible(l['food_text'],p.get('project_query_hint',''),food,kind,float(fraction)) is not None:return None
    if tokens(l['food_text']) in [{'chicken'},{'beef'},{'pork'},{'lamb'},{'sausage'},{'fish'}] and p.get('source_case_kind',kind)!=kind:return None
    if not re.search(r'\b(drained|rinsed|unpeeled|bone[ -]in|skin[ -]on|whole (?:chicken|fish|duck))\b',l['food_text'],re.I):fraction=Fraction(1)
    if kind=='volume':
        hints=list(MASS.finditer(l['raw_line'].casefold()))
        if hints:
            if len(hints)!=1:return None
            h=hints[0];g=sum((Fraction(x) for x in h[1].split()),Fraction(0))*Fraction(MASS_G[h[2]])
            grams=g*qty if re.search(r'\b(each|per cup)\b',l['raw_line'],re.I) else g
            extra.append('Explicit source mass takes precedence over a generic volume-density estimate.');kind='source_specific_mass_hint'
    if kind in {'count','count_or_unit_unspecified'}:
        hints=list(MASS.finditer(l['raw_line'].casefold()))
        if hints:
            if len(hints)!=1:return None
            h=hints[0];g=sum((Fraction(x) for x in h[1].split()),Fraction(0))*Fraction(MASS_G[h[2]])
            raw=l['raw_line'].casefold()
            if re.search(r'\b(each|apiece|per (?:can|package|piece))\b',raw):grams=qty*g
            elif qty==1 or re.search(r'\b(total|combined)\b',raw):grams=g
            elif re.search(r'\b(cans?|packages?|pkgs?|boxes?|cartons?|containers?|bags?|jars?|packets?|tubs?|sticks?|bottles?)\b',raw[h.end():]):grams=qty*g;extra.append('Parenthetical package size interpreted per container.')
            else:return None
            grams*=fraction
            kind='source_count_mass_hint'
    if kind in {'source_count_mass_hint','source_specific_mass_hint'}:pass
    elif kind=='mass':
        if l['source_input_mass_g_rational'] is None:return None
        grams=Fraction(l['source_input_mass_g_rational'])*fraction
    elif kind=='package_mass':
        if l['package_gross_mass_g_rational'] is None:return None
        if re.search(r'\b(drained|rinsed)\b',l['food_text'],re.I) and fraction==1:return None
        grams=Fraction(l['package_gross_mass_g_rational'])*fraction
    elif kind=='volume':
        if l['unit'] not in VOLUME:return None
        reference=reference_volume_density(l,food)
        if reference is not None:
            density,portion=reference;grams=qty*VOLUME[l['unit']]/VOLUME['cup']*density
            extra.append('Pinned USDA household volume portion used: '+portion['modifier']+'. Any preparation difference is an explicit density approximation.')
        elif p['unit']=='cup' and 1<=weight<=1500:grams=qty*VOLUME[l['unit']]/VOLUME['cup']*weight
        else:
            grams=None
            for portion in food.get('foodPortions',[]):
                proposal=dict(p,portion_id=portion['id'],status='declared_default',structural_validation='passed')
                substitute=dict(l,food_text=food['description']);result=source_convert(substitute,proposal,food)
                if result['status']=='reference_nutrition_estimate_available':grams=Fraction(result['grams_rational']);extra.append('Source USDA volume portion used; preparation density remains an approximation.');break
            if grams is None:return None
    elif kind in {'count','count_or_unit_unspecified'}:
        if p['unit']!=(l['unit'] or 'item'):
            grams=None
            for portion in food.get('foodPortions',[]):
                if re.search(r'\b(half|halves|dozen)\b|1/2',portion['modifier']):continue
                proposal=dict(p,portion_id=portion['id'],status='declared_default',structural_validation='passed')
                suffix=' halves' if re.search(r'\b(half|halves)\b',l['food_text']) else ' dozen' if re.search(r'\bdozen\b',l['food_text']) else ''
                substitute=dict(l,food_text=food['description']+suffix);result=source_convert(substitute,proposal,food)
                if result['status']=='reference_nutrition_estimate_available':grams=Fraction(result['grams_rational']);extra.append('Source USDA household-count portion used.');break
            if grams is None:return None
            kind='source_count_portion'
        if l['unit'] is None and not re.search(r'\b(egg|eggs|onion|onions|potato|potatoes|tomato|tomatoes|carrot|carrots|banana|bananas|apple|apples|clove|cloves|chicken|breast|breasts|thigh|thighs|drumstick|fillet|can|cans|carton|package|packet|box|bag|container|lemon|lime|orange|pepper|avocado|zucchini|cauliflower|cabbage|head|stalk|slice|piece|pear|peach|squash)\b',l['food_text'],re.I):return None
        if kind!='source_count_portion':
            if l['unit'] in {'package','packet'} and re.search(r'\btaco\b',l['food_text'],re.I):weight=Fraction('28.349523125');extra.append('Project standard taco-seasoning packet: one ounce; not an assertion about the original package.')
            grams=qty*weight
    else:return None
    if grams<=0 or grams>100000:return None
    profile=nutrient_profile(food)
    result=dict(status='reference_nutrition_estimate_available',fdc_id=food['fdcId'],reference_description=food['description'],reference_url=f"https://fdc.nal.usda.gov/food-details/{food['fdcId']}/nutrients",reference_food_category=food.get('foodCategory',{}).get('description'),grams_rational=str(grams),grams_estimate=decimal_text(grams),reference_nutrients=profile,nutrition_estimate={k:decimal_text(grams*Fraction(v)/100) for k,v in profile['per_100g'].items()},basis='explicit_project_food_and_weight_estimate',weight_is_estimate=True,food_profile_is_reference_estimate=True,assumptions=p['assumptions']+extra,model_case_id=p['case_id'],model_status='local_project_estimate',project_rule_version=p['project_rule_version'],source_author_facts_replaced=False,independently_reviewed=False)
    return l,result
