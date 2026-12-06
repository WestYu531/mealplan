"""Bounded local JSON worker for semantic search from the independent UI environment."""
import argparse
import json
import os
from pathlib import Path
import sys

os.environ.setdefault('HF_HUB_OFFLINE', '1')
os.environ.setdefault('HF_HUB_DISABLE_TELEMETRY', '1')
SOURCE_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SOURCE_ROOT / 'src'))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', required=True, type=Path)
    args = parser.parse_args()
    try:
        raw = sys.stdin.read(32001)
        if len(raw) > 32000: raise ValueError('Request too large.')
        request = json.loads(raw)
        from meal_agent.discovery_service import validate_request
        validate_request(args.root, request)
        if request.get('method') not in ['semantic', 'hybrid']: raise ValueError('Unsupported worker method.')
        from meal_agent.semantic_retrieval import SemanticRetriever
        policy = json.loads((args.root / 'config/corpus_semantic_policy.json').read_text())
        model = args.root / 'indexes/corpus-v1/models/potion-base-8M' / policy['model_revision']
        retriever = SemanticRetriever(args.root / 'indexes/corpus-v1/lexical.sqlite', args.root / 'indexes/corpus-v1/semantic-potion8m-v1', model)
        try: result = retriever.search(**request)
        finally: retriever.close()
        print(json.dumps({'ok': True, 'response': result}, ensure_ascii=False, allow_nan=False))
        return 0
    except Exception:
        # Never echo environment, model exception details, local paths or credentials through the UI protocol.
        print(json.dumps({'ok': False, 'error': 'local_retrieval_unavailable'}))
        return 2


if __name__ == '__main__': raise SystemExit(main())
