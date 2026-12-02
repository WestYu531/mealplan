"""Query the large-corpus lexical baseline, retaining sources and data limitations."""
import argparse
from contextlib import closing
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))
from meal_agent.corpus_retrieval import open_index, search


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--index', type=Path, default=ROOT / 'indexes/corpus-v1/lexical.sqlite')
    parser.add_argument('--method', choices=['bm25', 'ingredients', 'semantic', 'hybrid'], default='bm25')
    parser.add_argument('--semantic-index', type=Path, default=ROOT / 'indexes/corpus-v1/semantic-potion8m-v1')
    parser.add_argument('--model-dir', type=Path)
    parser.add_argument('--query', default='')
    parser.add_argument('--ingredient', action='append', default=[])
    parser.add_argument('--require', action='append', default=[])
    parser.add_argument('--exclude', action='append', default=[])
    parser.add_argument('--category')
    parser.add_argument('--max-minutes', type=float)
    parser.add_argument('--top-k', type=int, default=5)
    parser.add_argument('--all-recipes', action='store_true', help='Include records outside the heuristic lunch subset')
    parser.add_argument('--json', action='store_true')
    args = parser.parse_args()
    options = dict(ingredients=args.ingredient, method=args.method, limit=args.top_k,
        lunch_only=not args.all_recipes, max_minutes=args.max_minutes, required=args.require,
        excluded=args.exclude, category=args.category)
    if args.method in ['semantic', 'hybrid']:
        try:
            from meal_agent.semantic_retrieval import SemanticRetriever
            policy = json.loads((ROOT / 'config/corpus_semantic_policy.json').read_text())
            model_path = args.model_dir or ROOT / 'indexes/corpus-v1/models/potion-base-8M' / policy['model_revision']
            with closing(SemanticRetriever(args.index, args.semantic_index, model_path)) as retriever:
                result = retriever.search(args.query, **options)
        except ImportError:
            parser.exit(2, 'Use .venv-retrieval/bin/python and requirements-semantic-lock.txt for local semantic retrieval.\n')
    else:
        with closing(open_index(args.index)) as connection:
            result = search(connection, args.query, **options)
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        print(f"{result['method']} · indexed {result['indexed_population']:,} recipes · {result['elapsed_seconds']:.3f}s")
        print('Retrieval only: source quantities, nutrients, preparation suitability and links are unverified.')
        for record in result['results']:
            print(f"\n{record['rank']}. {record['title']} [{record['recipe_id']}]")
            author = record['source_attribution']['author_name'] or 'not recorded'
            print(f"Source author: {author}; reported total minutes: {record['total_minutes']}")
            print('Ingredients: ' + ', '.join(record['ingredient_names']))
            if args.ingredient:
                print('Matched inventory types: ' + ', '.join(record['matched_inventory_ingredients']))
            print('Source (constructed, not checked): ' + record['source_url'])
            print('Flags: ' + ', '.join(record['quality_flags']))
        if not result['results']:
            print('No matching recipe under these filters; no constraints were relaxed.')


if __name__ == '__main__':
    main()
