"""Bounded project doses for one missing minor material quantity.

This is a disclosed recipe adaptation, never recovery of an author's amount.
At least two other measured/reference-mapped material inputs are required.
The prescribed input may contribute at most 20% of estimated batch energy and
20% of input mass. Important unquantified mixtures and deep-frying are excluded.
"""
import copy,re
from fractions import Fraction
from .count_standards import decimal_text

def prescribe(record,resolve):
 inputs=record['ingredients'];missing=[i for i,x in enumerate(inputs) if x['role'] in {'core','high_impact'} and x['nutrition_reference'] is None]
 if len(missing)!=1:return False
 mapped=[x for x in inputs if x['nutrition_reference'] and x['role'] in {'core','high_impact'}]
 if len(mapped)<2:return False
 i=missing[0];x=inputs[i]
 if x['source_measure_kind'] not in {'unquantified'}:return False
 text=x['project_food_text'];plain=re.sub(r'\b(?:to taste|as needed|as desired|some|a little|a bit of)\b','',text,flags=re.I).strip(' ,')
 if not plain or re.search(r'\b(?:or|and|for frying|for deep|garnish|optional|reserved|remaining)\b',plain,re.I):return False
 if re.search(r'\bdeep[ -]?fry', ' '.join(record['instructions_original']),re.I):return False
 choice,line,ref=resolve('100 g '+plain)
 if not ref:return False
 category=(ref['food_category'] or '').casefold();desc=ref['description'].casefold()
 if 'fats and oils' in category:grams=Fraction(10)
 elif any(w in category for w in ['spices','sauces','gravies','soups']):grams=Fraction(15)
 elif 'vegetable' in category or 'fruit' in category:grams=Fraction(100)
 elif 'dairy' in category:grams=Fraction(30)
 elif 'cereal' in category or 'baked' in category:grams=Fraction(30)
 elif any(w in category for w in ['poultry','beef','pork','lamb','finfish','legume','sausage']):grams=Fraction(100)
 else:grams=Fraction(30)
 known_energy=sum(Fraction(y['nutrition_reference']['nutrients']['energy_kcal']) for y in mapped);known_mass=sum(Fraction(y['nutrition_reference']['estimated_edible_grams_rational']) for y in mapped)
 energy=grams*Fraction(ref['per_100g']['energy_kcal'])/100
 if energy/(known_energy+energy)>Fraction(1,5) or grams/(known_mass+grams)>Fraction(1,5):return False
 r=copy.deepcopy(ref);r.update(estimated_edible_grams_rational=str(grams),estimated_edible_grams=decimal_text(grams),nutrients={k:decimal_text(grams*Fraction(v)/100) for k,v in r['per_100g'].items()},weight_basis='bounded_minor_material_project_dose',weight_is_estimate=True,project_rule_version='minor-material-prescription-1',assumptions=r['assumptions']+[f"The author did not specify this quantity. This project version prescribes {decimal_text(grams)} g edible input. It contributes no more than 20% of estimated input energy or mass. This is not an author measurement."])
 x['nutrition_reference']=r;x['quantity_interpretation']=dict(x['quantity_interpretation'],quantity_is_project_estimate=True,missing_source_quantity=True,project_dose_g=decimal_text(grams),choices=x['quantity_interpretation']['choices']+['bounded_minor_material_project_dose_prescription'])
 return True
