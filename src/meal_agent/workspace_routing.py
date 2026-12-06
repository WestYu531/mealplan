"""Conservative explicit workspace routing and read-only saved-plan answers."""
import re
from decimal import Decimal

from .intent import empty_intent, empty_quantity
from .quantified import number, text_number, grams


def route_request(text):
    text = text.strip()
    lower = text.casefold()
    from .meal_preferences import vague_style
    if vague_style(text): return 'preference_help'
    prefix = re.sub(r'^(?:please\s+|can you\s+|could you\s+)', '', lower)
    search = bool(re.match(r'(?:find|search(?: for)?|look for|recommend|show me)\b.*\brecipes?\b', prefix)
        or re.fullmatch(r'(?:recommend|suggest|show me|give me)\s+(?:some |a few )?.+?\s+(?:dishes|meals|lunch ideas)', prefix.rstrip('.!?'))
        or re.match(r'(?:what can i (?:cook|make) with|any (?:lunch |recipe )?ideas(?: for| with)?)\b', prefix)
        or re.match(r'(?:帮我|请)?(?:找|搜索|推荐).*(?:食谱|菜谱|几道.*菜)', text))
    if search and not re.search(r'\b(?:plan|schedule|swap|replace)\b|规划|安排|换菜', lower):
        return 'recipes'
    editing = bool(re.search(r'\b(?:set|change|update|replace|swap|add|remove|increase|decrease)\b|修改|设置|换|增加|减少', lower))
    editing = editing or bool(re.match(r'(?:please\s+)?(?:plan|schedule)\b', lower))
    prep = bool(re.search(r'\b(?:how|can|could)\b.*\b(?:prep|prepare|batch cook)\b|怎么.*备餐|如何.*备餐', lower))
    protein = bool(re.search(r'\b(?:how much|do i|does|am i|what)\b.*\b(?:protein|calories|nutrition)\b|蛋白质.*(?:够|多少)|(?:多少|达到).*蛋白', lower))
    if not editing and prep: return 'prep_help'
    if not editing and protein: return 'nutrition'
    return 'planner'


def nutrition_answer(state, text=''):
    plan = state.get('quantity_plan')
    if not plan:
        return 'There is no measured lunch plan yet. Create one to see ingredient-based nutrition estimates.'
    target = plan['request'].get('targets', {}).get('protein_g', {})
    values = [r for r in re.findall(r'(\d+(?:\.\d+)?)\s*g(?:rams?)?\s*(?:of\s+)?protein', text.casefold())]
    if len(values) == 1:
        target = {'min': values[0]}
    lines = ['Your current saved lunches (ingredient-input estimates):']
    for meal in plan['meals']:
        protein = number(meal['nutrition']['protein_g'])
        energy = number(meal['nutrition']['energy_kcal'])
        bounds = []
        if 'min' in target: bounds.append(protein >= number(target['min']))
        if 'max' in target: bounds.append(protein <= number(target['max']))
        comparison = (' · meets the protein bounds' if all(bounds) else ' · outside the protein bounds') if bounds else ''
        lines.append(f"Day {meal['day']}: {text_number(protein)} g protein · {text_number(energy)} kcal{comparison}.")
    if target:
        lines.append('Protein comparison per lunch: ' + ', '.join(k + ' ' + str(v) + ' g' for k, v in target.items()) + '. Your saved targets were not changed.')
    else:
        lines.append('No per-lunch protein bounds are saved. To set one, say for example: Set my minimum protein to 35 g per lunch.')
    lines.append('These estimates are based on declared ingredient inputs, not laboratory measurements of cooked food.')
    return '\n\n'.join(lines)


def local_answer(route, state, text):
    if route == 'preference_help':
        from .meal_preferences import vague_style
        if vague_style(text)=='budget':
            return ('Recipe prices are unavailable, so I cannot promise a cheaper menu. '
                    'Your plan is unchanged. Existing stock already has priority. '
                    'Would you like simpler recipes with fewer quantified ingredients instead? '
                    'Choose Prefer simpler recipes below; this is not a price guarantee.')
        return ('What would healthier mean for your lunches: a protein minimum, an energy maximum, '
                'or another supported nutrient bound? Tell me your own number and unit per lunch; '
                'I will not invent a target or claim medical benefits. Your plan is unchanged. '
                'For easier preparation, choose Prefer simpler recipes below.')
    if route == 'nutrition': return nutrition_answer(state, text)
    if route == 'prep_help':
        reply = ('For your current lunches, the cooking steps are available below. Exact batch timing is not verified. '
            'Five-day meal prep can build a separate workweek plan with preparation groups and storage instructions; '
            'opening it keeps your current menu. It does not automatically convert this menu into a tested Sunday schedule.')
        if re.search(r'protein|calories|蛋白|热量', text, re.I): reply += '\n\n' + nutrition_answer(state, text)
        return reply
    raise ValueError('Not a local read-only route.')


def inventory_form_needed(pending, catalog):
    if pending and pending.get('defer_measurement'): return False
    if not pending or not pending.get('items'): return False
    if type(pending.get('days')) is not int or not 1 <= pending['days'] <= 3: return True
    if not pending.get('inventory_confirmed') or pending.get('awaiting_inclusion') or pending.get('new_inventory_ids'): return True
    for item in pending['items']:
        key = item['ingredient']
        if (key not in catalog['foods'] or item.get('identity_question') or item.get('needs_total')
                or item.get('quantity') is None or item.get('unit') not in ['g', 'kg']
                or not item.get('basis_confirmed') or item.get('state') != catalog['foods'][key]['state']): return True
        try: grams(item['quantity'], item['unit'])
        except (ValueError, TypeError): return True
    return False


def query_draft(text):
    """Only explicit numeric times and simple exclusions; no inferred dietary certification."""
    if not isinstance(text, str) or not text.strip() or len(text) > 4000: raise ValueError('Enter a recipe question of 1–4000 characters.')
    lower = text.casefold()
    if re.search(r'\b(?:without|no|excluding|avoid)\s+(?:dairy|nuts|gluten)\b|\bno[ -]bake\b', lower):
        raise ValueError('Use explicit ingredient names in the exclusion field. Broad dietary labels and cooking-method guarantees cannot be verified by recipe search.')
    if re.search(r'\ballerg|\b(?:vegan|vegetarian|halal|kosher|kcal|calories|protein|fat|carbs?)\b|(?:dairy|gluten|nut)[ -]free|过敏|蛋白|热量|减脂|素食|无麸质', lower):
        raise ValueError('Recipe search cannot verify nutrient targets, dietary labels or allergy safety. Use explicit ingredient exclusions for source-text filtering; use the measured planner for supported nutrient targets.')
    matches = list(re.finditer(r'\b(?:under|within|less than|at most)\s+(\d+(?:\.\d+)?)\s*(?:minutes?|mins?)\b|(?:不超过|限时)?(\d+(?:\.\d+)?)\s*分钟(?:以内|内)', lower))
    updates = {}
    if matches:
        values = {float(m.group(1) or m.group(2)) for m in matches}
        if len(values) != 1 or min(values) <= 0: raise ValueError('Specify one positive reported-time limit.')
        updates['max_minutes'] = values.pop()
        for match in reversed(matches): text = text[:match.start()] + ' ' + text[match.end():]
    excluded = []
    for match in re.finditer(r'\b(?:without|excluding|avoid|no)\s+([a-z][a-z ,\-]*?)(?=[.!?;]|$)', text.casefold()):
        terms = [re.sub(r'^(?:any|some|the)\s+', '', x.strip()) for x in re.split(r',|\band\b', match.group(1)) if x.strip()]
        if len(terms) > 10: raise ValueError('Use the exclusion field for a long ingredient list.')
        excluded.extend(terms)
    if excluded:
        updates['excluded'] = list(dict.fromkeys(excluded))
        text = re.sub(r'\b(?:without|excluding|avoid|no)\s+[a-z][a-z ,\-]*?(?=[.!?;]|$)', '', text, flags=re.I)
    # Leave ambiguous constraints visible rather than treating them as fulfilled keywords.
    if re.search(r'\b(?:without|excluding|avoid|no|not|under|within|at least|at most|must)\b|don.t\s|free from|不吃|不要|必须|以内', text, re.I):
        raise ValueError('Use the ingredient and reported-time fields for these conditions, then search again.')
    updates['query'] = text.strip(' ,.!?')
    if not updates['query']: raise ValueError('What ingredients or dish would you like to search for?')
    return updates


def pantry_handoff(request, *, owned, accept_source_only_filters):
    if not owned: raise ValueError('Confirm these are your pantry ingredients before sending them to a measured plan.')
    names = request.get('ingredients', [])
    if not names or len(names) > 20: raise ValueError('List 1–20 pantry ingredient names first.')
    if (request.get('max_minutes') is not None or request.get('category')) and not accept_source_only_filters:
        raise ValueError('Measured planning cannot verify the source cooking-time/category filters. Explicitly choose to transfer ingredient conditions only.')
    if len(request.get('required', [])) > 20 or len(request.get('excluded', [])) > 20: raise ValueError('Use at most 20 required or excluded foods.')
    quantity = empty_quantity()
    quantity.update(inventory_mode='set', items=[{'ingredient': name, 'quantity': None, 'unit': None, 'state': None,
        'basis_confirmed': False, 'operation': 'set', 'replaces': None} for name in names],
        required_add=request.get('required', [])[:], excluded_add=request.get('excluded', [])[:])
    return {**empty_intent('plan'), 'planning_mode': 'quantified', 'ingredient_context': 'inventory', 'quantity': quantity}
