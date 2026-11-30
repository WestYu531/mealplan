"""One-turn M4 graph, one optional model call and atomic publication."""
import copy
from functools import lru_cache
from pathlib import Path
import shutil
from typing import TypedDict,Any

from .meal_prep_conversation import empty_prep_intent,validate_prep_intent,apply_prep_intent
from .meal_prep import validate_prep_plan
from .meal_prep_data import load_prep_library
from .meal_prep_storage import save_prep_plan
from .service import resolve_workflow
from .storage import save_session


class PrepTurn(TypedDict,total=False):
    text:str
    previous:dict
    intent:dict
    outcome:dict
    trace:list[str]
    usage:dict|None


class PrepContext(TypedDict):
    root:Path
    session_file:Path
    parser:Any
    catalog:dict
    library:dict
    direct_intent:dict|None
    form_request:dict|None


def _trace(state,node):return [*state.get('trace',[]),node]


def _validate(state,runtime):
    if not isinstance(state['text'],str) or not state['text'].strip() or len(state['text'])>4000:
        raise ValueError('Enter 1–4000 characters.')
    if state['previous'].get('schema_version')!='mealprep-session-1':raise ValueError('Invalid prep session version.')
    ctx=runtime.context
    if state['previous'].get('plan'):validate_prep_plan(state['previous']['plan'],ctx['catalog'],ctx['library'])
    return {'trace':_trace(state,'validate_input')}


def _parse(state,runtime):
    ctx=runtime.context;usage=None
    if ctx['direct_intent'] is not None:intent=copy.deepcopy(ctx['direct_intent'])
    elif state['text'].strip()=='/show':intent=empty_prep_intent('show')
    else:intent,usage=ctx['parser'].parse(state['text'],copy.deepcopy(state['previous']),ctx['catalog'],ctx['library'])
    validate_prep_intent(intent)
    return {'intent':intent,'usage':usage,'trace':_trace(state,'parse_intent')}


def _apply(state,runtime):
    ctx=runtime.context
    return {'outcome':apply_prep_intent(state['previous'],state['intent'],ctx['catalog'],ctx['library'],form_request=ctx['form_request']),
        'trace':_trace(state,'apply_prep_edit')}


def _check(state,runtime):
    outcome=state['outcome'];ctx=runtime.context
    if type(outcome['plan_changed']) is not bool:raise ValueError('Invalid prep result.')
    if outcome['plan_changed']:
        if outcome['status'] not in ['planned','replaced']:raise ValueError('Only a validated successful menu can be published.')
        validate_prep_plan(outcome['state']['plan'],ctx['catalog'],ctx['library'])
    elif outcome['state'].get('plan')!=state['previous'].get('plan'):
        raise ValueError('An unconfirmed edit cannot overwrite the saved prep plan.')
    return {'trace':_trace(state,'validate_result')}


def _commit(state,runtime):
    ctx=runtime.context;outcome=copy.deepcopy(state['outcome']);next_state=outcome['state'];created=None
    try:
        if outcome['plan_changed']:
            name,created=save_prep_plan(ctx['root'],next_state['plan'],ctx['catalog'],ctx['library'])
            next_state['plan_id']=name
        next_state['messages']=[*next_state['messages'],{'role':'user','text':state['text']},{'role':'assistant','text':outcome['message']}][-40:]
        save_session(ctx['session_file'],next_state)
    except Exception:
        if created is not None:shutil.rmtree(created)
        raise
    return {'outcome':outcome,'trace':_trace(state,'publish_plan' if outcome['plan_changed'] else 'save_pending')}


@lru_cache(maxsize=1)
def prep_graph():
    from langgraph.graph import StateGraph,START,END
    graph=StateGraph(PrepTurn,context_schema=PrepContext)
    for name,node in [('validate_input',_validate),('parse_intent',_parse),('apply_prep_edit',_apply),('validate_result',_check),('commit',_commit)]:graph.add_node(name,node)
    for a,b in [(START,'validate_input'),('validate_input','parse_intent'),('parse_intent','apply_prep_edit'),('apply_prep_edit','validate_result'),('validate_result','commit'),('commit',END)]:graph.add_edge(a,b)
    return graph.compile()


def execute_prep_turn(text,state,parser,root,session_file,*,direct_intent=None,form_request=None,workflow=None):
    root=Path(root);catalog,library=load_prep_library(root,state.get('plan'))
    ctx={'root':root,'session_file':Path(session_file),'parser':parser,'catalog':catalog,'library':library,
        'direct_intent':direct_intent,'form_request':form_request}
    selected=resolve_workflow(root,workflow)
    initial={'text':text,'previous':copy.deepcopy(state),'trace':[]}
    if selected=='langgraph':result=prep_graph().invoke(initial,context=ctx)
    else:
        class Runtime:
            context=ctx
        result=initial
        for node in [_validate,_parse,_apply,_check,_commit]:result.update(node(result,Runtime()))
    outcome=result['outcome'];outcome.update(workflow_engine=selected,workflow_trace=result['trace'],usage=result.get('usage'))
    return outcome
