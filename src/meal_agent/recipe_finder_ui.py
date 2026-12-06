"""Recipe discovery chat over the full corpus, with a measured-plan capability boundary."""
import copy
import json
import re
import sqlite3
import uuid

import streamlit as st

from .discovery_service import capabilities, execute_search, DiscoveryUnavailable
from .workspace_routing import query_draft, pantry_handoff
from .discovery_conversation import apply_search_turn
from .source_links import browsable_url


LABELS = {'bm25': 'Keyword matching', 'ingredients': 'Pantry ingredient matching',
    'semantic': 'Semantic similarity', 'hybrid': 'Keyword + semantic'}


FORM_DEFAULTS = {'finder_query': '', 'finder_ingredients': '', 'finder_required': '', 'finder_excluded': '',
    'finder_minutes': None, 'finder_category': '', 'finder_lunch_only': True,
    'finder_method': 'bm25', 'finder_owned': False, 'finder_accept_scope': False}


def preserve_search_form():
    """Keep drafts when Streamlit removes widgets hidden by a task switch."""
    saved = st.session_state.setdefault('finder_form_values', {})
    for key in FORM_DEFAULTS:
        if key in st.session_state: saved[key] = copy.deepcopy(st.session_state[key])


def names(text):
    return list(dict.fromkeys(x.strip() for x in re.split(r'[,，;；、\n]+', text) if x.strip()))


def render_recipe_finder(root, *, embedded=False):
    if not embedded:  # Embedded under the top navigation, which already titles the page.
        st.header('Find recipes')
    st.caption('Get recipe ideas without weighing your food. Build a measured lunch plan when you need quantities and nutrition estimates.')
    try: available = capabilities(root)
    except (OSError, ValueError, sqlite3.Error, KeyError):
        available = {'available': False, 'methods': [], 'recipe_count': 0}
    if not available['available']:
        st.info('Recipe search is not ready on this installation. Your existing meal plans are still available. See the README for search-data setup.')
        return
    st.caption(f"{available['recipe_count']:,} indexed recipes · English source recipes · source links not individually checked")
    if 'finder_state' not in st.session_state:
        st.session_state['finder_state'] = {'messages': [], 'response': None, 'request': None, 'error': None}
    state = st.session_state['finder_state']
    incoming = st.session_state.pop('finder_pending_query', None)
    saved_form = st.session_state.get('finder_form_values', {})
    for key, default in FORM_DEFAULTS.items():
        if key not in st.session_state: st.session_state[key] = saved_form.get(key, default)
    if st.session_state['finder_method'] not in available['methods']:
        st.session_state['finder_method'] = available['methods'][0]
    auto = False
    for key, value in st.session_state.pop('finder_sync', {}).items():
        st.session_state[key] = value
    operation = None
    if incoming:
        try:
            operation = apply_search_turn(incoming, state.get('request'), state.get('response'), state.get('selected_recipe_id'))
            if operation['action'] in ('planner', 'prep'):
                st.session_state['next_workspace'] = '对话规划' if operation['action'] == 'planner' else '五天备餐'
                if embedded and operation['action'] == 'planner': st.session_state['next_planner_task'] = 'plan'
                st.rerun()
            if operation['action'] == 'search':
                candidate = operation['request']
                for field, widget in [('query', 'query'), ('ingredients', 'ingredients'), ('required', 'required'),
                        ('excluded', 'excluded'), ('max_minutes', 'minutes'), ('category', 'category'),
                        ('lunch_only', 'lunch_only'), ('method', 'method')]:
                    value = candidate[field]
                    if isinstance(value, list): value = ', '.join(value)
                    if field == 'category': value = value or ''
                    st.session_state['finder_' + widget] = value
                auto = True
            else:
                state['messages'] += [{'role': 'user', 'text': incoming}, {'role': 'assistant', 'text': operation['message']}]
                if operation['action'] == 'answer': state['selected_recipe_id'] = operation.get('selected_recipe_id')
        except ValueError as exc:
            state['error'] = str(exc)
            state['messages'] += [{'role': 'user', 'text': incoming}, {'role': 'assistant', 'text': str(exc)}]
    left, right = st.columns([1, 2], gap='large')
    with left:
        if st.button('New recipe search', key='finder_reset'):
            for key in list(st.session_state):
                if key.startswith('finder_'): st.session_state.pop(key, None)
            st.rerun()
        with st.form('finder_search_form'):
            query = st.text_area('What would you like to cook?', key='finder_query', max_chars=4000,
                placeholder='Chicken and broccoli, or a tomato and chickpea stew')
            pantry = st.text_input('My pantry ingredients (names only)', key='finder_ingredients',
                placeholder='chicken breast, broccoli')
            st.caption('Pantry ingredient matching ranks these names. Other methods search your dish question; pantry names remain available for plan handoff.')
            with st.expander('Search conditions'):
                required = st.text_input('Must contain these ingredient names', key='finder_required')
                excluded = st.text_input('Exclude these source-text terms', key='finder_excluded')
                minutes = st.number_input('Reported source time limit (minutes)', min_value=1.0, value=None, step=5.0, key='finder_minutes')
                category = st.text_input('Source category (optional exact label)', key='finder_category')
                lunch_only = st.checkbox('Lunch candidates only', key='finder_lunch_only')
                method = st.selectbox('Search method', available['methods'], format_func=lambda x: LABELS[x], key='finder_method')
            submitted = st.form_submit_button('Find recipes', type='primary')
        if auto or submitted:
            try:
                draft = query_draft(query) if query.strip() else {'query': ''}
                # A typed explicit condition cannot disappear behind an unchanged form field.
                minutes = draft.get('max_minutes', minutes)
                exclusion_names = list(dict.fromkeys([*names(excluded), *draft.get('excluded', [])]))
                request = {'query': draft['query'], 'ingredients': names(pantry), 'required': names(required),
                    'excluded': exclusion_names, 'max_minutes': minutes, 'category': category.strip() or None,
                    'lunch_only': lunch_only, 'method': method, 'limit': 5}
                if auto: request = operation['request']
                previous_request = state.get('request') or {}
                with st.spinner('Searching recipes…'):
                    response = execute_search(root, request)
                # Consent belongs to the exact pantry and scope that were shown.
                if previous_request.get('ingredients') != request['ingredients']:
                    st.session_state['finder_owned'] = False
                if auto and operation.get('ownership_confirmed'):
                    old_names = previous_request.get('ingredients', [])
                    newly_stated_all = incoming.casefold().startswith(('my pantry is ', 'my ingredients are ', 'replace my pantry with '))
                    st.session_state['finder_owned'] = bool(not old_names or newly_stated_all or st.session_state.get('finder_previous_owned', False))
                if any(previous_request.get(k) != request.get(k) for k in ('max_minutes', 'category')):
                    st.session_state['finder_accept_scope'] = False
                state['selected_recipe_id'] = None
                state['request'], state['response'], state['error'] = request, response, None
                state['messages'] += [{'role': 'user', 'text': incoming if auto else (query or pantry)}, {'role': 'assistant',
                    'text': ((operation.get('message') or '') + ' ' if auto else '') + f"Found {len(response['results'])} recipe ideas. Your ingredient and source-time filters are shown with the results."}]
                st.session_state['finder_sync'] = {'finder_query': request['query'], 'finder_minutes': request['max_minutes'], 'finder_excluded': ', '.join(request['excluded'])}
                st.rerun()
            except (ValueError, OSError, KeyError, sqlite3.Error) as exc:
                state['error'] = str(exc) if isinstance(exc, ValueError) else 'Recipe search could not run. Your saved meal plan is unchanged.'
        if state['messages']:
            with st.container(height=260):
                for message in state['messages'][-12:]:
                    with st.chat_message(message['role']): st.write(message['text'])
            followup = st.chat_input('Ask about a result, change a dish or update search conditions…', key='finder_chat', max_chars=4000)
            if followup:
                st.session_state['finder_pending_query'] = followup
                st.rerun()
        if state.get('error'): st.warning(state['error'])
        request = state.get('request')
        if request and request.get('ingredients') and (root / 'data/verified/western_catalog.json').is_file():
            st.subheader('Build a measured lunch plan')
            st.caption('Use your listed pantry names in a new plan. Confirm food types and weights next; the planner retrieves eligible source recipes under those conditions.' if available.get('dataset')=='mealplan-100k-v1' else 'Use your listed pantry names in a new plan. Confirm food types and weights next; these search recipes are not copied into the measured catalog.')
            owned = st.checkbox('These listed pantry ingredients are foods I already have', key='finder_owned')
            st.session_state['finder_previous_owned'] = owned
            source_only = request.get('max_minutes') is not None or request.get('category')
            accept = st.checkbox('Transfer ingredient conditions; leave cooking time and source category unspecified', key='finder_accept_scope') if source_only else False
            if st.button('Start measured plan with my pantry', key='finder_to_plan', disabled=bool(state.get('error'))):
                try: intent = pantry_handoff(request, owned=owned, accept_source_only_filters=accept)
                except ValueError as exc: st.warning(str(exc))
                else:
                    from .western_chat_ui import start
                    start('web-' + uuid.uuid4().hex[:12])
                    st.session_state['finder_pending_plan_intent'] = intent
                    st.session_state['next_workspace'] = '对话规划'
                    if embedded: st.session_state['next_planner_task'] = 'plan'
                    st.rerun()
        if st.button('Continue my lunch plan' if embedded else 'Return to meal planner', key='finder_return'):
            st.session_state['next_workspace'] = '对话规划'
            if embedded: st.session_state['next_planner_task'] = 'plan'
            st.rerun()
    with right:
        response = state.get('response')
        if response is None:
            st.info('Search results, source ingredients and original cooking steps will appear here. No gram amounts are needed.')
            return
        st.caption('Source recipes with disclosed project quantity/nutrition estimates; cooking times, freezer suitability and allergen safety are not verified.' if response.get('dataset')=='mealplan-100k-v1' else 'Recipe ideas · ingredient quantities, nutrition and meal-prep suitability are not verified. The corpus includes multiple cuisines.')
        filters = response['filters']
        st.write('Current search conditions:', {k: v for k, v in filters.items() if v is not None and v != []})
        if response.get('condition_screening'):
            contract=response['condition_screening']['contract']
            st.write('Source-text checks:', {k: contract[k] for k in ['foods','specs','methods','formats','required','excluded'] if contract[k]})
            st.caption(contract['scope'])
            if response.get('result_status')=='limited_matches': st.info(response['message'])
            if response.get('result_status')=='limited_matches':
                for alternative in response['condition_screening'].get('alternatives_requiring_change',[]):
                    missing=', '.join(x.split(':',1)[-1] for x in alternative['missing_conditions'])
                    st.caption(f"Alternative to consider: {alternative['title']} ({alternative['recipe_basis']}). Missing evidence for: {missing}. This is not a current match; explicitly change those conditions in chat to search again.")
        st.caption(f"{LABELS[response['method']]} · {response.get('application_elapsed_seconds', response['elapsed_seconds']):.2f} s including local setup")
        if state.get('error'): st.info('The results below are from the last successful search; the latest request did not replace them.')
        if not response['results']: st.info('No matching recipe under these conditions. Edit the conditions above; none were silently relaxed.')
        for row in response['results']:
            with st.container(border=True):
                st.subheader(row['title'])
                if row.get('quantity_basis')=='project_authored_formulation':
                    st.caption('Project-adapted recipe: the displayed formulation and methods are authored by MealPlan. The inspiration source is linked below.')
                author = row['source_attribution'].get('author_name') or 'not recorded'
                st.caption('Source author: ' + author + ' · recipe ideas only')
                st.write('Ingredients:', ', '.join(row['ingredient_names']))
                if response['inventory_ingredients']:
                    st.write('Matched pantry names:', ', '.join(row['matched_inventory_ingredients']) or 'no exact name match')
                st.link_button('Open original recipe — link not verified', browsable_url(row['source_url']))
                with st.expander('Source cooking steps and data notes'):
                    for index, step in enumerate(row['instructions'], 1): st.write(f'{index}. {step}')
                    st.caption('Source reported time: ' + (str(row['total_minutes']) + ' minutes' if row['total_minutes'] is not None else 'unknown') + '; actual preparation time is not verified.')
                    st.write('Data notes:', ', '.join(row['quality_flags']))
        from .grounded_answer_ui import render_grounded_answer
        render_grounded_answer(root, request=state['request'], key_prefix='finder_rag')
        st.download_button('Download recipe ideas and sources', json.dumps(response, ensure_ascii=False, indent=2),
            file_name='recipe-ideas.json', mime='application/json', key='finder_download', on_click='ignore')
