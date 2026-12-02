"""Full-corpus descriptive analysis, separate from verified recipe arithmetic."""
from array import array
from collections import Counter
import math
import random

from .data_prep import SOURCE_COLUMNS, clean_text, clean_list, nonnegative_number


def missing_raw(value):
    if value is None:
        return True
    if isinstance(value, str):
        return not clean_text(value)
    if isinstance(value, (list, tuple)):
        return not clean_list(value)
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return not math.isfinite(value)
    return False


def raw_profile(path):
    import pyarrow.parquet as pq
    reader = pq.ParquetFile(path)
    counts = Counter()
    numeric_invalid = Counter()
    scanned = 0
    for batch in reader.iter_batches(batch_size=4096, columns=SOURCE_COLUMNS):
        for row in batch.to_pylist():
            scanned += 1
            counts.update(k for k in SOURCE_COLUMNS if missing_raw(row.get(k)))
            for key in ['RecipeId', 'RecipeServings', 'Calories', 'ProteinContent', 'FatContent', 'CarbohydrateContent']:
                if not missing_raw(row.get(key)) and nonnegative_number(row[key]) is None:
                    numeric_invalid[key] += 1
    if scanned != reader.metadata.num_rows:
        raise ValueError('Raw scan is incomplete.')
    return {'rows': scanned,
        'missing_by_field': {k: {'count': counts[k], 'percent': round(100 * counts[k] / scanned, 4) if scanned else None} for k in SOURCE_COLUMNS},
        'nonmissing_invalid_numeric_by_field': dict(numeric_invalid),
        'missing_definition': 'Null, nonfinite numeric, blank text or list with no nonblank string. Zero is not missing.'}


def distribution(values, edges=None):
    import numpy as np
    data = np.asarray(values, dtype=float)
    data = data[np.isfinite(data)]
    result = {'finite_n': int(len(data))}
    if not len(data):
        return {**result, 'min': None, 'median': None, 'p90': None, 'p95': None, 'max': None, 'mean': None, 'histogram': []}
    result.update(min=float(data.min()), median=float(np.median(data)), p90=float(np.percentile(data, 90)),
        p95=float(np.percentile(data, 95)), max=float(data.max()), mean=float(data.mean()))
    bins = list(edges or [])
    if bins:
        if sorted(set(bins)) != bins:
            raise ValueError('Histogram edges must be strictly increasing.')
        all_edges = [-np.inf, *bins, np.inf]
        counts, _ = np.histogram(data, bins=all_edges)
        def text(x):
            return '-inf' if x == -np.inf else 'inf' if x == np.inf else str(x)
        result['histogram'] = [{'lower_inclusive': text(a), 'upper_exclusive': text(b), 'count': int(n)} for a, b, n in zip(all_edges, all_edges[1:], counts)]
    return result


def correlations(features):
    import numpy as np
    columns = {k: np.asarray(v, dtype=float) for k, v in features.items()}
    if len({len(v) for v in columns.values()}) > 1:
        raise ValueError('Feature rows are not aligned.')
    keys = list(columns)
    result = []
    for i, left in enumerate(keys):
        for right in keys[i + 1:]:
            a, b = columns[left], columns[right]
            keep = np.isfinite(a) & np.isfinite(b)
            x, y = a[keep], b[keep]
            n = len(x)
            value = None
            if n >= 3 and np.ptp(x) > 0 and np.ptp(y) > 0:
                candidate = float(np.corrcoef(x, y)[0, 1])
                value = candidate if math.isfinite(candidate) else None
            result.append({'left': left, 'right': right, 'paired_n': int(n), 'pearson_r': value})
    return result


def analyze_clean(path, policy):
    import pyarrow.parquet as pq
    features = {k: array('d') for k in policy['features']}
    categories, ingredients, tags, flags = Counter(), Counter(), Counter(), Counter()
    time_checks = Counter()
    samples = {'lunch_candidate': [], 'other_retrieval': []}
    tier_counts = Counter()
    rng = random.Random(policy['seed'])
    rows = 0
    columns = ['recipe_id', 'title', 'category', 'ingredient_names_normalized', 'instructions', 'tags', 'quality_flags',
        'total_minutes', 'prep_minutes', 'cook_minutes', 'lunch_candidate', 'source_url', 'source_url_status', 'precise_calculation_ready']
    for batch in pq.ParquetFile(path).iter_batches(batch_size=4096, columns=columns):
        for row in batch.to_pylist():
            rows += 1
            if row['precise_calculation_ready'] is not False:
                raise ValueError('Corpus normalization cannot promote recipes to precise calculation.')
            values = {'ingredient_count': len(row['ingredient_names_normalized']), 'step_count': len(row['instructions']),
                'title_chars': len(row['title']), **{k: row[k] for k in ['total_minutes', 'prep_minutes', 'cook_minutes']}}
            for k in features:
                features[k].append(float(values[k]) if values[k] is not None else math.nan)
            categories[row['category'] or '(missing)'] += 1
            ingredients.update(set(row['ingredient_names_normalized']))
            tags.update(set(row['tags']))
            flags.update(set(row['quality_flags']))
            total, prep, cook = (row[k] for k in ['total_minutes', 'prep_minutes', 'cook_minutes'])
            if total is not None and math.isfinite(total):
                time_checks['finite_total'] += 1
                if total == 0: time_checks['zero_total'] += 1
                if total > 1440: time_checks['total_over_one_day'] += 1
                if total > 10080: time_checks['total_over_one_week'] += 1
                if all(v is not None and math.isfinite(v) for v in [prep, cook]):
                    time_checks['total_prep_cook_all_finite'] += 1
                    if total + 0.01 < max(prep, cook): time_checks['total_less_than_prep_or_cook'] += 1
                    if abs(total - prep - cook) > 1: time_checks['total_differs_from_prep_plus_cook_over_one_minute'] += 1
            tier = 'lunch_candidate' if row['lunch_candidate'] else 'other_retrieval'
            tier_counts[tier] += 1
            sample = {'recipe_id': row['recipe_id'], 'title': row['title'], 'category': row['category'],
                'ingredient_names': row['ingredient_names_normalized'], 'step_count': len(row['instructions']),
                'source_url': row['source_url'], 'source_url_status': row['source_url_status'], 'quality_flags': row['quality_flags'],
                'manual_review': {'status': 'not_reviewed', 'is_food_recipe': None, 'is_lunch_candidate': None,
                    'ingredient_method_consistency': None, 'western_style': None, 'reviewer': '', 'notes': ''}}
            size = policy['review_samples_per_tier']
            if len(samples[tier]) < size:
                samples[tier].append(sample)
            else:
                index = rng.randrange(tier_counts[tier])
                if index < size: samples[tier][index] = sample
    if rows != pq.ParquetFile(path).metadata.num_rows:
        raise ValueError('Clean scan is incomplete.')
    return {'rows': rows, 'tier_counts': dict(tier_counts), 'category_counts': dict(categories),
        'top_categories': categories.most_common(policy['top_k']), 'distinct_ingredient_strings': len(ingredients),
        'top_ingredients_by_recipe_frequency': ingredients.most_common(policy['top_k']),
        'top_tags_by_recipe_frequency': tags.most_common(policy['top_k']), 'quality_flags': dict(flags),
        'distributions': {k: distribution(v, policy['histogram_edges'].get(k)) for k, v in features.items()},
        'feature_correlations': correlations(features), 'time_consistency_flags': dict(time_checks), 'review_samples': samples,
        'time_flag_interpretation': 'Descriptive anomalies, not automatic rejection; waiting or marination can differ from prep plus cook.',
        'frequency_interpretation': 'Distinct normalized source strings per recipe; not USDA identities or harmonized food groups.'}


def report_markdown(report):
    clean = report['cleaning']
    counts = clean['counts']
    analysis = report['analysis']
    lines = ['# Full recipe corpus — revised Milestone 2', '', report['scope'], '',
        '## Population and disposition', '', '| Item | Rows |', '|---|---:|']
    lines += [f'| {k} | {v:,} |' for k, v in counts.items()]
    lines += [f"| Rejected / exact deduplicated | {sum(clean['rejected_rows_by_reason'].values()):,} |", '| Promoted to precise calculation | 0 |', '',
        'The course scale reference is descriptive. Having more than 100,000 rows does not establish statistical significance or retrieval accuracy.', '',
        '## Mutually exclusive rejection reasons', '']
    lines += [f'- {k}: {v:,}' for k, v in clean['rejected_rows_by_reason'].items()]
    lines += ['', '## Raw field missingness', '', '| Field | Missing | Percent |', '|---|---:|---:|']
    lines += [f"| {k} | {v['count']:,} | {v['percent']} |" for k, v in report['raw']['missing_by_field'].items()]
    lines += ['', '## Retained quality flags (overlap)', '', '| Flag | Records |', '|---|---:|']
    lines += [f'| {k} | {v:,} |' for k, v in analysis['quality_flags'].items()]
    lines += ['', '## Descriptive features', '', '| Feature | Finite n | Median | P90 | Maximum |', '|---|---:|---:|---:|---:|']
    def fmt(v): return 'unknown' if v is None else f'{v:,.2f}'
    lines += [f"| {k} | {v['finite_n']:,} | {fmt(v['median'])} | {fmt(v['p90'])} | {fmt(v['max'])} |" for k, v in analysis['distributions'].items()]
    lines += ['', '## Top source categories', '', '| Category | Recipes |', '|---|---:|']
    lines += [f'| {k} | {v:,} |' for k, v in analysis['top_categories']]
    lines += ['', '## Pairwise feature correlation', '', '| Left | Right | Pairwise n | Pearson r |', '|---|---|---:|---:|']
    lines += [f"| {r['left']} | {r['right']} | {r['paired_n']:,} | {fmt(r['pearson_r'])} |" for r in analysis['feature_correlations']]
    lines += ['', 'No supervised labels exist. These are feature-to-feature descriptive correlations; no prediction, causal effect or statistical significance is claimed.', '',
        '## Time consistency flags', '']
    lines += [f'- {k}: {v:,}' for k, v in analysis['time_consistency_flags'].items()]
    lines += ['', analysis['time_flag_interpretation'], '', '## Next use', '',
        '- Index the full retained corpus for recipe retrieval; use lunch metadata as an explicit optional filter.',
        '- Retain quantities/nutrients only as unverified source fields. Do not calculate nutrition, inventory or shopping grams from these records.',
        '- Use the independent verified catalog for precise calculation. This build does not modify that catalog.',
        '- The 40 stratified review samples are development audit samples, not held-out retrieval test queries. Manual fields remain unreviewed.', '',
        '## Limits', ''] + ['- ' + s for s in report['policy']['limits']]
    lines += ['', '## Authorship preservation', '',
        f"Source metadata rows: {report['source_provenance']['rows']:,}; duplicate source IDs: {report['source_provenance']['duplicate_source_ids']:,}.",
        'Author ID, author name, source title and publication date are retained in source-provenance.parquet. ' + report['source_provenance']['join_contract'], '', '## Input evidence', '', f"Source SHA-256: `{clean['source_sha256']}`", '',
        f"Source: {report['policy']['source_dataset_url']}", report['policy']['source_attribution'], '']
    return '\n'.join(lines)


def write_source_provenance(path, output):
    """Retain authorship independently of the legacy cleaned schema, without merging IDs."""
    import pyarrow as pa
    import pyarrow.parquet as pq
    from .data_prep import positive_integer
    reader = pq.ParquetFile(path)
    wanted = ['RecipeId', 'Name', 'AuthorId', 'AuthorName', 'DatePublished']
    columns = [k for k in wanted if k in reader.schema_arrow.names]
    if not {'RecipeId', 'Name'} <= set(columns):
        raise ValueError('Source ID/title required for provenance.')
    schema = pa.schema([('raw_row_index', pa.int64()), ('source_recipe_id', pa.int64()),
        ('source_title', pa.string()), ('author_id', pa.int64()), ('author_name', pa.string()),
        ('date_published_source', pa.string())])
    counts = Counter()
    identities = Counter()
    with pq.ParquetWriter(output, schema, compression='zstd') as writer:
        for batch in reader.iter_batches(batch_size=4096, columns=columns):
            rows = []
            for row in batch.to_pylist():
                identifier = positive_integer(row.get('RecipeId'))
                author_id = positive_integer(row.get('AuthorId'))
                author = clean_text(row.get('AuthorName'))
                published = row.get('DatePublished')
                if hasattr(published, 'isoformat'):
                    published = published.isoformat()
                published = clean_text(published)
                rows.append({'raw_row_index': counts['rows'], 'source_recipe_id': identifier,
                    'source_title': clean_text(row.get('Name')), 'author_id': author_id,
                    'author_name': author, 'date_published_source': published})
                counts['rows'] += 1
                if identifier is not None: identities[identifier] += 1
                if not author: counts['author_name_missing'] += 1
                if author_id is None: counts['author_id_missing_or_invalid'] += 1
                if not published: counts['publication_date_missing'] += 1
            writer.write_table(pa.Table.from_pylist(rows, schema=schema))
    return {**dict(counts), 'duplicate_source_ids': sum(v > 1 for v in identities.values()),
        'absent_source_columns': sorted(set(wanted) - set(columns)),
        'join_contract': 'Raw source metadata, including excluded records. Join retained source_recipe_id only when unique; duplicate IDs need row/title review. Do not silently merge authors.'}
