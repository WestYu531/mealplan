"""Bounded English recipe-condition compiler and evidence-based candidate check.

Only named supported concepts are checked; unrecognized wording remains visible.
Pantry inventory is a preference and is never converted into required ingredients.
"""
import re
from .source_quality import normal, contains, assess, excluded_source_terms, source_fields

VERSION = 'recipe-conditions-3'
FOODS = {
 'chicken': ['chicken'], 'beef': ['beef','hamburger','ground chuck'], 'pork': ['pork'],
 'lamb': ['lamb'], 'duck': ['duck'], 'salmon': ['salmon'], 'cod': ['cod'],
 'tuna': ['tuna'], 'shrimp': ['shrimp','prawn'], 'tofu': ['tofu'],
 'egg': ['egg'], 'lentil': ['lentil'], 'chickpea': ['chickpea','garbanzo'],
 'bean': ['bean'], 'pea': ['pea'], 'rice': ['rice'],
 'pasta': ['pasta','spaghetti','macaroni','penne','fettuccine','linguine','farfalle','rotini','orzo','noodle'],
 'potato': ['potato'], 'carrot': ['carrot'], 'broccoli': ['broccoli'],
 'spinach': ['spinach'], 'mushroom': ['mushroom'], 'tomato': ['tomato'],
 'onion': ['onion','shallot'], 'garlic': ['garlic'], 'cabbage': ['cabbage'],
 'eggplant': ['eggplant','aubergine'], 'zucchini': ['zucchini','courgette'],
 'bell pepper': ['bell pepper','green pepper','red pepper','yellow pepper','sweet pepper','peppers'],
 'brussels sprout': ['brussels sprout'], 'asparagus': ['asparagus'],
 'cucumber': ['cucumber'], 'avocado': ['avocado'], 'barley': ['barley'], 'quinoa': ['quinoa'],
 'apple': ['apple'], 'lemon': ['lemon'], 'lime': ['lime'], 'orange': ['orange'],
 'olive': ['olive'], 'caper': ['caper'], 'almond': ['almond'], 'walnut': ['walnut'],
 'peanut': ['peanut'], 'mustard': ['mustard'], 'honey': ['honey'],
 'yogurt': ['yogurt','yoghurt'], 'cream': ['cream','half and half'], 'milk': ['milk'],
 'cheese': ['cheese','feta','parmesan','mozzarella','cheddar','ricotta'],
 'feta': ['feta'], 'parmesan': ['parmesan'], 'mozzarella': ['mozzarella'],
 'soy sauce': ['soy sauce','tamari'], 'balsamic': ['balsamic'],
 'rosemary': ['rosemary'], 'dill': ['dill'], 'basil': ['basil'], 'bacon': ['bacon'],
 'sausage': ['sausage'], 'ham': ['ham'], 'breadcrumb': ['breadcrumb','bread crumb','panko'],
}
# Shared everyday pantry concepts include seasonings and fats: they may be
# minor nutritionally, but an explicitly requested flavor is still a condition.
# These are text identities, never inferred nutrition-profile substitutions.
FOODS.update({name:[name] for name in [
 'butter','celery','corn','cauliflower','lettuce','kale','cheddar','brie','ricotta',
 'cinnamon','mint','oregano','thyme','parsley','cilantro','cumin','paprika','ginger',
 'turmeric','nutmeg','cayenne','sugar','flour','cornstarch','banana','pear','peach',
 'walnut','cashew','sesame','peanut butter','sour cream','olive oil','dijon',
]})
SPECS = {
 'breast': ['breast'], 'thigh': ['thigh'], 'chop': ['chop'],
 'tenderloin': ['tenderloin','pork fillet'], 'ground': ['ground','minced','hamburger'],
 'brown rice': ['brown rice'], 'white bean': ['white bean','cannellini','navy bean','great northern bean'],
 'black bean': ['black bean'], 'kidney bean': ['kidney bean'],
 'green bean': ['green bean','string bean','french bean'], 'sweet potato': ['sweet potato','yam'],
 'strip': ['strip'],
 'cannellini': ['cannellini'], 'navy bean': ['navy bean'],
}
METHODS = {
 'baked': ['baked','bake','baking'], 'roasted': ['roasted','roast','roasting'],
 'grilled': ['grilled','grill','grilling'], 'steamed': ['steamed','steam','steaming'],
 'stir fried': ['stir fried','stir fry','stir frying'], 'poached': ['poached','poach','poaching'],
 'broiled': ['broiled','broil','broiling'],
}
FORMATS = {
 'soup': ['soup'], 'stew': ['stew'],
 'salad': ['salad'], 'omelet': ['omelet','omelette'], 'meatball': ['meatball'],
 'chili': ['chili','chilli'], 'stuffed': ['stuff','stuffed','fill','filled'],
}

def any_alias(text, aliases):
    return any(contains(text, a) for a in aliases)

def compile_conditions(request):
    query = request.get('query','')
    excluded = list(request.get('excluded', []))
    def negative(m):
        excluded.extend(x.strip() for x in re.split(r',|\band\b', m.group(1)) if x.strip())
        return ' '
    query = re.sub(r'\b(?:without|excluding|avoid|no)\s+([a-z][a-z ,\-]*?)(?=[.!?;]|$)', negative, query, flags=re.I)
    # An OR between requested concepts must not silently become an AND.
    ambiguous = bool(re.search(r'\b(?:or|either|instead of|rather than)\b',query,re.I))
    preference_only = bool(re.search(r'\b(?:i have|i found|prefer|ideally|optional|if possible)\b', query,re.I))
    foods = [k for k,a in FOODS.items() if any_alias(query,a)]
    if contains(query,'olive oil') and not re.search(r'\bolives\b',query,re.I):
        foods=[k for k in foods if k!='olive']
    if contains(query,'egg noodle') and not any_alias(query,['omelet','omelette']):
        foods=[k for k in foods if k!='egg']
    specs = [k for k,a in SPECS.items() if any_alias(query,a)]
    methods = [k for k,a in METHODS.items() if any_alias(query,a)]
    formats = [k for k,a in FORMATS.items() if any_alias(query,a)]
    # Parsley-like free text is not claimed to have been exhaustively understood.
    return dict(version=VERSION, foods=foods if not preference_only else [],
        specs=specs if not preference_only else [], methods=methods if not preference_only else [],
        formats=formats if not preference_only else [], required=request.get('required',[])[:],
        excluded=list(dict.fromkeys(excluded)), needs_clarification=ambiguous,
        scope='Supported source-text concepts only; not exhaustive language understanding or allergy certification.')

def food_evidence(ingredients, title, key, aliases):
    # Broth, oil and flavoring must not stand in for their named whole foods.
    for line in ingredients:
        t = normal(line)
        if not any_alias(t, aliases):
            continue
        if key in {'chicken','beef','pork','lamb','duck','salmon','cod','tuna','shrimp'} and re.search(r'\b(?:broth|stock|bouillon|flavor|flavour)\b',t):
            continue
        if key == 'olive' and contains(t,'olive oil'):
            continue
        if key == 'egg' and any_alias(t,['egg noodle','eggplant']):
            continue
        if key == 'pea' and any_alias(t,['chickpea','split pea']):
            continue
        if key == 'apple' and any_alias(t,['apple cider vinegar','apple cider']):
            continue
        if key == 'cream' and contains(t,'cream of'):
            continue
        if key == 'mushroom' and contains(t,'cream of mushroom soup'):
            continue
        if key == 'pasta' and contains(t,'chow mein') and any_alias(t,['can','canned','crunchy']):
            continue
        if contains(t,'optional'):
            continue
        return True
    return False

def check_candidate(recipe, contract):
    title, ingredients, steps = source_fields(recipe)
    source = ' '.join([title,*ingredients]);method=' '.join(steps)
    missing=[]
    for key in contract['foods']:
        if not food_evidence(ingredients,title,key,FOODS[key]):missing.append('food:'+key)
    for key in contract['specs']:
        if not any_alias(source,SPECS[key]):missing.append('spec:'+key)
    for key in contract['methods']:
        action=re.sub(r'\b(?:roasting|baking|frying|steaming)\s+(?:pan|dish|tray|rack|tin|basket)\b','container',method,flags=re.I)
        if not any_alias(action,METHODS[key]):missing.append('method:'+key)
    for key in contract['formats']:
        if not any_alias(title+' '+method,FORMATS[key]):missing.append('format:'+key)
    for term in contract['required']:
        key=normal(term)
        present=food_evidence(ingredients,title,key,FOODS[key]) if key in FOODS else any(contains(line,term) for line in ingredients)
        if not present:missing.append('required:'+term)
    excluded=excluded_source_terms(recipe,contract['excluded'])
    quality=assess(recipe)
    return dict(compatible=not missing and not excluded and not quality['flags'],
        missing=missing,excluded_evidence=excluded,quality=quality)

def compatible_candidates(recipes,request):
    contract=compile_conditions(request)
    if contract['needs_clarification']:
        raise ValueError('Choose one ingredient/dish alternative for this search; OR conditions need confirmation and were not changed into AND.')
    checked=[(r,check_candidate(r,contract)) for r in recipes]
    # Preserve underlying method order among compatible candidates. Structured
    # filtering is an additional stage, not a renamed BM25/vector algorithm.
    accepted=[r['id'] for r,c in checked if c['compatible']]
    return accepted,dict(contract=contract,examined=len(checked),accepted=len(accepted),
        rejected=len(checked)-len(accepted),rejection_counts={kind:sum(bool(c[kind]) for _,c in checked) for kind in ['missing','excluded_evidence']},
        quality_rejected=sum(bool(c['quality']['flags']) for _,c in checked))
