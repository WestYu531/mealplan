"""Local recipe discovery boundary; never publish a raw recipe as a measured plan."""
import json
import math
import os
from pathlib import Path
import subprocess
import sys
import time
from urllib.parse import urlparse

from .corpus_retrieval import open_index, metadata, filter_options, search

SOURCE_ROOT = Path(__file__).resolve().parents[2]
METHODS = ['bm25', 'ingredients', 'semantic', 'hybrid']


class DiscoveryUnavailable(ValueError):
    pass


def capabilities(root):
    root = Path(root)
    from .planning_repository import available as source_available
    if source_available(root):
        from .planning_discovery import capabilities as source_capabilities
        return source_capabilities(root)
    path = root / 'indexes/corpus-v1/lexical.sqlite'
    if not path.is_file(): return {'available': False, 'methods': [], 'recipe_count': 0}
    connection = open_index(path)
    try: build = metadata(connection)
    finally: connection.close()
    executable = root / '.venv-retrieval' / ('Scripts/python.exe' if os.name == 'nt' else 'bin/python')
    manifest = root / 'indexes/corpus-v1/semantic-potion8m-v1/manifest.json'
    policy_file = root / 'config/corpus_semantic_policy.json'
    semantic = False
    if executable.is_file() and manifest.is_file() and policy_file.is_file():
        policy = json.loads(policy_file.read_text())
        model = root / 'indexes/corpus-v1/models/potion-base-8M' / policy['model_revision']
        semantic = (model / 'model.safetensors').is_file() and (model / 'tokenizer.json').is_file()
    return {'available': True, 'methods': METHODS if semantic else METHODS[:2],
        'recipe_count': build['recipe_count'], 'lunch_candidate_count': build['lunch_candidate_count']}


def validate_request(root, request):
    allowed = {'query', 'method', 'ingredients', 'required', 'excluded', 'limit', 'lunch_only', 'max_minutes', 'category'}
    if not isinstance(request, dict) or set(request) - allowed: raise ValueError('Invalid recipe-search request.')
    if request.get('method', 'bm25') not in METHODS: raise ValueError('Unknown search method.')
    connection = open_index(Path(root) / 'indexes/corpus-v1/lexical.sqlite')
    try:
        build = metadata(connection)
        options = {k: v for k, v in request.items() if k not in ['query', 'method']}
        normalized = filter_options(build, request.get('query', ''), **options)
    finally: connection.close()
    return build, normalized


def validate_response(response, request, build, normalized):
    if not isinstance(response, dict) or response.get('method') != request.get('method', 'bm25'):
        raise DiscoveryUnavailable('Recipe search returned an invalid response. Your plans are retained.')
    if response.get('corpus_input_sha256') != build['corpus_input_sha256']:
        raise DiscoveryUnavailable('Recipe data versions do not match. Rebuild the search indexes.')
    rows = response.get('results')
    if not isinstance(rows, list) or len(rows) > request.get('limit', 5): raise DiscoveryUnavailable('Invalid result count.')
    inventory, required, excluded, _, _ = normalized
    expected_filters = {'lunch_only': request.get('lunch_only', True), 'max_reported_minutes': request.get('max_minutes'),
        'required_exact_ingredients': required, 'excluded_source_text_terms': excluded, 'source_category': request.get('category')}
    if response.get('filters') != expected_filters: raise DiscoveryUnavailable('Recipe search did not retain the requested filters.')
    seen = set()
    for row in rows:
        if (not isinstance(row, dict) or row.get('recipe_id') in seen or not row.get('recipe_id')
                or row.get('capability_tier') != 'retrieval_only'
                or any(row.get(k) is not False for k in ['precise_calculation_ready', 'nutrition_verified', 'ingredient_quantities_verified', 'meal_prep_reviewed'])
                or not isinstance(row.get('title'), str) or not isinstance(row.get('ingredient_names'), list)
                or not isinstance(row.get('instructions'), list) or not isinstance(row.get('source_attribution'), dict)
                or not isinstance(row.get('quality_flags'), list)
                or not isinstance(row.get('canonical_ingredient_names'), list)
                or isinstance(row.get('score'), bool) or not isinstance(row.get('score'), (int, float))
                or not math.isfinite(row['score'])):
            raise DiscoveryUnavailable('Unverified recipe data cannot become a measured plan.')
        seen.add(row['recipe_id'])
        url = urlparse(row.get('source_url', ''))
        if url.scheme != 'https' or url.hostname != 'www.food.com' or row.get('source_url_status') != 'constructed_from_id_not_checked':
            raise DiscoveryUnavailable('A source link or its verification status is invalid.')
        if not set(required) <= set(row.get('canonical_ingredient_names', [])):
            raise DiscoveryUnavailable('A required ingredient was not retained.')
        if request.get('lunch_only', True) and not row.get('lunch_candidate'): raise DiscoveryUnavailable('Lunch filter was not retained.')
        if request.get('max_minutes') is not None and not (row.get('total_minutes') is not None and 0 < row['total_minutes'] <= request['max_minutes']):
            raise DiscoveryUnavailable('Reported-time filter was not retained.')
        if request.get('category') and row.get('category') != request['category']: raise DiscoveryUnavailable('Category filter was not retained.')
    return response


def execute_search(root, request):
    """One local operation per submitted request; semantic failures never retry lexically."""
    started = time.monotonic()
    root = Path(root).resolve()
    from .planning_repository import available as source_available
    if source_available(root):
        from .planning_discovery import search as source_search
        response=source_search(root,request)
        for row in response["results"]:
            url=urlparse(row["source_url"])
            if url.scheme not in {"https","http"} or not url.hostname or url.username or url.password:raise DiscoveryUnavailable("Invalid original source URL.")
        return response
    build, normalized = validate_request(root, request)
    method = request.get('method', 'bm25')
    if method in ['semantic', 'hybrid']:
        if method not in capabilities(root)['methods']:
            raise DiscoveryUnavailable('This search method is not ready on this installation. Choose keyword matching or set up the local semantic index.')
        executable = root / '.venv-retrieval' / ('Scripts/python.exe' if os.name == 'nt' else 'bin/python')
        environment = {k: v for k, v in os.environ.items() if k in ['PATH', 'LANG', 'LC_ALL', 'SYSTEMROOT', 'TEMP', 'TMP', 'TMPDIR']}
        environment.update(HF_HUB_OFFLINE='1', HF_HUB_DISABLE_TELEMETRY='1', PYTHONNOUSERSITE='1', PYTHONUTF8='1')
        try:
            process = subprocess.run([str(executable), str(SOURCE_ROOT / 'scripts/discovery_worker.py'), '--root', str(root)],
                input=json.dumps(request, ensure_ascii=False), capture_output=True, text=True, encoding='utf-8',
                timeout=45, env=environment, cwd=SOURCE_ROOT, check=False)
        except (OSError, subprocess.TimeoutExpired) as exc:
            raise DiscoveryUnavailable('Local semantic search is unavailable or timed out. Your saved plan is unchanged.') from exc
        if len(process.stdout) > 4 * 1024 * 1024:
            raise DiscoveryUnavailable('The search response exceeded its size limit.')
        try: envelope = json.loads(process.stdout)
        except (ValueError, TypeError) as exc: raise DiscoveryUnavailable('Local search returned an incomplete response. Retry this search.') from exc
        if process.returncode != 0 or envelope.get('ok') is not True:
            raise DiscoveryUnavailable('The selected local search method could not run. Check its model and index setup; no fallback was applied.')
        result = envelope['response']
    else:
        connection = open_index(root / 'indexes/corpus-v1/lexical.sqlite')
        try: result = search(connection, **request)
        finally: connection.close()
    validate_response(result, request, build, normalized)
    result['application_elapsed_seconds'] = round(time.monotonic() - started, 6)
    return result
