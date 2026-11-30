"""Human-readable clarification and conflict explanations for M2 edits."""
from .quantified import number, variants

LABELS={'energy_kcal':'Energy','protein_g':'Protein','fat_g':'Fat','carbohydrate_g':'Carbohydrate'}


def target_questions(targets):
    questions=[]
    for macro,bounds in targets.items():
        label=LABELS[macro]
        try:
            values={bound:number(value) for bound,value in bounds.items()}
            if any(value<0 for value in values.values()):
                questions.append(label+' bounds must be nonnegative.')
            elif 'min' in values and 'max' in values and values['min']>values['max']:
                questions.append(label+' minimum exceeds its maximum. Which bound should be corrected?')
        except ValueError:
            questions.append(label+' bounds must be finite numeric amounts.')
    return questions


def explain_conflict(request,catalog):
    foods=catalog['foods']
    label=lambda key:foods[key]['aliases'][0]
    required=set(request.get('required_ingredients',[]))
    excluded=set(request['excluded'])
    overlap=required & excluded
    if overlap:
        return 'The same food is required and excluded: '+', '.join(label(k) for k in sorted(overlap))+'. Remove its inclusion requirement or exclusion.'
    choices=variants(catalog,request)
    available={k for values in choices.values() for meal in values for k in meal['ingredients_g']}
    missing=required-available
    if missing:
        details=[]
        for key in sorted(missing):
            mains=[r for r in catalog['recipes'] if r.get('role')=='protein_dish' and key in r['ingredients']]
            sides=[r['title'] for r in catalog['recipes'] if r.get('role')=='vegetable_side' and key in r['ingredients']]
            groups=request.get('protein_groups',[])
            if not mains and sides:
                details.append(label(key)+' is available in vegetable sides ('+', '.join(sides)+'); choose a compatible side or remove this inclusion requirement')
            elif mains and groups and not any(r['group'] in groups for r in mains):
                details.append(label(key)+' has no main in your allowed protein groups ('+', '.join(groups)+'); adjust those groups or the inclusion requirement')
            else:
                details.append(label(key)+' has no eligible main/selected-side combination under the current exclusions and nutrient bounds')
        return '; '.join(details)+'.'
    if len(choices)<request['days']:
        return f"Only {len(choices)} distinct mains satisfy the current exclusions, protein groups and nutrient bounds, but {request['days']} lunches were requested."
    return 'The required foods cannot be covered together within the selected lunch days and confirmed conditions.'
