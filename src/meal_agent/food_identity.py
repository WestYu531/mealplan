"""Repair pending name resolution without inventing amounts, forms or profiles."""
import copy
from .western_data_quality import classify_ingredient,normalize_name


def refresh_pending_foods(items,catalog,lexicon):
    output={};mapping={}
    for original in items:
        item=copy.deepcopy(original);name=item['ingredient']
        if (name in catalog['foods'] and item.get('basis_confirmed') and
                item.get('state')==catalog['foods'][name]['state']):
            # A saved exact selected profile with an explicit form confirmation
            # is already resolved; discard its stale pre-confirmation question.
            item.pop('identity_question',None)
        if name not in catalog['foods'] or item.get('identity_question'):
            match=classify_ingredient(name,lexicon,catalog['foods'])
            if match['status']=='exact' and match['food_id'] in catalog['foods']:
                key=match['food_id'];mapping[name]=key;item['ingredient']=key
                item.pop('identity_question',None)
        key=item['ingredient']
        if key in output:
            # Two unresolved aliases may denote separate stock lots or the same
            # statement. Ask for their total rather than adding or dropping one.
            output[key].update(quantity=None,needs_total=True)
            if output[key].get('state')!=item.get('state'):
                output[key].update(state=None,basis_confirmed=False)
        else:output[key]=item
    return list(output.values()),mapping


def deduplicate_questions(questions):
    result=[];seen=set()
    prefixes=['For the ingredient you require: ','For the pending replacement: ']
    for question in questions:
        core=question
        for prefix in prefixes:
            if core.startswith(prefix):core=core[len(prefix):]
        key=normalize_name(core)
        if key not in seen:result.append(question);seen.add(key)
    return result
