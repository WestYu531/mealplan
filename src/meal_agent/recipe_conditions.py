"""Bounded English recipe-condition compiler and evidence-based candidate check.

Only named supported concepts are checked; unrecognized wording remains visible.
Pantry inventory is a preference and is never converted into required ingredients.
"""
import re
from collections import Counter
from .source_quality import normal, contains, pattern, assess, excluded_source_terms, source_fields

VERSION = 'recipe-conditions-5'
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
 'mayonnaise','maple syrup','coconut milk',
]})
FOODS['maple']=['maple syrup','maple']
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
 'curry': ['curry','curried'], 'casserole': ['casserole'],
 'risotto': ['risotto'], 'pilaf': ['pilaf','pilau'], 'sandwich': ['sandwich'],
 'burger': ['burger','hamburger'], 'taco': ['taco'], 'burrito': ['burrito'],
 'enchilada': ['enchilada'], 'quesadilla': ['quesadilla'], 'pizza': ['pizza'],
 'frittata': ['frittata'], 'dumpling': ['dumpling'],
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
    if 'ground' in specs and not re.search(r'\bground\s+(?:(?:lean|raw|fresh)\s+)*(?:beef|pork|lamb|chicken|duck|meat)\b|\b(?:beef|pork|lamb|chicken|duck)\s+(?:ground|minced)\b',query,re.I):
        specs.remove('ground')
    methods = [k for k,a in METHODS.items() if any_alias(query,a)]
    formats = [k for k,a in FORMATS.items() if any_alias(query,a)]
    retained_methods=[];retained_formats=[]
    if preference_only:
        explicit=re.search(r'\b(?:want|need|make|cook|find|recommend)\b(.*)$',query,re.I)
        if explicit:
            retained_methods=[k for k,a in METHODS.items() if any_alias(explicit.group(1),a)]
            retained_formats=[k for k,a in FORMATS.items() if any_alias(explicit.group(1),a)]
    spec_bindings={}
    for spec in specs:
        if spec not in {'breast','thigh','chop','tenderloin','ground','strip'}:continue
        pos=next((m.start() for alias in SPECS[spec] for m in re.finditer(r'\b'+re.escape(alias)+r'(?:s|es)?\b',query,re.I)),None)
        if pos is None:continue
        nearby=[]
        for key in foods:
            if key not in {'chicken','duck','beef','pork','lamb','salmon','cod','tuna','shrimp'}:continue
            for alias in FOODS[key]:
                for m in re.finditer(r'\b'+re.escape(alias)+r'\b',query,re.I):
                    distance=len(query[min(m.end(),pos):max(m.start(),pos)].split())
                    if distance<=3:nearby.append((distance,abs(m.start()-pos),key))
        if nearby:spec_bindings[spec]=min(nearby)[2]
    # Parsley-like free text is not claimed to have been exhaustively understood.
    return dict(version=VERSION, foods=foods if not preference_only else [],
        specs=specs if not preference_only else [], methods=methods if not preference_only else retained_methods,
        formats=formats if not preference_only else retained_formats, spec_bindings=spec_bindings if not preference_only else {}, required=request.get('required',[])[:],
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
        if key in {'chicken','beef','pork','lamb','duck','salmon','cod','tuna','shrimp'} and re.search(r'\b'+re.escape(key)+r'\s+(?:fat|eggs?|roe|soup)\b',t):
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
        if key == 'mushroom' and contains(t,'soup'):
            continue
        if key == 'pasta' and contains(t,'chow mein') and any_alias(t,['can','canned','crunchy']):
            continue
        if contains(t,'optional') or contains(t,'if desired') or contains(t,'if using'):
            continue
        if key in {'maple','maple syrup'} and any_alias(t,['extract','flavoring','flavouring']):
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
        binding=contract.get('spec_bindings',{}).get(key)
        # A strip of pepper is not evidence for a strip of beef. A same-line
        # source title/ingredient/method mention can bind the cut to its food.
        lines=[title,*ingredients,*re.split(r'[.;!\n]',method)]
        def bound_line(line):
            text=normal(line)
            spec_matches=[m for a in SPECS[key] for m in pattern(a).finditer(text)]
            food_matches=[(food,m) for food,aliases in FOODS.items() for a in aliases for m in pattern(a).finditer(text)]
            for spec_match in spec_matches:
                def gap(m):return max(0,spec_match.start()-m.end(),m.start()-spec_match.end())
                nearest=sorted((gap(m),-len(m.group()),food) for food,m in food_matches)
                if nearest and nearest[0][2]==binding:return True
            return False
        supported=(any(bound_line(line) for line in lines)
                   if binding else any_alias(source,SPECS[key]))
        if not supported:missing.append('spec:'+key)
    for key in contract['methods']:
        action=re.sub(r'\b(?:roasting|baking|frying|steaming)\s+(?:pan|dish|tray|rack|tin|basket)\b','container',method,flags=re.I)
        if not any_alias(action,METHODS[key]):missing.append('method:'+key)
    for key in contract['formats']:
        title_match=any_alias(title,FORMATS[key])
        other_titles=[f for f,a in FORMATS.items() if f!=key and any_alias(title,a)]
        format_method=re.sub(r'\b(?:curry|chili)\s+powder\b|\bcasserole\s+(?:dish|pan)\b','',method,flags=re.I)
        # A seasoning or container does not establish the final dish. A source
        # explicitly titled salad cannot satisfy curry just by adding powder.
        supported=title_match or not other_titles and any_alias(format_method,FORMATS[key])
        if key=='curry' and 'soup' not in contract['formats'] and any_alias(title,FORMATS['soup']):supported=False
        if not supported:missing.append('format:'+key)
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
    gaps=Counter(x for _,c in checked for x in c['missing'])
    alternatives=[]
    total=len(contract['foods'])+len(contract['specs'])+len(contract['methods'])+len(contract['formats'])+len(contract['required'])
    for r,c in checked:
        if not c['missing'] or c['excluded_evidence'] or c['quality']['flags'] or len(c['missing'])>2 or len(c['missing'])>=total:continue
        cost=sum(3 if x in {'food:'+k for k in ['chicken','beef','pork','lamb','duck','salmon','cod','tuna','shrimp','tofu']} else 1 for x in c['missing'])
        alternatives.append((cost,len(c['missing']),r['id'],dict(recipe_id=r['id'],title=r['title'],missing_conditions=c['missing'],requires_explicit_change=True,recipe_basis='Project adaptation' if r.get('source_dataset')=='mealplan-reviewed-formulations' else 'Source recipe')))
    alternatives=[r[-1] for r in sorted(alternatives,key=lambda r:r[:3])[:3]]
    return accepted,dict(contract=contract,examined=len(checked),accepted=len(accepted),
        rejected=len(checked)-len(accepted),rejection_counts={kind:sum(bool(c[kind]) for _,c in checked) for kind in ['missing','excluded_evidence']},
        quality_rejected=sum(bool(c['quality']['flags']) for _,c in checked),missing_condition_counts=dict(gaps),alternatives_requiring_change=alternatives)
