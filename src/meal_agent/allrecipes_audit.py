"""Inspect complete ingredient lines without inventing mass, identity or nutrition."""
import ast
from collections import Counter
from decimal import Decimal, InvalidOperation
import hashlib
import json
import re
from urllib.parse import urlsplit, urlunsplit

from .calculability_audit import fraction_text

NUMBER = r'(?:\d+\s+\d+/\d+|\d+/\d+|\d+(?:\.\d+)?|\.\d+)'
PREFIX = re.compile(r'^(' + NUMBER + r')(?=\s|[a-z(]|$)\s*(.*)$')


def digest_row(row):
    return hashlib.sha256(json.dumps(row, ensure_ascii=False, sort_keys=True, separators=(',', ':')).encode()).hexdigest()


def number(text, integer=False):
    if not isinstance(text, str) or not text.strip(): return None
    text = text.strip()
    if re.fullmatch(r'\d{1,3}(?:,\d{3})+(?:\.\d+)?', text): text = text.replace(',', '')
    try: value = Decimal(text)
    except InvalidOperation: return None
    if not value.is_finite() or value < 0 or integer and (value <= 0 or value != value.to_integral_value()): return None
    return int(value) if integer else value


def source_url(text):
    try:
        parsed = urlsplit(text.strip())
        if parsed.scheme != 'https' or parsed.netloc.casefold() not in ['allrecipes.com', 'www.allrecipes.com'] or parsed.username or parsed.password:
            return None
        return urlunsplit(('https', 'www.allrecipes.com', parsed.path.rstrip('/'), '', ''))
    except (ValueError, AttributeError): return None


def instructions(text):
    if not isinstance(text, str) or not text or len(text) > 100000: return None
    try: result = ast.literal_eval(text)
    except (ValueError, SyntaxError, RecursionError): return None
    if not isinstance(result, list) or not result or any(not isinstance(x, str) or not x.strip() for x in result): return None
    return result


class LineAuditor:
    def __init__(self, policy, foods):
        self.policy = policy
        self.units = sorted([(u, kind) for kind, key in [('mass', 'mass_units'), ('volume', 'volume_units'), ('count', 'count_units')]
            for u in policy[key]], key=lambda x: (-len(x[0]), x[0]))
        self.patterns = [(re.compile(r'^' + re.escape(u) + r'\b\.?\s*(.*)$'), u, kind) for u, kind in self.units]
        self.labels = {f['label'].strip().casefold(): key for key, f in foods.items()}
        self.aliases = {}
        for key, food in foods.items():
            for alias in [key, food['label'], *food.get('aliases', [])]:
                self.aliases.setdefault(alias.strip().casefold(), set()).add(key)
        masses = '|'.join(sorted(map(re.escape, policy['mass_units']), key=len, reverse=True))
        packages = '|'.join(map(re.escape, policy['package_words']))
        self.package = re.compile(r'^\((' + NUMBER + r')\s*(' + masses + r')\)\s*(?:' + packages + r')\b\s*(.*)$')

    def analyze(self, raw):
        text = fraction_text(raw); match = PREFIX.fullmatch(text)
        initial_range = bool(re.match(r'^\d+(?:\.\d+)?\s*[-–]\s*\d', text))
        vague = bool(re.search(r'\b(?:to taste|as needed|as desired|optional)\b', text))
        alternative = bool(re.search(r'\bor\b', text))
        kind = 'range_or_alternative' if initial_range else 'unquantified'; unit = None; food = text
        if match:
            amount, rest = match.groups()
            from fractions import Fraction
            try: positive = sum((Fraction(x) for x in amount.split()), Fraction(0)) > 0
            except (ValueError, ZeroDivisionError): positive = False
            if not positive: kind = 'invalid_quantity'
            elif re.match(r'^(?:-|–|to\b|or\b)', rest): kind = 'range_or_alternative'
            else:
                package = self.package.fullmatch(rest)
                if package:
                    try: valid_package = sum((Fraction(x) for x in package[1].split()), Fraction(0)) > 0
                    except (ValueError, ZeroDivisionError): valid_package = False
                    if valid_package:
                        kind = 'package_mass'; unit = package[2]; food = package[3]
                    else: kind = 'invalid_quantity'
                else:
                    kind = 'count_or_unit_unspecified'; food = rest
                    for pattern, label, candidate in self.patterns:
                        found = pattern.fullmatch(rest)
                        if found:
                            kind = candidate; unit = label; food = found[1]; break
        exact = self.labels.get(food.strip().casefold())
        candidates = sorted(self.aliases.get(food.split(',')[0].strip().casefold(), set()))
        return {'raw_line': raw, 'kind': kind, 'recognized_unit': unit, 'food_text': food,
            'vague_or_optional': vague, 'alternative': alternative,
            'exact_full_profile_id': exact, 'alias_candidate_ids_for_review_only': candidates,
            'edible_grams_verified': False}


def analyze_recipe(row, parser, duplicate_conflict=False):
    text = row.get('ingredients', '')
    lines = [x.strip() for x in text.split(parser.policy['ingredient_separator']) if x.strip()]
    parsed = [parser.analyze(x) for x in lines]
    kinds = Counter(x['kind'] for x in parsed)
    return {'source_url': source_url(row.get('url')), 'title': row.get('title'), 'category': row.get('category'),
        'source_row_sha256': digest_row(row), 'duplicate_source_conflict': duplicate_conflict,
        'servings': number(row.get('servings'), integer=True), 'ingredient_line_count': len(parsed),
        'all_lines_have_food_text': bool(parsed) and all(x['food_text'].strip() for x in parsed),
        'method_text_available': instructions(row.get('instructions_list')) is not None or bool(row.get('directions', '').strip()),
        'instruction_list_valid': instructions(row.get('instructions_list')) is not None,
        'directions_present': bool(row.get('directions', '').strip()),
        'reported_four_macro_fields_valid': all(number(row.get(k)) is not None for k in ['calories', 'protein_g', 'fat_g', 'carbohydrates_g']),
        'at_least_one_recognized_unit': any(x['recognized_unit'] for x in parsed),
        'all_lines_have_recognized_units': bool(parsed) and all(x['recognized_unit'] for x in parsed),
        'all_lines_mass_or_package_mass': bool(parsed) and all(x['kind'] in ['mass', 'package_mass'] for x in parsed),
        'all_lines_explicit_mass_only': bool(parsed) and all(x['kind'] == 'mass' for x in parsed),
        'any_vague_or_optional': any(x['vague_or_optional'] for x in parsed),
        'any_alternative': any(x['alternative'] or x['kind'] == 'range_or_alternative' for x in parsed),
        'any_volume': bool(kinds['volume']), 'any_count_or_unit_unspecified': bool(kinds['count'] or kinds['count_or_unit_unspecified']),
        'all_exact_full_profiles': bool(parsed) and all(x['exact_full_profile_id'] for x in parsed),
        'line_kind_counts': dict(kinds), 'ingredient_analysis': parsed, 'precise_calculation_ready': False}
