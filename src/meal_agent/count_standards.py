"""Uniform, source-recorded count weights authorized for project estimates.

Counts remain counts for inventory. The returned grams are standardized edible
equivalents; original facts, measured mass and confirmed edible mass are distinct.
"""
from decimal import Decimal,localcontext
from fractions import Fraction
from functools import lru_cache
import hashlib
import json
from pathlib import Path
import re
import unicodedata
from .allrecipes_audit import NUMBER
from .calculability_audit import fraction_text

SIZE=re.compile(r'\b(extra[ -]small|extra[ -]large|x[ -]?large|jumbo|small|medium|large|thin)\b')
UNSUPPORTED_FORM=re.compile(r'\b(cooked|boiled|hard[ -]?boiled|fried|scrambled|roasted|baked|canned|frozen|dried|dehydrated|powder|powdered|paste|puree|sauce|concentrate|pickled|smoked|toasted)\b')
MEASURE_WORDS={'clove':'clove','cloves':'clove','head':'head','heads':'head','bunch':'bunch','bunches':'bunch','slice':'slice','slices':'slice','stalk':'stalk','stalks':'stalk','spear':'spear','spears':'spear','sprig':'sprig','sprigs':'sprig','leaf':'leaf','leaves':'leaf','piece':'piece','pieces':'piece'}
MODIFIERS=set('small medium large extra jumbo thin fresh freshly raw whole firm ripe finely coarsely thinly chopped diced minced sliced crushed peeled unpeeled seeded deseeded cored trimmed cut into chunks lightly beaten divided boneless skinless skin removed halved quartered separated juiced zested about'.split())
MASS=re.compile(r'(' + NUMBER + r')\s*(kg|kilograms?|g|grams?|lbs?|pounds?|oz|ounces?)\b')
MASS_G={'g':'1','gram':'1','grams':'1','kg':'1000','kilogram':'1000','kilograms':'1000','lb':'453.59237','lbs':'453.59237','pound':'453.59237','pounds':'453.59237','oz':'28.349523125','ounce':'28.349523125','ounces':'28.349523125'}


def decimal_text(value):
    with localcontext() as c:
        c.prec=32
        x=Decimal(value.numerator)/Decimal(value.denominator)
        return format(x.quantize(Decimal('0.000001')).normalize(),'f')


def catalog_digest(catalog):
    return hashlib.sha256(json.dumps({k:v for k,v in catalog.items() if k!='catalog_sha256'},ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()).hexdigest()


class CountWeights:
    def __init__(self,catalog):
        if catalog.get('schema_version')!='count-weight-standards-1' or catalog.get('catalog_sha256')!=catalog_digest(catalog):
            raise ValueError('Count standard table version/checksum is invalid')
        self.catalog=catalog
        self.rules={r['id']:r for r in catalog['standards']}
        self.aliases={}
        for rule in catalog['standards']:
            for name in rule['aliases']:
                name=self.normal(name)
                if name in self.aliases and self.aliases[name]!=rule['id']:
                    raise ValueError('Ambiguous count-standard food alias: '+name)
                self.aliases[name]=rule['id']

    @classmethod
    def load(cls,root):
        return cls(json.loads((Path(root)/'config/count_weight_standards.json').read_text()))

    @staticmethod
    def normal(text):
        text=''.join(c for c in unicodedata.normalize('NFKD',text.casefold()) if not unicodedata.combining(c))
        return ' '.join(text.replace('-',' ').split())

    @lru_cache(maxsize=131072)
    def _food(self,text):
        text=self.normal(text)
        if UNSUPPORTED_FORM.search(text):
            return None,{'reason':'specific_cooked_or_processed_form_needs_standard'}
        if re.search(r'\bbone in\b|\bskin on\b|\bwith (?:the )?(?:bone|skin)\b',text):
            return None,{'reason':'bone_or_skin_form_needs_specific_standard'}
        main=text.split(',')[0]
        plain=re.sub(r'\([^)]*\)',' ',main)
        # 'Cut into small pieces' describes preparation, not the original item size.
        size_source=re.split(r'\bcut into\b',plain)[0]
        sizes=list(dict.fromkeys(m.group(0).replace('-',' ').replace('xlarge','extra large').replace('x large','extra large').replace(' ','_') for m in SIZE.finditer(size_source)))
        size=sizes[0] if len(sizes)==1 else None
        words=re.findall(r'[a-z]+',plain)
        measures=list(dict.fromkeys(MEASURE_WORDS[w] for i,w in enumerate(words) if w in MEASURE_WORDS and not(w=='leaf' and i>0 and words[i-1]=='flat')))
        if len(measures)>1:
            return None,{'reason':'conflicting_count_measures'}
        factor=Fraction(1)
        if 'dozen' in words:
            factor*=Fraction(self.catalog['dozen_multiplier'])
        if 'halves' in words or 'half' in words:
            factor*=Fraction(self.catalog['half_item_multiplier'])
        def keep_word(i,w):
            return w not in MODIFIERS or (w=='whole' and i+1<len(words) and words[i+1]=='wheat')
        base_words=[w for i,w in enumerate(words) if keep_word(i,w) and w not in ['dozen','half','halves']]
        key=' '.join(base_words)
        identifier=self.aliases.get(key)
        if identifier is None:
            clean=[w for w in base_words if w not in MEASURE_WORDS]
            key=' '.join(clean)
            identifier=self.aliases.get(key)
        if identifier is None and key=='coriander' and (measures or 'fresh' in words):
            identifier='cilantro'
        if identifier is None:
            return None,{'reason':'count_food_not_in_standard_table','identity_text':key}
        rule=self.rules[identifier]
        if re.search(r'\bpeeled\b',text) and rule.get('peeled_rule'):
            rule=self.rules[rule['peeled_rule']]
        if re.search(r'\b(?:juiced|juice of|juice from)\b',text) and rule.get('juice_rule'):
            rule=self.rules[rule['juice_rule']]
        if re.search(r'\bzest(?:ed)?\b',text):
            return None,{'reason':'zest_yield_not_whole_fruit_weight'}
        return rule,{'size':size,'measure_in_food':measures[0] if measures else None,
                     'item_multiplier':str(factor),'peeled':bool(re.search(r'\bpeeled\b',text)),
                     'size_hint_ambiguous':len(sizes)>1}

    def convert(self,line):
        if line['kind'] in ['mass','package_mass']:
            return {'status':'not_count','reason':'explicit_mass_retained'}
        if line['kind'] not in ['count','count_or_unit_unspecified'] or not line['quantity_clue']:
            return {'status':'not_count','reason':'not_a_definite_count'}
        rule,details=self._food(line['food_text'])
        if rule is None:
            return {'status':'unresolved',**details}
        explicit_unit=line.get('unit')
        if explicit_unit=='piece':
            explicit_unit='item'
        measure=explicit_unit or details['measure_in_food']
        if not measure:
            if not rule['implicit']:
                return {'status':'unresolved','reason':'explicit_count_measure_required','standard_id':rule['id']}
            measure=rule.get('implicit_measure',rule['measure'])
        if measure=='item' or measure in rule.get('compatible_measures',[]):
            measure=rule.get('implicit_measure',rule['measure'])
        size=details['size'] or rule['default_size']
        notes=[]
        if measure==rule['measure']:
            weight=rule['weights_by_size'].get(size)
            if weight is None:
                weight=rule['weights_by_size'][rule['default_size']]
                multiplier=Fraction(self.catalog['fallback_size_multipliers'].get(size,'1'))
                per_item=Fraction(weight['grams_per_count_rational'])*multiplier
                notes.append('Project size multiplier '+str(multiplier)+' applied to standard item; not a USDA size-specific portion.')
            else:
                per_item=Fraction(weight['grams_per_count_rational'])
        elif measure in rule['weights_by_measure']:
            weight=rule['weights_by_measure'][measure]
            per_item=Fraction(weight['grams_per_count_rational'])
            if details['size']:
                multiplier=Fraction(self.catalog['fallback_size_multipliers'].get(size,'1'))
                per_item*=multiplier
                notes.append('Project size multiplier '+str(multiplier)+' applied to count measure.')
        else:
            return {'status':'unresolved','reason':'count_measure_not_supported_for_food','standard_id':rule['id'],'measure':measure}
        count=Fraction(line['quantity_rational'])*Fraction(details['item_multiplier'])
        grams=count*per_item
        source_override=False
        weight_matches=list(MASS.finditer(fraction_text(line['raw_line'])))
        if weight_matches:
            if len(weight_matches)!=1:
                return {'status':'unresolved','reason':'multiple_explicit_weight_hints'}
            m=weight_matches[0]
            stated=sum((Fraction(x) for x in m[1].split()),Fraction(0))*Fraction(MASS_G[m[2]])
            raw=line['raw_line'].casefold()
            if re.search(r'\b(?:each|apiece|per (?:piece|item))\b',raw):
                item_count=Fraction(line['quantity_rational'])*(Fraction(self.catalog['dozen_multiplier']) if re.search(r'\bdozen\b',line['food_text']) else 1)
                grams=item_count*stated
            elif re.search(r'\b(?:total|combined)\b',raw) or Fraction(line['quantity_rational'])==1:
                grams=stated
            else:
                return {'status':'unresolved','reason':'explicit_weight_scope_ambiguous'}
            source_override=True
            notes.append('Explicit source weight overrides the project count default; edible basis still follows the stated food form.')
        if not details['size']:
            notes.append('Missing item size uses project default '+rule['default_size']+'.')
        if details['item_multiplier']!='1':
            notes.append('Count multiplier '+details['item_multiplier']+' applied to the standard item definition.')
        if rule.get('assumed_form'):
            notes.append('Project food-form default: '+rule['assumed_form']+'.')
        if weight['source_kind']=='project_count_convention':
            notes.append(weight['reason'])
        profile_usable=not(rule.get('skin_profile') and details['peeled'])
        if not profile_usable:
            notes.append('Count weight supplied; skin/peel-specific nutrition profile remains to be matched.')
        profile=rule['reference_nutrients']
        nutrition=None if profile['missing_macros'] or not profile_usable else {k:decimal_text(grams*Fraction(v)/100) for k,v in profile['per_100g'].items()}
        return {'status':'count_weight_estimate_available','standard_id':rule['id'],'standard_catalog_sha256':self.catalog['catalog_sha256'],
                'count_rational':str(count),'count_measure':measure,'requested_size':details['size'],
                'grams_estimate':decimal_text(grams),'grams_rational':str(grams),'weight_is_estimate':not source_override,
                'mass_basis':'source_stated_input_mass' if source_override else 'standard_count_edible_equivalent_estimate',
                'reference_fdc_id':rule['fdc_id'],'reference_description':rule['reference_description'],
                'reference_url':rule['reference_url'],'portion_evidence':dict(weight),
                'nutrition_estimate':nutrition,'nutrition_basis':'USDA_reference_input_food_estimate' if nutrition is not None else None,
                'assumptions':notes,'raw_line':line['raw_line'],'measured_individual_item':False,
                'inventory_basis':'original_item_count; estimated grams are not a measured gross purchase weight'}
