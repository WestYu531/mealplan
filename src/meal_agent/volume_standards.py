"""Food-specific source estimates. Never treat volume as generic water mass."""
from fractions import Fraction
from functools import lru_cache
from pathlib import Path
import json,re
from .count_standards import catalog_digest,decimal_text


def identity(text):
    # Token order/commas may move; identity and preparation tokens are retained.
    # Only culinary adverbs and dividing instructions may be removed.
    tokens=re.findall(r'[a-z0-9]+',text.casefold())
    return ' '.join(sorted(t for t in tokens if t not in {'finely','coarsely','fresh','freshly','divided'}))


class VolumeNutrition:
    def __init__(self,table):
        if table['schema_version']!='volume-nutrition-standards-1' or table['catalog_sha256']!=catalog_digest(table):
            raise ValueError('Invalid volume standard checksum/version')
        self.table=table;self.aliases={}
        for r in table['rules']:
            for a in r['aliases']:
                k=identity(a)
                if k in self.aliases and self.aliases[k]['id']!=r['id']:raise ValueError('Ambiguous food alias: '+a)
                self.aliases[k]=r
        self.units={u:Fraction(v) for u,v in table['volume_ml'].items()}

    @classmethod
    def load(cls,root):return cls(json.loads((Path(root)/'config/volume_weight_standards.json').read_text()))

    @lru_cache(maxsize=131072)
    def match(self,text):return self.aliases.get(identity(text))

    def convert(self,line):
        if line['kind'] not in {'volume','mass'} or not line['quantity_clue']:
            return {'status':'not_applicable','reason':'not_definite_volume_or_direct_mass'}
        rule=self.match(line['food_text'])
        if rule is None:return {'status':'unresolved','reason':'food_or_preparation_not_in_standard'}
        unit=line['unit'];evidence=None;derived=False
        if line['kind']=='mass':
            mass=line['source_input_mass_g_rational']
            if mass is None:return {'status':'unresolved','reason':'source_mass_missing'}
            grams=Fraction(mass);basis='source_input_mass_with_food_form_reference'
        else:
            if unit not in self.units:return {'status':'unresolved','reason':'volume_unit_not_supported'}
            portions=rule['resolved_portions'];base_unit=unit if unit in portions else ('cup' if 'cup' in portions else next(iter(portions)))
            evidence=portions[base_unit];derived=unit!=base_unit
            grams=Fraction(line['quantity_rational'])*Fraction(evidence['grams_per_unit_rational'])*self.units[unit]/self.units[base_unit]
            basis='USDA_same_unit_portion' if not derived else 'food_specific_portion_scaled_with_project_volume_convention'
            evidence={**evidence,'base_unit':base_unit,'input_unit':unit,'scale_rational':str(self.units[unit]/self.units[base_unit])}
        assert grams>0
        nutrients={k:decimal_text(grams*Fraction(v)/100) for k,v in rule['reference_nutrients']['per_100g'].items()}
        return {'status':'reference_nutrition_estimate_available','standard_id':rule['id'],'fdc_id':rule['fdc_id'],
            'reference_description':rule['expected_description'],'reference_url':rule['reference_url'],
            'grams_estimate_rational':str(grams),'grams_estimate':decimal_text(grams),'basis':basis,
            'weight_is_estimate':line['kind']=='volume','food_profile_is_reference_estimate':True,
            'portion_evidence':evidence,'volume_convention_applied':derived,
            'nutrition_estimate':nutrients,'reference_nutrients':rule['reference_nutrients'],
            'assumption':rule['assumption'],'measured_edible_mass':False}
