"""Deterministic source checks. A rule pass is not human/kitchen certification.

Original payloads are never rewritten. Versioned flags are derived at runtime and
can be rebuilt across the frozen dataset without model calls.
"""
import re
from functools import lru_cache

VERSION = 'source-quality-3'
HISTORICAL_POLICIES={'source-quality-1','source-quality-2'}

def normal(text):
    return re.sub(r'[^a-z0-9]+', ' ', str(text).casefold()).strip()

@lru_cache(maxsize=2048)
def pattern(term):
    words = normal(term).split()
    # Explicit phrase boundaries avoid rice in licorice / ham in champagne.
    return re.compile(r'\b' + r'\s+'.join(re.escape(w) + (r'(?:s|es)?' if not w.endswith('s') else '') for w in words) + r'\b')

def contains(text, term):
    return bool(pattern(term).search(normal(text)))

# Only material food families: omitted salt/herbs/water do not reject a source.
# Aliases are same-family text checks, never nutrient or weight conversions.
MATERIAL = {
    'bacon': ['bacon'], 'sausage': ['sausage'], 'ham': ['ham'],
    'beef': ['beef', 'hamburger', 'ground chuck'], 'pork': ['pork'],
    'chicken': ['chicken'], 'lamb': ['lamb'], 'duck': ['duck'],
    'salmon': ['salmon'], 'cod': ['cod'], 'tuna': ['tuna'], 'shrimp': ['shrimp', 'prawn'],
    'egg': ['egg'], 'tofu': ['tofu'], 'rice': ['rice'], 'pasta': ['pasta', 'noodle', 'spaghetti', 'macaroni', 'penne', 'fettuccine', 'linguine', 'lasagna', 'orzo'],
    'butter': ['butter', 'margarine'], 'oil': ['oil', 'shortening'],
    'cream': ['cream', 'half and half'], 'milk': ['milk'],
    'cheese': ['cheese', 'parmesan', 'mozzarella', 'feta', 'cheddar', 'ricotta'],
}
HEAT = re.compile(r'\b(?:bak(?:e|es|ed|ing)|roast\w*|cook\w*|fry|fries|fried|frying|grill\w*|broil\w*|simmer\w*|boil\w*|microwave\w*|saute\w*|steam\w*|poach\w*|sear\w*)\b')
ACTION = re.compile(r'\b(?:mix\w*|combin\w*|toss\w*|blend\w*|stir\w*|whisk\w*|arrang\w*|spread\w*|layer\w*|serv\w*|chill\w*|drain\w*|pour\w*|add\w*|fold\w*|mash\w*|puree\w*|stuff\w*)\b')

def source_fields(recipe):
    ingredients = recipe.get('original_ingredients')
    if ingredients is None:
        ingredients = [x['original'] for x in recipe.get('source_ingredient_evidence', []) if x.get('role') != 'metadata']
    if not ingredients:  # Small authored fixtures/catalogs have no original source layer.
        ingredients = list(recipe.get('ingredients', {}))
    return recipe.get('title', ''), ingredients, recipe.get('steps', recipe.get('instructions', []))

def assess(recipe):
    title, ingredients, steps = source_fields(recipe)
    ingredient_text = normal(' '.join(ingredients))
    method = normal(' '.join(re.sub(r'https?://\S+', '', str(s)) for s in steps))
    # A baking dish / roasting pan is equipment, not an instruction to cook.
    action_text = re.sub(r'\b(?:baking|roasting|frying|steaming)\s+(?:dish|pan|tray|rack|basket|tin)\b','container',method)
    flags = []
    if len(method.split()) < 6 or not (ACTION.search(method) or HEAT.search(method)):
        flags.append('missing_substantive_method')
    unlisted = []
    for food, aliases in MATERIAL.items():
        if any(contains(method, a) for a in aliases) and not any(contains(ingredient_text, a) for a in aliases):
            # A pan coating spray is not evidence that the source uses cooking oil.
            unlisted.append(food)
    if unlisted:
        flags.append('material_food_in_method_not_ingredients')
    # Reject clear raw-meat assembly-only sources; method adequacy is heuristic.
    raw_meat = any(contains(ingredient_text, t) for t in ['chicken', 'pork', 'beef', 'lamb', 'duck'])
    meat_lines=[normal(line) for line in ingredients if any(contains(line,t) for t in ['chicken','pork','beef','lamb','duck']) and not re.search(r'\b(?:broth|stock|bouillon)\b',normal(line))]
    prepared = bool(meat_lines) and all(any(contains(line,t) for t in ['cooked','rotisserie','canned','leftover','smoked']) for line in meat_lines)
    if raw_meat and meat_lines and not prepared and not HEAT.search(action_text):
        flags.append('meat_method_has_no_cooking_action')
    # Heating the vegetables does not establish that listed meat was ever used.
    # Generic "all/remaining ingredients" instructions are retained; explicit
    # first-N references are checked against the original ingredient ordering.
    all_inputs=bool(re.search(r'\b(?:all|remaining|rest of the)\s+ingredients\b',method))
    first_n=[int(x) for x in re.findall(r'\bfirst\s+(\d+)\s+ingredients\b',method)]
    cut_terms={'chicken':['breast','thigh','drumstick','wing','bird'],'duck':['breast','leg','bird'],
               'beef':['steak','meat','patty','patties'],'pork':['chop','tenderloin','meat'],
               'lamb':['leg','chop','shank','meat']}
    unused=[]
    for species, cuts in cut_terms.items():
        positions=[i for i,line in enumerate(ingredients) if contains(line,species)
                   and not re.search(r'\b(?:broth|stock|bouillon|soup|flavor|flavour)\b',normal(line))
                   and not contains(line,species+' egg') and not contains(line,species+' fat')]
        if not positions:continue
        mentioned=contains(method,species) or any(contains(method,cut) for cut in cuts)
        covered_by_number=any(max(positions)<n for n in first_n)
        named_other=any(contains(method,t) for t in ['rice','pasta','potato','cabbage','carrot','onion','tomato','broccoli','spinach','egg','cheese','mushroom'])
        if not mentioned and named_other and not all_inputs and not covered_by_number:unused.append(species)
    if unused:flags.append('listed_main_food_absent_from_method')
    if any(contains(title,t) for t in ['omelet','omelette']) and contains(ingredient_text,'egg') and not contains(method,'egg'):
        flags.append('egg_dish_missing_egg_preparation')
    raw_eggs=any(contains(line,'egg') and not any(contains(line,t) for t in ['cooked','boiled','hard boiled','noodle']) for line in ingredients)
    oven_dish=any(contains(title,t) for t in ['casserole','quiche','souffle','lasagna','meatloaf'])
    if raw_eggs and oven_dish and not re.search(r'\b(?:bak(?:e|es|ed|ing)|roast\w*|microwave\w*)\b',action_text):
        flags.append('egg_oven_dish_missing_final_cook')
    if steps and (str(steps[-1]).strip().endswith(':') or normal(steps[-1]) in {'add topping','topping','filling','sauce'}):
        flags.append('unfinished_instruction_heading')
    if not ingredients:
        flags.append('missing_ingredients')
    return {'version': VERSION, 'flags': sorted(set(flags)), 'unlisted_material_foods': unlisted,'unused_main_foods':unused,
            'automatic_planning_eligible': not flags, 'certified': False}

def excluded_source_terms(recipe, terms):
    title, ingredients, steps = source_fields(recipe)
    text = ' '.join([title, *ingredients, *steps])
    return [term for term in terms if contains(text, term)]

def excluded_food_evidence(recipe, excluded, foods):
    """Conservative major-food source check in addition to exact nutrition IDs.

    No broad allergen certificate. Cut-specific exclusions stay cut-specific;
    species-wide exclusion remains a separate explicit user choice.
    """
    terms = []
    for key in excluded:
        food = foods[key]
        label = normal(food.get('source_description', food['label']))
        primary = next((f for f, aliases in MATERIAL.items() if any(contains(label, a) for a in aliases)), None)
        if not primary:
            terms.append(normal(key.replace('_', ' ')))
        elif primary in {'chicken', 'beef', 'pork', 'lamb', 'duck'}:
            cut = next((c for c in ['breast', 'thigh', 'tenderloin', 'ground'] if contains(label, c) or contains(key.replace('_', ' '), c)), None)
            if cut:
                title, ingredients, steps = source_fields(recipe)
                lines = [title, *ingredients, *steps]
                if any(any(contains(line, a) for a in MATERIAL[primary]) and contains(line, cut) for line in lines):
                    terms.append(primary)
                # A method-only species mention cannot establish the cut. Such
                # omitted material is already blocked by the quality gate.
            else:
                terms.extend(MATERIAL[primary])
        else:
            terms.extend(MATERIAL[primary])
    return excluded_source_terms(recipe, terms)

def planning_source_check(recipe, request, catalog):
    if recipe.get('source_dataset') != 'mealplan-100k-v1':
        return True  # Existing separately authored catalog retains its own checks.
    return (assess(recipe)['automatic_planning_eligible']
            and not excluded_food_evidence(recipe, request.get('excluded', []), catalog['foods']))
