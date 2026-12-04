"""Conservative source identity, yield and quantity evidence for RecipeNLG audits.

These helpers do not estimate quantities, merge ingredient lists or qualify recipes.
"""
import ast
from functools import lru_cache
import html
import json
import re
import unicodedata
from urllib.parse import parse_qsl, unquote, urlencode, urlsplit

from .allrecipes_audit import LineAuditor


def string_list(text):
    if not isinstance(text, str) or len(text) > 200000:
        return None
    try:
        result = json.loads(text)
    except (ValueError, TypeError):
        try:
            result = ast.literal_eval(text)
        except (ValueError, SyntaxError, RecursionError):
            return None
    if not isinstance(result, list) or any(not isinstance(x, str) or not x.strip() for x in result):
        return None
    return result


def title_key(text):
    text = unicodedata.normalize('NFKD', html.unescape(text)).casefold()
    return ' '.join(re.findall(r'[a-z0-9]+', text))


def recipe_identity(value):
    """Recognize numeric recipe IDs; retain query-based IDs for other sites."""
    if not isinstance(value, str) or not value.strip():
        return None
    value = html.unescape(value.strip())
    if '://' not in value:
        value = 'https://' + value
    try:
        p = urlsplit(value)
        host = (p.hostname or '').casefold().removeprefix('www.')
        if p.scheme not in ('http', 'https') or '.' not in host or p.username or p.password:
            return None
        path = unquote(p.path).rstrip('/')
        if host == 'allrecipes.com':
            match = re.search(r'/recipe/(\d+)(?:/|$)', path, re.I)
            if match:
                return 'allrecipes:' + str(int(match[1]))
        if host in ('food.com', 'geniuskitchen.com', 'recipezaar.com'):
            match = re.search(r'/recipe/(?:[^/]*[-/])?(\d+)(?:/print)?$', path, re.I)
            if match:
                return 'foodcom:' + str(int(match[1]))
            query = dict(parse_qsl(p.query))
            for key in ('rid', 'recipeid', 'recipeId'):
                if query.get(key, '').isdigit():
                    return 'foodcom:' + str(int(query[key]))
        query = urlencode(sorted((k, v) for k, v in parse_qsl(p.query) if not k.lower().startswith('utm_')))
        return host + path + ('?' + query if query else '')
    except (ValueError, TypeError):
        return None


SERVES = re.compile(r'\b(?:serves|servings\s*[:=]|(?:makes|yields)\s+(?:about\s+)?)\s*(\d{1,3})(?![\d/]|\.\d)', re.I)
MAKES = re.compile(r'\b(?:makes|yields)\s+(?:about\s+)?(\d{1,3})\s+(?:servings|portions)\b', re.I)


def explicit_servings(steps):
    """Only explicit person/serving yields; never infer from ingredient counts."""
    text = ' '.join(steps)
    evidence = []
    for pattern in (SERVES, MAKES):
        for match in pattern.finditer(text):
            if pattern is SERVES and match[0].lower().startswith(('makes', 'yields')):
                # Makes 12 cookies/loaves is not a person-based serving yield.
                continue
            tail = text[match.end():match.end()+20]
            if re.match(r'\s*(?:[-–]|to\b|or\b)', tail, re.I):
                continue
            value = int(match[1])
            if value > 0:
                evidence.append({'value': value, 'text': text[max(0, match.start()-15):match.end()+25]})
    values = {x['value'] for x in evidence}
    return {'servings': next(iter(values)) if len(values) == 1 else None,
            'conflict': len(values) > 1, 'evidence': evidence}


class QuantityScreen:
    """Reuse the existing parser; cache repeated ingredient-line decisions."""
    def __init__(self, source_policy, screen_policy):
        self.parser = LineAuditor(source_policy, {})
        self.ordinary = set(screen_policy['ordinary_seasoning_whitelist'])
        self.qualifier = re.compile(screen_policy['qualifier_prefix_pattern'])
        self.high = re.compile(screen_policy['high_impact_pattern'])
        self.quantified = set(screen_policy['quantified_line_kinds'])

    @lru_cache(maxsize=131072)
    def analyze(self, raw):
        result = self.parser.analyze(raw)
        food = re.sub(r'\([^)]*\)', '', result['food_text']).split(',')[0].strip()
        food = re.sub(r'\b(?:to taste|as needed|as desired|optional)\b', '', food).strip()
        while self.qualifier.match(food):
            food = self.qualifier.sub('', food, count=1)
        role = 'ordinary' if food in self.ordinary else 'high_impact' if self.high.search(food) else 'core'
        known = (result['kind'] in self.quantified and bool(result['food_text'])
                 and not result['alternative'] and not result['vague_or_optional'])
        return role, known, result['kind'], bool(result['recognized_unit'])

    def recipe(self, lines):
        core = []
        unknown_high = False
        explicit_core_units = True
        all_core_mass = True
        recognized_units = 0
        for line in lines:
            role, known, kind, unit = self.analyze(line)
            recognized_units += unit
            if role == 'core':
                core.append(known)
                explicit_core_units = explicit_core_units and known and unit
                all_core_mass = all_core_mass and known and kind in ('mass', 'package_mass')
            elif role == 'high_impact' and not known:
                unknown_high = True
        return {'core_quantity_clues': bool(core) and all(core),
                'core_explicit_units': bool(core) and explicit_core_units,
                'core_mass_or_package': bool(core) and all_core_mass,
                'unknown_high_impact': unknown_high,
                'recognized_unit_lines': recognized_units, 'ingredient_lines': len(lines)}


def joined_servings(key, title, evidence):
    """Reference variants may disagree; ID/title matches are not certification."""
    matches = evidence.get(key, [])
    values = {x[1] for x in matches if x[1] is not None}
    same_title = [x for x in matches if x[0] == title_key(title) and x[1] is not None]
    good = bool(same_title) and len(values) == 1
    return {'id_matched': bool(matches), 'title_and_servings_agree': good,
            'servings': next(iter(values)) if good else None,
            'reference_conflict': len(values) > 1,
            'reference_sources': sorted({x[2] for x in same_title})}
