#!/usr/bin/env python3
"""Build the local index once; no Google account or network required."""
import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from meal_agent.retrieval import build_index, load_aliases


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=ROOT / "data/processed/foodcom/recipes_lunch.parquet")
    parser.add_argument("--index", type=Path, default=ROOT / "indexes/recipes.sqlite")
    parser.add_argument("--overwrite", action="store_true")
    args = parser.parse_args()
    try:
        aliases = load_aliases(ROOT / "config/ingredient_aliases.json", ROOT / "config/retrieval_aliases.json")
        print("Building local ingredient index…", flush=True)
        print(json.dumps(build_index(args.input, args.index, aliases, args.overwrite), indent=2))
    except ImportError:
        print("Install data dependencies: python -m pip install -r requirements-data.txt", file=sys.stderr)
        return 2
    except (OSError, ValueError) as exc:
        print(str(exc), file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
