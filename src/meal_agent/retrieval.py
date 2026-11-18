"""Local ingredient retrieval. No model calls, inferred units or nutrition math."""
import hashlib
import json
import math
import os
from pathlib import Path
import re
import sqlite3
import tempfile

from .data_prep import normalized_text

VERSION = "1"
INDEX_COLUMNS = ["recipe_id", "title", "ingredient_names", "instructions",
                 "total_minutes", "servings", "source_url", "source_url_status",
                 "quality_flags", "precise_calculation_ready"]


def load_aliases(*paths):
    aliases = {}
    for path in paths:
        aliases.update({normalized_text(k): normalized_text(v)
                        for k, v in json.loads(Path(path).read_text()).items()})
    return aliases


def canonical(name, aliases):
    name = normalized_text(name)
    seen = set()
    while name in aliases and name not in seen:
        seen.add(name)
        name = aliases[name]
    return name


def parse_ingredients(text, aliases):
    # Explicit ingredient lists only: natural-language extraction comes later.
    names = [canonical(x, aliases) for x in re.split(r"[,，;；、\n]+", text)]
    return list(dict.fromkeys(x for x in names if x))


def signature(source, aliases):
    source = Path(source).resolve()
    stat = source.stat()
    return {"version": VERSION, "source": str(source), "size": stat.st_size,
            "mtime_ns": stat.st_mtime_ns,
            "aliases_sha256": hashlib.sha256(json.dumps(aliases, sort_keys=True).encode()).hexdigest()}


def open_index(path):
    # Read-only: a typo must not silently create an empty database.
    return sqlite3.connect(Path(path).resolve().as_uri() + "?mode=ro", uri=True)


def check_index(connection, source, aliases):
    stored = json.loads(connection.execute("SELECT value FROM metadata WHERE key='signature'").fetchone()[0])
    if stored != signature(source, aliases):
        raise ValueError("Index is stale. Rebuild it with scripts/build_recipe_index.py --overwrite")


def build_index(source, target, aliases, overwrite=False):
    import pyarrow.parquet as pq

    source, target = Path(source), Path(target)
    if source.resolve() == target.resolve():
        raise ValueError("Input and output must be different files")
    if target.exists() and not overwrite:
        raise FileExistsError(f"Index already exists: {target}. Use --overwrite to rebuild.")
    initial_signature = signature(source, aliases)
    target.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary = tempfile.mkstemp(prefix="recipe-index-", suffix=".sqlite", dir=target.parent)
    os.close(descriptor)
    connection = None
    try:
        connection = sqlite3.connect(temporary)
        connection.executescript("""
            CREATE TABLE metadata (key TEXT PRIMARY KEY, value TEXT NOT NULL);
            CREATE TABLE recipes (id TEXT PRIMARY KEY, ingredient_count INTEGER NOT NULL,
                                  total_minutes REAL, payload TEXT NOT NULL);
            CREATE TABLE ingredients (id INTEGER PRIMARY KEY, name TEXT UNIQUE NOT NULL);
            CREATE TABLE recipe_ingredients (ingredient_id INTEGER NOT NULL, recipe_id TEXT NOT NULL,
                                            PRIMARY KEY (ingredient_id, recipe_id)) WITHOUT ROWID;
        """)
        ingredient_ids = {}
        count = 0
        for batch in pq.ParquetFile(source).iter_batches(batch_size=2048, columns=INDEX_COLUMNS):
            recipes, links, new_ingredients = [], [], []
            for record in batch.to_pylist():
                names = set(canonical(x, aliases) for x in record["ingredient_names"])
                names.discard("")
                recipes.append((record["recipe_id"], len(names), record["total_minutes"],
                                json.dumps(record, ensure_ascii=False)))
                for name in sorted(names):
                    if name not in ingredient_ids:
                        ingredient_ids[name] = len(ingredient_ids) + 1
                        new_ingredients.append((ingredient_ids[name], name))
                    links.append((ingredient_ids[name], record["recipe_id"]))
            connection.executemany("INSERT INTO recipes VALUES (?,?,?,?)", recipes)
            connection.executemany("INSERT INTO ingredients VALUES (?,?)", new_ingredients)
            connection.executemany("INSERT INTO recipe_ingredients VALUES (?,?)", links)
            count += len(recipes)
            connection.commit()
        if signature(source, aliases) != initial_signature:
            raise ValueError("Source changed during indexing; rebuild after preparation finishes")
        connection.execute("INSERT INTO metadata VALUES ('signature',?)", (json.dumps(initial_signature),))
        connection.execute("INSERT INTO metadata VALUES ('recipe_count',?)", (str(count),))
        connection.commit()
        connection.close()
        connection = None
        os.replace(temporary, target)
        return {"recipe_count": count, "ingredient_count": len(ingredient_ids), "index": str(target)}
    finally:
        if connection is not None:
            connection.close()
        Path(temporary).unlink(missing_ok=True)


def search(connection, ingredients, aliases, limit=5, max_minutes=None):
    if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 50:
        raise ValueError("limit must be between 1 and 50")
    if max_minutes is not None and (not math.isfinite(max_minutes) or max_minutes <= 0):
        raise ValueError("max_minutes must be a finite positive number")
    query = list(dict.fromkeys(canonical(x, aliases) for x in ingredients if normalized_text(x)))
    if not query or len(query) > 50:
        raise ValueError("Provide between 1 and 50 comma-separated ingredients")
    slots = ",".join("?" for _ in query)
    known = {row[0] for row in connection.execute(f"SELECT name FROM ingredients WHERE name IN ({slots})", query)}
    time_filter = "AND r.total_minutes IS NOT NULL AND r.total_minutes <= ?" if max_minutes is not None else ""
    parameters = [*query, *([max_minutes] if max_minutes is not None else []), limit]
    rows = connection.execute(f"""
        SELECT r.payload, COUNT(*) AS matched, r.ingredient_count - COUNT(*) AS missing
        FROM ingredients i JOIN recipe_ingredients ri ON ri.ingredient_id=i.id
        JOIN recipes r ON r.id=ri.recipe_id
        WHERE i.name IN ({slots}) {time_filter}
        GROUP BY r.id
        ORDER BY matched DESC, missing ASC, r.total_minutes IS NULL, r.total_minutes ASC, r.id ASC
        LIMIT ?
    """, parameters).fetchall()
    results = []
    for payload, matched, missing in rows:
        record = json.loads(payload)
        # Retain the source list, but show each ingredient type once in summaries.
        unique_names = {}
        for name in record["ingredient_names"]:
            key = canonical(name, aliases)
            if key:
                unique_names.setdefault(key, name)
        record["matched_ingredients"] = [name for key, name in unique_names.items() if key in known]
        record["missing_ingredients"] = [name for key, name in unique_names.items() if key not in known]
        present = {canonical(x, aliases) for x in record["ingredient_names"]}
        record["unused_query_ingredients"] = [x for x in query if x not in present]
        record["matched_type_count"] = matched
        record["missing_type_count"] = missing
        results.append(record)
    return {"query_ingredients": query, "unrecognized_ingredients": [x for x in query if x not in known],
            "max_minutes": max_minutes, "results": results,
            "matching_scope": "ingredient types only; quantities, substitutions and allergy safety are not verified"}
