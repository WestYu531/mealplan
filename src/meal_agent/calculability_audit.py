"""Repeatable eligibility audit over original quantities; no inferred units/forms."""
from collections import Counter
from decimal import Decimal
from fractions import Fraction
from functools import lru_cache
import hashlib
import heapq
import json
import re
import unicodedata

from .data_prep import clean_text, positive_integer

FRACTIONS = {'¼': '1/4', '½': '1/2', '¾': '3/4', '⅐': '1/7', '⅑': '1/9', '⅒': '1/10',
    '⅓': '1/3', '⅔': '2/3', '⅕': '1/5', '⅖': '2/5', '⅗': '3/5', '⅘': '4/5',
    '⅙': '1/6', '⅚': '5/6', '⅛': '1/8', '⅜': '3/8', '⅝': '5/8', '⅞': '7/8'}
AMOUNT = re.compile(r'(?P<n>(?:\d+\s+\d+/\d+|\d+/\d+|\d+(?:\.\d+)?|\.\d+))\s*(?P<u>[a-z][a-z .]*|)$')


def normalized(value): return clean_text(value).casefold()


def fraction_text(value):
    if not isinstance(value, str): return ''
    for character, fraction in FRACTIONS.items(): value = value.replace(character, ' ' + fraction + ' ')
    return ' '.join(unicodedata.normalize('NFKC', value).replace('⁄', '/').strip().casefold().split())


@lru_cache(maxsize=65536)
def amount_parts(value):
    text = fraction_text(value)
    if not text: return 'missing', None, None
    match = AMOUNT.fullmatch(text)
    if not match: return 'unresolved', None, None
    try:
        parts = match['n'].split()
        number = sum((Fraction(p) for p in parts), Fraction(0))
        if number <= 0: return 'unresolved', None, None
    except (ValueError, ZeroDivisionError): return 'unresolved', None, None
    return 'number', number, match['u'].strip().rstrip('.')


class Auditor:
    def __init__(self, foods, policy):
        self.policy = policy; self.foods = foods
        if policy.get('schema_version') != 'calculability-audit-1': raise ValueError('Unknown audit policy.')
        self.profiles = {}
        for key, food in foods.items():
            # Identity comes from the full reference description, not a generic alias.
            label = normalized(food['label'])
            if label in self.profiles: raise ValueError('Duplicate exact profile label.')
            if food.get('state') not in ['raw', 'dry', 'as_sold'] or not food.get('fdc_id'):
                raise ValueError('Profile has no confirmed input state or FDC reference.')
            self.profiles[label] = key
        self.reason_counts = Counter(); self.primary_counts = Counter(); self.status_counts = Counter()
        self.quantity_kinds = Counter(); self.unknown_foods = Counter(); self.numeric_tokens = Counter()
        self.tier_status_counts = Counter()
        self.stage_counts = Counter({k: 0 for k in ['1_ingredients_present', '2_equal_original_list_lengths',
            '3_all_positive_quantities_parseable', '4_valid_servings', '5_instructions_present',
            '6_explicit_mass_for_every_ingredient', '7_exact_full_profiles']}); self.rows = 0; self.samples = {}; self.records_digest = hashlib.sha256()

    def quantity(self, value):
        kind, amount, unit = amount_parts(value if isinstance(value, str) else '')
        if kind != 'number': return {'kind': kind, 'grams': None, 'unit': None}
        if not unit: return {'kind': 'unit_missing', 'grams': None, 'unit': None}
        if unit in self.policy['mass_units_grams']:
            mass = Decimal(amount.numerator) / Decimal(amount.denominator) * Decimal(self.policy['mass_units_grams'][unit])
            return {'kind': 'mass_explicit', 'grams': format(mass, 'f'), 'unit': unit}
        if unit in self.policy['volume_units']: return {'kind': 'volume_explicit', 'grams': None, 'unit': unit}
        if unit in self.policy['count_units']: return {'kind': 'count_explicit', 'grams': None, 'unit': unit}
        return {'kind': 'unresolved', 'grams': None, 'unit': unit}

    def classify(self, raw):
        parts = raw.get('RecipeIngredientParts'); quantities = raw.get('RecipeIngredientQuantities')
        parts = parts if isinstance(parts, list) else []
        quantities = quantities if isinstance(quantities, list) else []
        parsed = [self.quantity(x) for x in quantities]
        problems = set()
        if not parts: problems.add('missing_ingredients')
        if any(not clean_text(x) for x in parts): problems.add('blank_ingredient')
        if len(parts) != len(quantities): problems.add('ingredient_quantity_count_mismatch')
        if not quantities or any(q['kind'] == 'missing' for q in parsed): problems.add('missing_quantity')
        if any(q['kind'] == 'unresolved' for q in parsed): problems.add('unresolved_quantity')
        if positive_integer(raw.get('RecipeServings')) is None: problems.add('invalid_servings')
        instructions = raw.get('RecipeInstructions')
        if not isinstance(instructions, list) or not instructions or any(not clean_text(x) for x in instructions):
            problems.add('missing_instructions')
        kind_reason = {'unit_missing': 'quantity_unit_missing', 'volume_explicit': 'volume_requires_food_specific_mass',
            'count_explicit': 'count_requires_edible_mass'}
        problems.update(kind_reason[q['kind']] for q in parsed if q['kind'] in kind_reason)
        ids = [self.profiles.get(normalized(x)) for x in parts]
        if any(key is None for key in ids): problems.add('food_profile_not_exact')
        reasons = [r for r in self.policy['reason_order'] if r in problems]
        if problems & set(self.policy['structural_blockers']): status = 'not_supported_by_current_rules'
        elif problems: status = 'needs_source_review'
        else: status = 'standardization_candidate'
        structural = ['missing_ingredients', 'blank_ingredient', 'ingredient_quantity_count_mismatch', 'missing_quantity',
            'unresolved_quantity', 'invalid_servings', 'missing_instructions']
        stages = [not problems.intersection(structural[:2]), not problems.intersection(structural[2:3]),
            not problems.intersection(structural[3:5]), 'invalid_servings' not in problems,
            'missing_instructions' not in problems, bool(parsed) and all(q['kind'] == 'mass_explicit' for q in parsed),
            bool(ids) and all(ids)]
        running = True
        stage_labels = ['1_ingredients_present', '2_equal_original_list_lengths', '3_all_positive_quantities_parseable',
            '4_valid_servings', '5_instructions_present', '6_explicit_mass_for_every_ingredient', '7_exact_full_profiles']
        for key, passed in zip(stage_labels, stages):
            running = running and passed
            if running: self.stage_counts[key] += 1
        identifier = positive_integer(raw.get('RecipeId'))
        if identifier is None: raise ValueError('A retained record has an invalid raw ID.')
        record = {'recipe_id': f'foodcom:{identifier}', 'status': status, 'primary_reason': reasons[0] if reasons else 'none',
            'reason_codes': reasons, 'ingredient_count': len(parts), 'quantity_count': len(quantities),
            'explicit_mass_count': sum(q['kind'] == 'mass_explicit' for q in parsed),
            'unit_missing_count': sum(q['kind'] == 'unit_missing' for q in parsed),
            'unmapped_food_count': ids.count(None), 'servings': positive_integer(raw.get('RecipeServings')),
            'lunch_candidate': raw.get('_retained_lunch_candidate'), 'precise_calculation_ready': False}
        self.rows += 1; self.status_counts[status] += 1; self.reason_counts.update(reasons); self.primary_counts[record['primary_reason']] += 1
        tier = 'lunch_candidate' if record['lunch_candidate'] is True else 'other_retrieval' if record['lunch_candidate'] is False else 'tier_unspecified'
        self.tier_status_counts[(tier, status)] += 1
        self.quantity_kinds.update(q['kind'] for q in parsed)
        self.unknown_foods.update(normalized(x) for x, key in zip(parts, ids) if key is None)
        self.numeric_tokens.update(clean_text(x) for x, q in zip(quantities, parsed) if q['kind'] == 'unit_missing')
        self.records_digest.update((json.dumps(record, sort_keys=True, ensure_ascii=False, separators=(',', ':')) + '\n').encode())
        buckets = [('status:' + status, self.policy['samples_per_status']),
            ('primary:' + record['primary_reason'], self.policy['samples_per_primary_reason'])]
        for bucket, limit in buckets:
            score = int(hashlib.sha256(f"{self.policy['sample_seed']}|{bucket}|{record['recipe_id']}".encode()).hexdigest(), 16)
            heap = self.samples.setdefault(bucket, [])
            if len(heap) < limit or score < -heap[0][0]:
                slug = re.sub(r'[^a-z0-9]+', '-', normalized(raw.get('Name'))).strip('-') or 'recipe'
                detail = {**record, 'title': raw.get('Name'), 'source_category': raw.get('RecipeCategory'),
                    'source_url': f'https://www.food.com/recipe/{slug}-{identifier}',
                    'source_url_status': 'constructed_from_id_not_checked', 'raw_servings': raw.get('RecipeServings'), 'raw_ingredient_names': parts, 'raw_quantities': quantities,
                    'instructions': instructions, 'quantity_analysis': parsed, 'exact_profile_ids': ids,
                    'pairing_status': 'original_arrays_not_source_verified',
                    'manual_review': {'status': 'not_reviewed', 'reviewer': '', 'notes': '', 'source_evidence': ''}}
                entry = (-score, record['recipe_id'], detail)
                if len(heap) < limit: heapq.heappush(heap, entry)
                else: heapq.heapreplace(heap, entry)
        return record

    def report(self):
        return {'schema_version': self.policy['schema_version'], 'retained_records_audited': self.rows,
            'statuses': {s: self.status_counts[s] for s in self.policy['statuses']},
            'status_by_retrieval_tier': {tier: {status: self.tier_status_counts[(tier, status)] for status in self.policy['statuses']}
                for tier in ['lunch_candidate', 'other_retrieval', 'tier_unspecified']},
            'reason_counts_overlapping': dict(sorted(self.reason_counts.items())),
            'primary_reason_counts_exclusive': dict(sorted(self.primary_counts.items())),
            'quantity_kind_counts': dict(sorted(self.quantity_kinds.items())),
            'sequential_stage_survivors': dict(sorted(self.stage_counts.items())),
            'top_unmapped_source_names': self.unknown_foods.most_common(40),
            'top_unitless_quantity_tokens': self.numeric_tokens.most_common(20),
            'canonical_record_stream_sha256': self.records_digest.hexdigest(),
            'samples': {k: [r[2] for r in sorted(v, key=lambda r: (-r[0], r[1]))] for k, v in sorted(self.samples.items())},
            'human_reviews_completed': 0, 'activated_recipes': 0, 'model_calls': 0}
