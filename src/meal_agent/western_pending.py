"""Pending single-day actions; no guesses or persistence side effects."""
import copy

from .quantified import (compose_meal, make_plan, replace_quantified,
                         validate_plan, with_inventory_feedback)


def queue_swap(slots, intent, quantity):
    queued = slots.setdefault('queued_swap', {'day': slots.get('replace_day'), 'groups': slots.get('replacement_groups', [])[:], 'ingredients': slots.get('replacement_ingredients', [])[:]})
    if intent['replace_day'] is not None:
        queued['day'] = intent['replace_day']
    if quantity['replacement_groups']:
        queued['groups'] = quantity['replacement_groups'][:]
    if quantity['replacement_ingredients']:
        queued['ingredients'] = quantity['replacement_ingredients'][:]
    slots['action'] = 'plan'
    # These conditions now live in the queued action, not whole-menu filters.
    quantity['replacement_groups'] = []
    quantity['replacement_ingredients'] = []
    return queued


def swap_questions(slots, catalog, resolve):
    queued = slots.get('queued_swap')
    if not queued:
        return []
    questions = []
    day = queued['day']
    if type(day) is not int or not slots['days'] or not 1 <= day <= slots['days']:
        questions.append('Which existing lunch day should I replace? The pending swap conditions are retained.')
    for name in queued['ingredients']:
        _, question = resolve(name, catalog, slots)
        if question:
            questions.append('For the pending replacement: ' + question)
    return questions


def retain_current_mains(previous, request, catalog):
    """Recalculate the existing mains when they still satisfy all edited rules.

    If keeping them is impossible, the caller may replan. Inventory changes alone
    should not change unrelated dishes merely to optimize a different shopping list.
    """
    if not previous or len(previous['meals']) != request['days']:
        return None
    recipes = {r['id']: r for r in catalog['recipes']}
    try:
        meals = [{**compose_meal(recipes[m['recipe_id']], m['portion_factor'], catalog, request), 'day': m['day']}
                 for m in previous['meals']]
        result = make_plan(meals, request, catalog)
        result['history'] = copy.deepcopy(previous.get('history', []))
        validate_plan(result, catalog)
        return with_inventory_feedback(result, catalog)
    except (ValueError, KeyError, TypeError):
        return None


def apply_queued_swap(plan, slots, catalog, resolve):
    queued = slots['queued_swap']
    required = [resolve(name, catalog, slots)[0] for name in queued['ingredients']]
    return replace_quantified(catalog, plan, queued['day'],
                              protein_groups=queued['groups'], required_ingredients=required)
