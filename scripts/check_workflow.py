"""Inspect the selected runtime without calling a model or changing a session."""
import argparse
import importlib.metadata
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))
from meal_agent.service import resolve_workflow


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--workflow', choices=['auto', 'langgraph', 'legacy'])
    parser.add_argument('--mermaid', action='store_true')
    args = parser.parse_args()
    try:
        selected = resolve_workflow(ROOT, args.workflow)
        if args.mermaid:
            if selected != 'langgraph':
                raise ValueError('The selected environment is not using LangGraph.')
            from meal_agent.graph_workflow import build_graph
            print(build_graph().get_graph().draw_mermaid())
        else:
            packages = {}
            for name in ['langgraph', 'langchain-core', 'google-genai', 'streamlit']:
                try: packages[name] = importlib.metadata.version(name)
                except importlib.metadata.PackageNotFoundError: packages[name] = None
            print(json.dumps({'workflow': selected, 'packages': packages,
                              'baseline_commit': '850c806cbd6768ec49a71ff5d28bb83cb62a49be',
                              'persistence': 'existing_atomic_json_sessions',
                              'mid_turn_checkpoint_replay': False,
                              'automatic_node_retries': False}, indent=2))
    except (ImportError, OSError, ValueError) as exc:
        print(str(exc), file=sys.stderr)
        return 2
    return 0


if __name__ == '__main__': raise SystemExit(main())
