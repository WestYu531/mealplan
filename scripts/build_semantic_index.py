"""Fetch a pinned open model and encode the entire matching lexical corpus locally."""
import argparse
import json
import os
from pathlib import Path
import sys
import tempfile
import urllib.request

os.environ.setdefault('HF_HUB_DISABLE_TELEMETRY', '1')
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))
from meal_agent.semantic_retrieval import build_semantic, validate_policy, model_files
from meal_agent.data_coverage import file_digest


def fetch_model(folder, policy):
    folder.mkdir(parents=True, exist_ok=True)
    for name, expected in policy['model_files_sha256'].items():
        destination = folder / name
        if destination.exists():
            if file_digest(destination) != expected: raise ValueError('Existing model file differs: ' + name)
            continue
        url = 'https://huggingface.co/' + policy['model_id'] + '/resolve/' + policy['model_revision'] + '/' + name
        with tempfile.NamedTemporaryFile(prefix='.fetch-', dir=folder, delete=False) as handle:
            staged = Path(handle.name)
            try:
                with urllib.request.urlopen(url, timeout=60) as response:
                    total = 0
                    while block := response.read(1024 * 1024):
                        total += len(block)
                        if total > 64 * 1024 * 1024: raise ValueError('Unexpected oversized model artifact.')
                        handle.write(block)
                handle.flush()
                if file_digest(staged) != expected: raise ValueError('Downloaded model checksum mismatch: ' + name)
                os.link(staged, destination)
            finally:
                staged.unlink(missing_ok=True)
    model_files(folder, policy)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--index', type=Path, default=ROOT / 'indexes/corpus-v1/lexical.sqlite')
    parser.add_argument('--output-dir', type=Path, default=ROOT / 'indexes/corpus-v1/semantic-potion8m-v1')
    parser.add_argument('--model-dir', type=Path)
    parser.add_argument('--fetch-model', action='store_true')
    args = parser.parse_args()
    policy = validate_policy(json.loads((ROOT / 'config/corpus_semantic_policy.json').read_text()))
    model_path = args.model_dir or ROOT / 'indexes/corpus-v1/models/potion-base-8M' / policy['model_revision']
    if (ROOT / 'indexes/corpus-v1').resolve() not in args.output_dir.resolve().parents:
        parser.error('Use a new output directory under indexes/corpus-v1.')
    if args.output_dir.exists(): parser.error('Semantic index already exists; retain it and use a new output path.')
    if args.fetch_model: fetch_model(model_path, policy)
    result = build_semantic(args.index, args.output_dir, model_path, policy, progress=lambda msg: print(msg, flush=True))
    print(json.dumps({k: result[k] for k in ['recipe_count', 'dimension', 'zero_vector_count', 'elapsed_seconds', 'cloud_model_calls']}))


if __name__ == '__main__':
    main()
