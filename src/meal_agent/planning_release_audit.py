"""Release screening across inherited and model-assisted references.

Checks do not alter sources, approve recipes, or infer nutrition.
"""
import hashlib
import re

REFERENCE_FIELDS = ('bulk_source_constrained_reference', 'package_food_estimate',
                    'nutrition_expansion_estimate', 'volume_mass_reference_estimate')
NON_MEAL = re.compile(r'\b(?:cookies?|cakes?|brownies?|muffins?|cupcakes?|fudge|candy|candies|cheesecakes?|frosting|icing|smoothies?|cocktails?|lemonade|punch|ice cream|zucchini bread|banana bread|dessert|gelatin|jello|jell-o)\b', re.I)
CONDIMENT_ONLY = re.compile(r'\b(?:sauce|dressing|marinade|seasoning|gravy|syrup|butter)\s*$', re.I)
MEAL_CONTEXT = re.compile(r'\b(?:chicken|beef|pork|lamb|fish|salmon|shrimp|steak|pasta|spaghetti|noodles?|meatballs?|casserole)\b', re.I)


def selected_reference(line):
    for field in REFERENCE_FIELDS:
        value = line.get(field, {})
        if value.get('status') == 'reference_nutrition_estimate_available':
            return value
    return line.get('count_standard_estimate') if line.get('nutrition_estimate_from_count') else None


def exact_composition_key(recipe):
    def text(value):
        return ' '.join(re.findall(r'[a-z0-9]+', value.casefold()))
    parts = [text(x) for x in recipe['ingredients_original']]
    steps = [text(x) for x in recipe['instructions_original']]
    return hashlib.sha256(('\n'.join(sorted(parts))+'\nMETHOD\n'+'\n'.join(steps)).encode()).hexdigest()


def blockers(recipe):
    reasons = set(); title = recipe['title']
    if NON_MEAL.search(title): reasons.add('dessert_or_beverage_title')
    if CONDIMENT_ONLY.search(title) and not re.search(r'\b(?:with|in|and)\b', title, re.I): reasons.add('standalone_condiment_title')
    if not recipe.get('source_url'): reasons.add('source_url_missing')
    steps = recipe.get('instructions_original', [])
    if not steps or not all(isinstance(x, str) and x.strip() for x in steps): reasons.add('instructions_missing')
    if len(re.findall(r'[a-z]+', ' '.join(steps).casefold())) < 5: reasons.add('instructions_too_short_for_evaluation')
    if re.search(r'\bturkey\b', ' '.join([title]+recipe['ingredients_original']), re.I): reasons.add('turkey_excluded')
    for line in recipe['normalized_ingredients']:
        ref = selected_reference(line)
        if not ref: continue
        source = line['food_text'].casefold(); desc = ref.get('reference_description', '').casefold()
        if line['kind'] == 'package_mass' and re.search(r'\bdrained\b', desc): reasons.add('package_total_mass_with_drained_solids_profile')
        if 'with added solution' in desc and not re.search(r'\b(?:solution|enhanced|brined)\b', source): reasons.add('unrequested_added_solution_reference')
        if re.search(r'\b(?:cooked|boiled|roasted|fried)\b', source) and re.search(r'\braw\b', desc): reasons.add('cooked_input_with_raw_reference')
        if re.search(r'\b(?:raw|uncooked)\b', source) and re.search(r'\b(?:cooked|boiled|roasted|fried)\b', desc): reasons.add('raw_input_with_cooked_reference')
    return sorted(reasons)
