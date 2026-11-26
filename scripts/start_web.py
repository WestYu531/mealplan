"""Start the graph app or original workflow with an explicit, reversible choice."""
import argparse
import os
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]


def launch_command(workflow, port=8501):
    if workflow not in ['langgraph', 'legacy'] or type(port) is not int or not 1 <= port <= 65535:
        raise ValueError('Choose langgraph/legacy and a valid TCP port.')
    folder = '.venv-langgraph' if workflow == 'langgraph' else '.venv'
    executable = ROOT / folder / ('Scripts/python.exe' if os.name == 'nt' else 'bin/python')
    if not executable.is_file():
        raise ValueError(f'Missing {folder}. Create it and install requirements-langgraph.txt for the graph app, or requirements-ui.txt for the original app.')
    command = [str(executable), '-m', 'streamlit', 'run', str(ROOT / 'app.py'),
               '--server.address', '127.0.0.1', '--server.port', str(port), '--server.headless', 'true']
    environment = os.environ.copy()
    environment['MEALPLAN_WORKFLOW'] = workflow
    return command, environment


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--workflow', choices=['langgraph', 'legacy'], default='langgraph')
    parser.add_argument('--port', type=int, default=8501)
    args = parser.parse_args()
    try:
        command, environment = launch_command(args.workflow, args.port)
        print(f'Starting {args.workflow}: http://127.0.0.1:{args.port}', flush=True)
        os.execve(command[0], command, environment)
    except (OSError, ValueError) as exc:
        print(str(exc), file=sys.stderr)
        return 2


if __name__ == '__main__': raise SystemExit(main())
