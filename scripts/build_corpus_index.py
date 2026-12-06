"""Build a new full-corpus lexical index from a completed, manifest-checked M2 run."""
import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))
from meal_agent.corpus_retrieval import build_index
from meal_agent.retrieval import load_aliases
from meal_agent.data_coverage import file_digest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--corpus', required=True, type=Path, help='Completed M2 report directory')
    parser.add_argument('--index', type=Path, default=ROOT / 'indexes/corpus-v1/lexical.sqlite')
    args = parser.parse_args()
    target = args.index.resolve()
    if (ROOT / 'indexes/corpus-v1').resolve() not in target.parents:
        parser.error('Choose a new index path under indexes/corpus-v1.')
    aliases = load_aliases(ROOT / 'config/ingredient_aliases.json', ROOT / 'config/retrieval_aliases.json')
    policy = json.loads((ROOT / 'config/corpus_retrieval_policy.json').read_text())
    report = build_index(args.corpus, target, aliases, policy, progress=lambda msg: print(msg, flush=True))
    report['index_sha256'] = file_digest(target)
    report['implementation_sha256'] = file_digest(ROOT / 'src/meal_agent/corpus_retrieval.py')
    report['index_path'] = str(target)
    report['index_bytes'] = target.stat().st_size
    report_path = target.with_suffix('.build.json')
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n')
    print(json.dumps({k: report[k] for k in ['recipe_count', 'lunch_candidate_count', 'ingredient_links', 'elapsed_seconds', 'index_path', 'index_bytes', 'fts_integrity_checked_against_content', 'model_calls']}))


if __name__ == '__main__':
    main()
