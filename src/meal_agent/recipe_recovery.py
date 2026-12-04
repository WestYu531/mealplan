"""Traceable unit normalization and strict comparison of source recipe variants."""
from decimal import Decimal
from fractions import Fraction
from functools import lru_cache
import hashlib
import html
import re

from .allrecipes_audit import NUMBER
from .calculability_audit import fraction_text
from .recipenlg_audit import title_key

PREFIX = re.compile(r'^(' + NUMBER + r')(?=\s|[a-z(.]|$)\s*(.*)$')
VAGUE = re.compile(r'\b(?:to taste|as needed|as desired|optional)\b')
ALTERNATIVE = re.compile(r'\bor\b')
RANGE = re.compile(r'^\d+(?:\.\d+)?\s*(?:[-–]|to\b)\s*\d')


def fraction(value):
    try:
        return sum((Fraction(x) for x in fraction_text(value).split()), Fraction(0))
    except (ValueError, ZeroDivisionError):
        return None


def methods_digest(steps):
    text = ' '.join(html.unescape(' '.join(steps)).casefold().split())
    return hashlib.sha256(text.encode()).hexdigest()


def unique_subsequence(partial, complete):
    """Return source-name positions only if earliest/latest mappings coincide."""
    if not partial or len(partial)>=len(complete):
        return None
    first=[]
    cursor=0
    for name in partial:
        while cursor<len(complete) and complete[cursor]!=name:
            cursor+=1
        if cursor==len(complete):
            return None
        first.append(cursor)
        cursor+=1
    last=[]
    cursor=len(complete)-1
    for name in reversed(partial):
        while cursor>=0 and complete[cursor]!=name:
            cursor-=1
        if cursor<0:
            return None
        last.append(cursor)
        cursor-=1
    return first if first==list(reversed(last)) else None


class Recovery:
    def __init__(self, policy, screen_policy):
        self.policy = policy
        aliases = {a:unit for unit, words in policy['unit_aliases'].items() for a in words}
        self.aliases = aliases
        self.unit_pattern = re.compile(r'^(' + '|'.join(re.escape(a) for a in sorted(aliases,key=lambda x:(-len(x),x))) + r')(?!\w)\.?\s*(.*)$')
        self.package = re.compile(r'^\((' + NUMBER + r')\s*([a-z .]+)\)\s*(.*)$')
        self.ordinary = set(screen_policy['ordinary_seasoning_whitelist'])
        self.qualifier = re.compile(screen_policy['qualifier_prefix_pattern'])
        self.high = re.compile(screen_policy['high_impact_pattern'])
        self.mass_units = {unit:Fraction(value) for unit,value in policy['mass_grams'].items()}
        self.volumes = set(policy['volume_units'])

    def unit(self, text):
        match = self.unit_pattern.fullmatch(text)
        return (self.aliases[match[1]],match[1],match[2]) if match else (None,None,text)

    @lru_cache(maxsize=131072)
    def line(self, raw):
        text = fraction_text(raw)
        amount = None
        unit = None
        alias = None
        food = text
        kind = 'unquantified'
        gross = None
        mass = None
        ambiguous = False
        matched = PREFIX.fullmatch(text)
        if matched and not RANGE.search(text):
            amount = fraction(matched[1])
            rest = matched[2]
            if amount is None or amount <= 0:
                kind = 'invalid_quantity'
            elif re.match(r'^(?:[-–]|to\b)',rest):
                kind = 'range_or_alternative'
            else:
                packaged = self.package.fullmatch(rest)
                if packaged:
                    package_amount = fraction(packaged[1])
                    package_unit = self.aliases.get(packaged[2].strip().rstrip('.'))
                    outer_unit, outer_alias, outer_food = self.unit(packaged[3])
                    if package_amount and package_amount > 0 and package_unit in self.mass_units and outer_unit in self.policy['package_units']:
                        unit = package_unit
                        alias = packaged[2].strip()
                        food = outer_food
                        kind = 'package_mass'
                        gross = amount * package_amount * self.mass_units[unit]
                if kind != 'package_mass':
                    unit,alias,food = self.unit(rest)
                    if unit in self.mass_units:
                        kind = 'mass'
                        mass = amount * self.mass_units[unit]
                    elif unit in self.volumes:
                        kind = 'volume'
                    elif unit:
                        kind = 'count'
                    else:
                        kind = 'count_or_unit_unspecified'
                        ambiguous_match = re.match(r'^([t])\.?\s+(.+)$',rest)
                        if ambiguous_match:
                            ambiguous = True
                            food = ambiguous_match[2]
        elif RANGE.search(text):
            kind = 'range_or_alternative'
        vague = bool(VAGUE.search(text))
        alternative = bool(ALTERNATIVE.search(text))
        food_role = re.sub(r'\([^)]*\)','',food).split(',')[0].strip()
        food_role = VAGUE.sub('',food_role).strip()
        while self.qualifier.match(food_role):
            food_role = self.qualifier.sub('',food_role,count=1)
        role = 'ordinary' if food_role in self.ordinary else 'high_impact' if self.high.search(food_role) else 'core'
        known = kind in ('mass','package_mass','volume','count','count_or_unit_unspecified') and bool(food) and not ambiguous and not vague and not alternative
        if not known:
            mass = gross = None
        # Fractions remain exact. No food-specific density or edible yield is inferred.
        return {'raw_line':raw,'normalized_line':text,'quantity_rational':str(amount) if amount is not None else None,
                'unit':unit,'unit_alias':alias,'kind':kind,'food_text':food,'role':role,
                'quantity_clue':bool(known),'unit_ambiguous':ambiguous,'vague_or_optional':vague,'alternative':alternative,
                'source_input_mass_g_rational':str(mass) if mass is not None else None,
                'package_gross_mass_g_rational':str(gross) if gross is not None else None,
                'edible_mass_g':None,'nutrient_profile_id':None}

    def identity(self, text):
        text = fraction_text(text)
        # Do not discard parenthetical forms or size/fat qualifiers.
        tokens = re.findall(r'[a-z0-9]+',text)
        drop = set(self.policy['identity_preparation_words'])
        return ' '.join(self.policy['identity_inflections'].get(x,x) for x in tokens if x not in drop)

    def recipe(self, lines):
        parsed = [self.line(line) for line in lines]
        core = [x for x in parsed if x['role']=='core']
        high = [x for x in parsed if x['role']=='high_impact']
        return {'core_quantity_clues':bool(core) and all(x['quantity_clue'] for x in core),
                'core_units_recognized':bool(core) and all(x['quantity_clue'] and x['unit'] for x in core),
                'core_explicit_input_mass':bool(core) and all(x['quantity_clue'] and x['kind']=='mass' for x in core),
                'unknown_high_impact':any(not x['quantity_clue'] for x in high),
                'ambiguous_unit_lines':sum(x['unit_ambiguous'] for x in parsed),
                'source_input_mass_lines':sum(x['source_input_mass_g_rational'] is not None for x in parsed),
                'package_gross_mass_lines':sum(x['package_gross_mass_g_rational'] is not None for x in parsed),
                'parsed_lines':parsed}

    def compare(self, title, lines, ref, legacy=False, steps=None):
        """Never align unequal reference name/quantity arrays by index."""
        result={'source':ref['source'],'reference_row':ref['row'],'status':'title_mismatch',
                'servings':ref['servings'],'method_text_exact':methods_digest(steps or [])==ref.get('method_hash'),
                'ingredient_identity_agrees':False,'numeric_quantities_agree':False,'fraction_damage_proposals':[],
                'partial_reference_names_recovered':False,'known_reference_name_positions':None}
        if title_key(title) != ref['title_key']:
            return result
        parsed = [self.line(x) for x in lines]
        if ref['kind']=='food_names':
            identities=[self.identity(x) for x in ref['ingredients']]
            reference_parsed=None
        else:
            reference_parsed=[self.line(x) for x in ref['ingredients']]
            identities=[self.identity(x['food_text']) for x in reference_parsed]
        observed=[self.identity(x['food_text']) for x in parsed]
        if observed != identities or any(not x for x in identities):
            positions=unique_subsequence(identities,observed) if reference_parsed is None and all(identities) else None
            if positions is None:
                result['status']='ingredient_identity_mismatch'
                return result
            if len(ref['quantities'])!=len(lines):
                result['status']='partial_names_full_quantity_count_mismatch'
                return result
            if not result['method_text_exact']:
                result['status']='partial_names_methods_differ'
                return result
            result['known_reference_name_positions']=positions
            result['partial_reference_names_recovered']=True
        result['ingredient_identity_agrees']=True
        if reference_parsed is None:
            if len(ref['quantities']) != len(lines):
                result['status']='reference_quantity_alignment_unavailable'
                return result
            quantities=[fraction(x) for x in ref['quantities']]
        else:
            quantities=[Fraction(x['quantity_rational']) if x['quantity_rational'] is not None else None for x in reference_parsed]
        for i,(line,wanted) in enumerate(zip(parsed,quantities)):
            actual=Fraction(line['quantity_rational']) if line['quantity_rational'] is not None else None
            if actual is None or wanted is None or actual<=0 or wanted<=0:
                result['status']='numeric_quantity_unavailable'
                return result
            if not line['quantity_clue']:
                result['status']='quantity_semantics_unresolved'
                return result
            if reference_parsed is not None:
                reference=reference_parsed[i]
                if not reference['quantity_clue']:
                    result['status']='quantity_semantics_unresolved'
                    return result
                if line['kind']=='mass' and reference['kind']=='mass':
                    actual=Fraction(line['source_input_mass_g_rational'])
                    wanted=Fraction(reference['source_input_mass_g_rational'])
                elif line['unit'] != reference['unit']:
                    result['status']='unit_conflict'
                    return result
                elif line['kind']=='package_mass' and reference['kind']=='package_mass':
                    if line['package_gross_mass_g_rational']!=reference['package_gross_mass_g_rational']:
                        result['status']='package_size_conflict'
                        return result
            if actual!=wanted:
                # Only propose restoration for a known legacy slash-loss shape.
                if legacy and reference_parsed is None and wanted.denominator!=1 and str(actual)==str(wanted.numerator)+str(wanted.denominator):
                    result['fraction_damage_proposals'].append({'line_index':i,'observed':str(actual),'reference':str(wanted),'action':'review_source_backed_fraction_restoration'})
                else:
                    result['status']='numeric_quantity_conflict'
                    return result
        if result['fraction_damage_proposals']:
            result['status']='legacy_fraction_repair_proposed'
        else:
            result['status']='partial_names_and_full_quantity_sequence_agree' if result['partial_reference_names_recovered'] else 'ordered_identity_and_numeric_quantities_agree'
            result['numeric_quantities_agree']=True
        return result
