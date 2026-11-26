"""Select graph orchestration or the retained pre-LangGraph implementation."""
import importlib.util
import os
from pathlib import Path


def graph_available():
    try:
        return importlib.util.find_spec('langgraph.graph') is not None
    except ModuleNotFoundError:
        return False


def resolve_workflow(root, requested=None):
    # Existing .env configuration remains supported; never display its values.
    from dotenv import load_dotenv
    load_dotenv(Path(root) / '.env', override=False)
    mode = requested if requested is not None else os.getenv('MEALPLAN_WORKFLOW', 'auto')
    if mode not in ['auto', 'legacy', 'langgraph']:
        raise ValueError('MEALPLAN_WORKFLOW must be auto, legacy or langgraph.')
    if mode == 'auto':
        return 'langgraph' if graph_available() else 'legacy'
    if mode == 'langgraph' and not graph_available():
        raise ValueError('LangGraph is not installed in this environment. Install requirements-langgraph.txt or select MEALPLAN_WORKFLOW=legacy.')
    return mode


def execute_turn(text, state, parser, connection, aliases, root, session_file, direct_intent=None, *, workflow=None):
    selected = resolve_workflow(root, workflow)
    if selected == 'langgraph':
        from .graph_workflow import execute_graph_turn
        # Never retry a failed graph turn through the other backend: doing so
        # could repeat a model call, stock addition, or file write.
        return execute_graph_turn(text, state, parser, connection, aliases, root, session_file, direct_intent)
    from .legacy_service import execute_turn as execute_legacy_turn
    outcome = execute_legacy_turn(text, state, parser, connection, aliases, root, session_file, direct_intent)
    outcome['workflow_engine'] = 'legacy'
    outcome['workflow_trace'] = ['legacy_execute_turn']
    return outcome
