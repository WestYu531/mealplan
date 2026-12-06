"""Bounded LangGraph orchestration around the existing, tested business tools.

Each invocation is one user turn. Only the parse node may call the model; only
commit nodes write files. No node retries, autonomous agent loop, checkpointer,
external tracing setup, or replay of a previously completed turn is configured.
Existing atomic JSON sessions remain the cross-turn source of truth.
"""
import copy
from datetime import datetime
from functools import lru_cache
from pathlib import Path
from typing import Any, TypedDict

from .conversation import handle_intent
from .intent import empty_intent, validate_intent
from .quantified import load_active_catalog, validate_plan
from .quantified_storage import save_quantified
from .quantity_conversation import handle_quantity_intent
from .health_guidance import local_goal_intent, update_goal
from .replacement import validate_saved_plan
from .storage import save_plan, save_session


class TurnState(TypedDict, total=False):
    text: str
    previous: dict
    intent: dict
    usage: dict | None
    catalog: dict
    outcome: dict
    trace: list[str]


class TurnContext(TypedDict):
    parser: Any
    connection: Any
    aliases: dict
    root: Path
    session_file: Path
    direct_intent: dict | None


def _trace(state, node):
    return [*state.get('trace', []), node]


def _validate_input(state: TurnState):
    text = state['text']
    if not isinstance(text, str) or not text.strip() or len(text) > 4000:
        raise ValueError('Enter a request of 1–4000 characters.')
    if not isinstance(state['previous'], dict):
        raise ValueError('Conversation state must be an object.')
    return {'trace': _trace(state, 'validate_input')}


def _parse(state: TurnState, runtime):
    ctx = runtime.context
    usage = None
    if ctx['direct_intent'] is not None:
        intent = copy.deepcopy(ctx['direct_intent'])
    elif state['text'].strip() == '/show':
        intent = empty_intent('show')
    elif (goal_intent := local_goal_intent(state['text'],state['previous'])) is not None:
        intent=goal_intent
    else:
        # Literal food lists are local registry queries, not model assertions
        # about which ingredients exist. No ownership or quantity is inferred.
        from .food_lookup import bare_food_list
        previous=state['previous']
        western=(previous.get('conversation_family')=='western_en_v2' or not previous.get('legacy_requested') and not previous.get('plan') and not previous.get('pending'))
        local=None
        if western and (ctx['root']/'data/verified/western_catalog.json').exists():
            catalog=load_active_catalog(ctx['root'],previous.get('quantity_plan'))
            if catalog.get('language')=='en':local=bare_food_list(state['text'],previous,catalog)
        if local is not None:
            validate_intent(local)
            return {'intent':local,'usage':None,'trace':_trace(state,'parse_intent')}
        # Give the model adapter a copy too: a failing adapter cannot mutate
        # the caller's previous in-memory state before a turn is committed.
        intent, usage = ctx['parser'].parse(state['text'], copy.deepcopy(state['previous']))
    validate_intent(intent)
    return {'intent': intent, 'usage': usage, 'trace': _trace(state, 'parse_intent')}


def _route(state: TurnState, runtime):
    intent, previous = state['intent'], state['previous']
    if intent['planning_mode'] == 'types':
        return 'ingredient_types'
    root = runtime.context['root']
    fresh = ((root / 'data/verified/western_catalog.json').exists()
             and not previous.get('plan') and not previous.get('pending')
             and not previous.get('legacy_requested'))
    quantified = (intent['planning_mode'] == 'quantified' or intent['quantity'] is not None
                  or previous.get('active_mode') == 'quantified'
                  or previous.get('quantity_pending') is not None
                  or previous.get('conversation_family') == 'western_en_v2' or fresh)
    return 'quantified' if quantified else 'ingredient_types'


def _quantified(state: TurnState, runtime):
    catalog = load_active_catalog(runtime.context['root'], state['previous'].get('quantity_plan'))
    from .dialogue_policy import apply_western_turn
    outcome = (apply_western_turn(state['previous'],state['intent'],catalog,handler=handle_quantity_intent) if catalog.get('language')=='en'
               else handle_quantity_intent(state['previous'], state['intent'], catalog))
    if catalog.get('language') == 'en':
        from .dialogue_policy import presentation
        outcome=presentation(state['text'],state['previous'],state['intent'],outcome)
        outcome['state'].update(conversation_family='western_en_v2', language='en')
        outcome['state'].pop('legacy_requested', None)
    return {'catalog': catalog, 'outcome': outcome, 'trace': _trace(state, 'apply_quantified_edit')}


def _types(state: TurnState, runtime):
    previous = copy.deepcopy(state['previous'])
    if state['intent']['planning_mode'] == 'types':
        previous['quantity_pending'] = None
        previous['legacy_requested'] = True
        previous.pop('conversation_family', None)
    outcome = handle_intent(runtime.context['connection'], previous, state['intent'], runtime.context['aliases'])
    outcome['state']['active_mode'] = 'types'
    return {'outcome': outcome, 'trace': _trace(state, 'apply_type_edit')}


def _validate_outcome(state: TurnState, runtime):
    outcome, previous = state['outcome'], state['previous']
    next_state = outcome['state']
    type_changed = outcome['plan_changed']
    quantity_changed = outcome.get('quantity_changed', False)
    if type(type_changed) is not bool or type(quantity_changed) is not bool or type_changed and quantity_changed:
        raise ValueError('A turn cannot publish both planning modes.')
    if not isinstance(outcome['message'], str) or not isinstance(next_state, dict):
        raise ValueError('Invalid workflow result.')
    if not quantity_changed and next_state.get('quantity_plan') != previous.get('quantity_plan'):
        raise ValueError('An unconfirmed edit cannot overwrite a quantified plan.')
    if not type_changed and next_state.get('plan') != previous.get('plan'):
        raise ValueError('An unconfirmed edit cannot overwrite an ingredient-type plan.')
    if quantity_changed:
        validate_plan(next_state['quantity_plan'], state['catalog'])
    if type_changed:
        validate_saved_plan(next_state['plan'], runtime.context['aliases'])
    if (type_changed or quantity_changed) and outcome['status'] not in ['planned', 'replaced']:
        raise ValueError('Only a confirmed successful plan may be published.')
    return {'trace': _trace(state, 'validate_result')}


def _commit_route(state: TurnState):
    return 'publish_plan' if state['outcome']['plan_changed'] or state['outcome'].get('quantity_changed') else 'save_pending'


def _commit(state: TurnState, runtime):
    """Publish a fresh plan, then atomically publish the session referring to it.

    On a session-write failure remove only this invocation's newly generated
    artifacts. The original session file is handled by save_session's atomic
    replacement; no existing plan or catalog is ever deleted here.
    """
    ctx = runtime.context
    outcome = copy.deepcopy(state['outcome'])
    update_goal(state['previous'],outcome,state['text'],state['intent'])
    next_state = outcome['state']
    published = None
    try:
        if outcome['plan_changed']:
            if 'shopping_checked' in next_state:
                remaining = {row['ingredient'] for row in next_state['plan']['shopping_list']}
                next_state['shopping_checked'] = [k for k in next_state['shopping_checked'] if k in remaining]
            destination = ctx['root'] / 'data/processed/plans' / (datetime.now().strftime('%Y%m%d-%H%M%S-%f') + '-chat')
            save_plan(next_state['plan'], destination)
            published = destination
            next_state['plan_path'] = str(destination / 'meal-plan.json')
        if outcome.get('quantity_changed'):
            name, destination = save_quantified(ctx['root'], next_state['quantity_plan'], state['catalog'])
            published = destination
            next_state['quantity_plan_id'] = name
            next_state['quantity_plan_path'] = str(destination / 'plan.json')
        next_state['messages'] = (state['previous']['messages'] + [
            {'role': 'user', 'text': state['text'][:1500]},
            {'role': 'assistant', 'text': outcome['message'][:1500]},
        ])[-8:]
        save_session(ctx['session_file'], next_state)
    except Exception:
        if published is not None:
            try:
                expected = {'plan.json', 'menu.md', 'meal-plan.json', 'meal-plan.md'}
                children = list(published.iterdir())
                if all(p.is_file() and p.name in expected for p in children):
                    for child in children:
                        child.unlink()
                    published.rmdir()
            except OSError:
                # Preserve the original error. Unreferenced new files are never
                # resumed automatically and cannot replace the previous plan.
                pass
        raise
    outcome['usage'] = state['usage']
    node = _commit_route(state)
    return {'outcome': outcome, 'trace': _trace(state, node)}


@lru_cache(maxsize=1)
def build_graph():
    from langgraph.graph import END, START, StateGraph
    from langgraph.runtime import Runtime
    # Runtime is annotated explicitly so LangGraph injects invocation context;
    # parser/SQLite connection never enter serializable conversation state.
    def parse_node(state: TurnState, runtime: Runtime[TurnContext]):
        return _parse(state, runtime)
    def route_node(state: TurnState, runtime: Runtime[TurnContext]):
        return _route(state, runtime)
    def quantified_node(state: TurnState, runtime: Runtime[TurnContext]):
        return _quantified(state, runtime)
    def types_node(state: TurnState, runtime: Runtime[TurnContext]):
        return _types(state, runtime)
    def validate_node(state: TurnState, runtime: Runtime[TurnContext]):
        return _validate_outcome(state, runtime)
    def commit_node(state: TurnState, runtime: Runtime[TurnContext]):
        return _commit(state, runtime)
    graph = StateGraph(TurnState, context_schema=TurnContext)
    for name, fn in [('validate_input', _validate_input), ('parse_intent', parse_node),
                     ('apply_quantified_edit', quantified_node), ('apply_type_edit', types_node),
                     ('validate_result', validate_node), ('publish_plan', commit_node), ('save_pending', commit_node)]:
        graph.add_node(name, fn, retry_policy=None)
    graph.add_edge(START, 'validate_input')
    graph.add_edge('validate_input', 'parse_intent')
    graph.add_conditional_edges('parse_intent', route_node,
                                {'quantified': 'apply_quantified_edit', 'ingredient_types': 'apply_type_edit'})
    graph.add_edge('apply_quantified_edit', 'validate_result')
    graph.add_edge('apply_type_edit', 'validate_result')
    graph.add_conditional_edges('validate_result', _commit_route,
                                {'publish_plan': 'publish_plan', 'save_pending': 'save_pending'})
    graph.add_edge('publish_plan', END)
    graph.add_edge('save_pending', END)
    return graph.compile()


def execute_graph_turn(text, state, parser, connection, aliases, root, session_file, direct_intent=None):
    context = TurnContext(parser=parser, connection=connection, aliases=aliases,
                          root=Path(root), session_file=Path(session_file), direct_intent=direct_intent)
    result = build_graph().invoke({'text': text, 'previous': copy.deepcopy(state), 'trace': []},
                                  context=context, config={'recursion_limit': 12})
    outcome = result['outcome']
    outcome['workflow_engine'] = 'langgraph'
    outcome['workflow_trace'] = result['trace']
    return outcome
