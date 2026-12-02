"""Explicit discovery-state edits and exact cached-source answers; no model inference."""
import copy
import re

from .workspace_routing import query_draft


def food_names(text):
    values = [x.strip(' ,.!?') for x in re.split(r',|;|\band\b|[，；、\n]', text, flags=re.I) if x.strip(' ,.!?')]
    if (not values or len(values) > 20 or any(len(x) > 100 or re.search(r'\d|[?!:]|\b(?:minutes?|grams?|kilograms?|without|avoid|exclude|under|only)\b', x, re.I) for x in values)):
        raise ValueError('List ingredient names only; use the measured planner for amounts and units.')
    return list(dict.fromkeys(values))


def remove_names(existing, removed):
    keys = {x.casefold().strip() for x in removed}
    return [x for x in existing if x.casefold().strip() not in keys]


def _search(request, message=None, ownership=None):
    return {'action': 'search', 'request': request, 'message': message, 'ownership_confirmed': ownership}


def source_reply(text, response, selected=None):
    lower = text.casefold()
    rows = (response or {}).get('results', [])
    freeze = bool(re.search(r'\b(?:freeze|freezer|refrigerate|store|meal prep|safe to eat)\b|冷冻|冷藏|保存', lower))
    nutrition = bool(re.search(r'\b(?:protein|calories|nutrition|kcal|macros?)\b|营养|蛋白|热量', lower))
    how = bool(re.search(r'\b(?:how|show|explain|read)\b.*\b(?:cook|make|steps?|method|instructions?)\b|怎么做|做法', lower))
    if not (freeze or nutrition or how): return None
    # Explicit new searches/requests must not be answered as an unrelated read-only question.
    if re.match(r'^(?:find|search|recommend|i want|set|change|add|avoid|exclude)\b', lower): return None
    if (freeze or nutrition) and not re.match(r'^(?:can|could|how|what|does|do|is|are|show|tell)\b', lower): return None
    if freeze:
        return {'action': 'answer', 'message': 'These source recipes have no reviewed meal-prep or storage qualification. I cannot confirm freezing or a safe storage period from search results. Use Five-day meal prep for its separately reviewed recipes and confirmed handling conditions.', 'selected_recipe_id': selected}
    if nutrition:
        return {'action': 'answer', 'message': 'Nutrition and ingredient quantities for these source recipes are unverified. I cannot calculate protein or calories from them. Use a measured lunch plan with confirmed food profiles and weights for ingredient-based estimates.', 'selected_recipe_id': selected}
    if not rows:
        return {'action': 'clarify', 'message': 'Run a successful recipe search first, then choose a result number.'}
    matches = re.findall(r'\b([1-5]|first|second|third|fourth|fifth)\b', lower)
    numbers = {'first': 1, 'second': 2, 'third': 3, 'fourth': 4, 'fifth': 5}
    requested = {numbers.get(m, int(m) if m.isdigit() else None) for m in matches}
    if len(requested) > 1:
        return {'action': 'clarify', 'message': 'Choose one result number for its source cooking steps.'}
    if requested:
        index = requested.pop() - 1
        if index >= len(rows): return {'action': 'clarify', 'message': 'Choose a result number shown in the current results.'}
        row = rows[index]
    else:
        row = next((r for r in rows if r['recipe_id'] == selected), None)
        if row is None: return {'action': 'clarify', 'message': 'Which recipe do you mean? Choose a result number, for example: Show the steps for the second recipe.'}
    steps = '\n'.join(f'{i}. {step}' for i, step in enumerate(row['instructions'], 1))
    return {'action': 'answer', 'selected_recipe_id': row['recipe_id'],
        'message': 'From the last successful search: ' + row['title'] + '\n\n' + steps +
            '\n\nOriginal source: ' + row['source_url'] + '\n\nThese are source instructions; ingredient quantities and actual cooking time are not verified.'}


def apply_search_turn(text, previous=None, response=None, selected=None):
    """Return a proposed operation; inputs remain unchanged until search succeeds."""
    if not isinstance(text, str) or not text.strip() or len(text) > 4000: raise ValueError('Enter a recipe question of 1–4000 characters.')
    original = text.strip()
    lower = original.casefold().strip(' .!?')
    if re.fullmatch(r'(?:please )?(?:go |take me )?back to (?:my |the )?(?:meal )?plan(?:ner)?|return to (?:my |the )?(?:meal )?planner', lower):
        return {'action': 'planner', 'message': 'Returning to your existing meal planner; search conditions are retained.'}
    if re.fullmatch(r'(?:open|go to) (?:five[ -]day )?meal prep', lower):
        return {'action': 'prep', 'message': 'Opening the separate five-day preparation workspace; no source recipe is promoted.'}
    if re.fullmatch(r'(?:use|put|add) (?:these|this) (?:in|to) (?:a |my )?(?:meal )?plan', lower):
        return {'action': 'clarify', 'message': 'To start a measured plan, list your own pantry names below the search question and use Start measured plan with my pantry. Search-result ingredients are not assumed to be foods you own.'}
    cached = source_reply(original, response, selected)
    if cached: return cached
    request = copy.deepcopy(previous) if previous else {'query': '', 'ingredients': [], 'required': [], 'excluded': [],
        'max_minutes': None, 'category': None, 'lunch_only': True, 'method': 'bm25', 'limit': 5}
    has_query = bool(request.get('query') or request.get('ingredients'))
    if re.fullmatch(r'(?:please )?(?:remove|clear|drop) (?:the )?(?:time limit|time cap)|(?:no|without a) time limit', lower):
        if not has_query: return {'action': 'clarify', 'message': 'What dish or ingredient would you like to search for?'}
        request['max_minutes'] = None
        return _search(request, 'The reported-time limit was removed; other conditions are retained.')
    if re.fullmatch(r'(?:please )?(?:clear|remove|reset) all (?:search )?(?:filters|conditions)', lower):
        if not has_query: return {'action': 'clarify', 'message': 'Start with a recipe question first.'}
        request.update(required=[], excluded=[], max_minutes=None, category=None, lunch_only=False)
        return _search(request, 'All search filters were cleared, including lunch-only scope. Your pantry names are retained.')
    if re.search(r'\b(?:forget|clear|remove|reset) (?:the |my )?(?:limits|restrictions|filters)\b', lower):
        return {'action': 'clarify', 'message': 'Which condition should change? Say Remove the time limit, Allow <exact excluded name> again, or Clear all search filters. Nothing has been cleared.'}
    allow = re.fullmatch(r'(?:please )?(?:allow|include) (.+?) again', original, re.I)
    if allow:
        values = food_names(allow.group(1))
        revised = remove_names(request.get('excluded', []), values)
        if len(revised) == len(request.get('excluded', [])):
            return {'action': 'clarify', 'message': 'That exact name is not in the exclusion list. Use the displayed name; no exclusion was removed.'}
        if not has_query: return {'action': 'clarify', 'message': 'Add a recipe question before searching.'}
        request['excluded'] = revised
        return _search(request, 'The named exclusion was removed; other conditions are retained.')
    # Separate explicit forms so grammar does not merge a preference with ownership.
    if lower.startswith(('i also have ', 'i also found ', 'i have ', 'i found ')):
        value = re.sub(r'^i (?:also )?(?:have|found)\s+', '', original, flags=re.I)
        old_pantry = request.get('ingredients', [])
        request['ingredients'] = list(dict.fromkeys([*old_pantry, *food_names(value)]))
        if len(request['ingredients']) > 20: raise ValueError('Use at most 20 pantry names.')
        if not request.get('query') or request['query'] == ', '.join(old_pantry):
            request['query'] = ', '.join(request['ingredients'])
        return _search(request, 'Your pantry names were added; earlier filters are retained. Pantry names rank results only in Pantry ingredient matching; other methods search the displayed dish question.', ownership=True)
    set_pantry = re.fullmatch(r'(?:my pantry is|my ingredients are|replace my pantry with)\s+(.+)', original, re.I)
    if set_pantry:
        request['ingredients'] = food_names(set_pantry.group(1))
        # Do not drop required/excluded food rules merely because the pantry changed.
        request['query'] = ', '.join(request['ingredients'])
        return _search(request, 'Pantry names were replaced; required and excluded ingredient rules are retained.', ownership=True)
    if re.fullmatch(r'(?:please )?(?:search again|try again|show more)', lower):
        if not has_query: return {'action': 'clarify', 'message': 'What would you like to search for?'}
        if lower.endswith('show more'):
            return {'action': 'clarify', 'message': 'The current search shows up to five ideas. Refine the dish or change the visible search conditions for a different result set.'}
        return _search(request)
    draft_input = re.sub(r'^(?:also\s+|make it\s+|same (?:but|except)\s+|please\s+)', '', original, flags=re.I)
    try:
        draft = query_draft(draft_input)
    except ValueError as exc:
        # A pure constraint edit legitimately has no remaining dish words.
        if str(exc).startswith('What ingredients or dish'):
            draft = query_draft('__keep_existing_recipe_query__ ' + draft_input)
            draft['query'] = ''
        else: raise
    content = re.sub(r'\b(?:also|make|it|same|but|except|please)\b', '', draft.get('query', ''), flags=re.I).strip(' ,.!?')
    if content == '__keep_existing_recipe_query__': content = ''
    if content:
        content = re.sub(r'^(?:actually\s+)', '', content, flags=re.I)
        content = re.sub(r'\s+instead$', '', content, flags=re.I)
        if request.get('method') == 'ingredients' and previous:
            return {'action': 'clarify', 'message': 'Pantry matching ranks the listed pantry names. Update My pantry is ... or choose keyword/semantic matching for a new dish question; the pantry was not silently replaced.'}
        request['query'] = content
    elif not has_query:
        return {'action': 'clarify', 'message': 'What dish or ingredient should these conditions apply to?'}
    if 'max_minutes' in draft: request['max_minutes'] = draft['max_minutes']
    if 'excluded' in draft:
        request['excluded'] = list(dict.fromkeys([*request.get('excluded', []), *draft['excluded']]))
    return _search(request)
