"""M1-only compact extraction probe. Not a production intent provider.

Tests whether the local model can extract a small, explicit edit protocol; Python
fills neutral application fields. Full control coverage belongs to M2.
"""
import json
from .intent import _object, empty_intent, empty_quantity, validate_intent, retain_explicit_target_units
from .local_llm import LocalModelError

NULL_STRING={"type":["string","null"]}
PROBE_SCHEMA=_object({
    "action":{"type":"string","enum":["plan","replace","show","clarify","unsupported"]},
    "days":{"type":["integer","null"]},"replace_day":{"type":["integer","null"]},
    "ownership":{"type":["string","null"],"enum":["inventory","preference",None]},
    "inventory_mode":{"type":"string","enum":["keep","set","patch","clear"]},
    "items":{"type":"array","items":_object({"food":{"type":"string"},
        "operation":{"type":"string","enum":["set","add","remove"]},
        "amount":NULL_STRING,"unit":NULL_STRING,
        "input_form":{"type":["string","null"],"enum":["raw","dry","cooked","as_sold",None]}})},
    "desired_foods":{"anyOf":[{"type":"array","items":{"type":"string"}},{"type":"null"}]},
    "replace_protein_group":{"type":["string","null"],"enum":["chicken","pork","beef","lamb","duck","fish","shrimp",None]},
    "targets":{"type":"array","items":_object({
        "nutrient":{"type":"string","enum":["energy_kcal","protein_g","fat_g","carbohydrate_g"]},
        "bound":{"type":"string","enum":["min","max"]},"value":NULL_STRING,"unit":NULL_STRING})},
    "target_scope":{"type":["string","null"],"enum":["per_meal","per_day","unspecified",None]},
    "prefer_simple":{"type":["boolean","null"]},"addition_use":{"type":["boolean","null"]},
    "unsupported_constraints":{"type":"array","items":{"type":"string"}},"question":{"type":"string"}})

PROBE_PROMPT="""Extract ONLY changes explicitly requested by the latest user into JSON.
English food phrases; retain species/cut/form exactly. Never generate meals or numbers.
Unstated numeric fields and nullable fields MUST be null; lists empty; inventory_mode=keep.
Do not fill defaults from reference state. State only says whether prior inventory exists.

HAVE/BOUGHT/FOUND food: ownership=inventory, items=ONLY new edits. Initial inventory uses
mode=set, operation=set. Adding/changing/removing existing stock uses mode=patch.
'Bought another 75 g carrots' means add, amount='75', unit='g'. 'Only 80 g left' means
set, not add. 'Run out of chicken' means remove chicken, not a dietary exclusion.
Missing amount/unit/input_form stays null. Never infer raw, dry, a food cut or edible
basis. No conversion of pieces, cups or cooked weights. Do not output previous foods.
WANT TO EAT food: ownership=preference, desired_foods contains requested names, items=[]
and inventory_mode=keep. Broad 'vegetables' remains vegetables; do not choose a vegetable.
Simple/easy lunch request: action=plan, prefer_simple=true. No other new conditions.
Swap second lunch with fish: action=replace, replace_day=2, replace_protein_group=fish;
days=null, inventory_mode=keep, items=[], desired_foods=null. The swap affects one day.
days is only an explicitly requested MENU LENGTH, never a swap's day or an old length.
Targets must preserve explicit numbers, units, min/max and scope. E.g. 'at least 28 g
protein per lunch' => protein_g/min/'28'/'g', target_scope=per_meal. 'Whole day' is
per_day, never divide. No explicit unit means unit=null; never infer a calorie goal.
For new food 'optional stock / need not appear' addition_use=false; 'must use it'
addition_use=true. Otherwise null. This is separate from simply owning the food.
All other unmentioned controls stay null/empty. No old quantities/days are supplied.
For requests outside this compact probe's supported edits, retain each unsupported
condition in unsupported_constraints or ask a question. Never silently claim to
support allergy safety, medical advice, exact timing, equipment, price or storage.
Return JSON only. Use the response schema below; enum members are choices, not defaults.
prefer_simple MUST be null unless the latest user explicitly asks for simple/easy meals.
An ordinary lunch plan or a calorie/protein goal does NOT request simplicity.
Targets do NOT imply an owned-food claim or a menu duration: ownership=null, days=null
unless those are explicitly stated separately. 'For the whole day' is target scope,
not a request for a one-day menu. Removing a named stock item is a real edit, not a
question: action=plan, inventory_mode=patch. Do not ask to confirm an unambiguous removal.
"""


def compile_probe(value,text):
    if not isinstance(value,dict) or set(value)!=set(PROBE_SCHEMA['properties']):
        raise LocalModelError('Invalid compact intent shape')
    # Validate neutral/nullable controls before converting; no truthiness coercion.
    for key in ['prefer_simple','addition_use']:
        if value[key] is not None and type(value[key]) is not bool:raise LocalModelError('Invalid compact boolean')
    if value['inventory_mode'] not in ['keep','set','patch','clear'] or value['ownership'] not in [None,'inventory','preference']:
        raise LocalModelError('Invalid compact inventory edit')
    if not isinstance(value['items'],list) or len(value['items'])>20 or not isinstance(value['targets'],list):
        raise LocalModelError('Invalid compact edit list')
    if value['items'] and (value['ownership']=='preference' or value['inventory_mode']=='keep'):
        raise LocalModelError('Stock edits require an explicit inventory operation, not a food preference')
    result=empty_intent(value['action']);q=empty_quantity()
    result.update(days=value['days'],replace_day=value['replace_day'],ingredient_context=value['ownership'],
                  unsupported_constraints=value['unsupported_constraints'],question=value['question'])
    q.update(inventory_mode=value['inventory_mode'],prefer_simple=value['prefer_simple'],addition_use=value['addition_use'],
             target_scope=value['target_scope'],target_updates=value['targets'])
    for item in value['items']:
        if not isinstance(item,dict) or set(item)!={'food','operation','amount','unit','input_form'}:raise LocalModelError('Invalid compact stock item')
        q['items'].append(dict(ingredient=item['food'],operation=item['operation'],quantity=item['amount'],unit=item['unit'],
                               state=item['input_form'],basis_confirmed=False,replaces=None))
    desired=value['desired_foods']
    if desired is not None:
        if not isinstance(desired,list) or any(not isinstance(s,str) for s in desired):raise LocalModelError('Invalid desired foods')
        broad={'vegetables','vegetable','veggies','meat','seafood'}
        result['ingredients']=[s for s in desired if s.lower() not in broad]
        result['ingredient_categories']=[s for s in desired if s.lower() in broad]
    if value['replace_protein_group'] is not None:
        if value['replace_protein_group'] not in ['chicken','pork','beef','lamb','duck','fish','shrimp']:raise LocalModelError('Invalid swap group')
        q['replacement_groups']=[value['replace_protein_group']]
    result['quantity']=q if q!=empty_quantity() else None
    return retain_explicit_target_units(validate_intent(result),text)


def probe_messages(text,has_inventory):
    neutral=dict(action='plan',days=None,replace_day=None,ownership=None,inventory_mode='keep',items=[],
                 desired_foods=None,replace_protein_group=None,targets=[],target_scope=None,
                 prefer_simple=None,addition_use=None,unsupported_constraints=[],question='')
    examples=[
        ('I have beans and cauliflower. Plan two lunches.',False,{**neutral,'days':2,'ownership':'inventory','inventory_mode':'set',
            'items':[dict(food=f,operation='set',amount=None,unit=None,input_form=None) for f in ['beans','cauliflower']]}),
        ('I bought another 45 g cod. Keep it optional stock.',True,{**neutral,'ownership':'inventory','inventory_mode':'patch','addition_use':False,
            'items':[dict(food='cod',operation='add',amount='45',unit='g',input_form=None)]}),
        ('I want to eat duck and potatoes for one lunch.',False,{**neutral,'days':1,'ownership':'preference','desired_foods':['duck','potatoes']}),
        ('We ran out of spinach. Keep the other stock.',True,{**neutral,'ownership':'inventory','inventory_mode':'patch',
            'items':[dict(food='spinach',operation='remove',amount=None,unit=None,input_form=None)]}),
        ('My fat maximum is 55 g for the entire day.',True,{**neutral,'targets':[dict(nutrient='fat_g',bound='max',value='55',unit='g')],'target_scope':'per_day'}),
        ('Swap the first lunch for shrimp.',True,{**neutral,'action':'replace','replace_day':1,'replace_protein_group':'shrimp'}),
    ]
    messages=[{"role":"system","content":PROBE_PROMPT+json.dumps(PROBE_SCHEMA,separators=(',',':'))}]
    def user_message(value,prior):
        return {"role":"user","content":json.dumps({'reference_state':{'has_prior_inventory':bool(prior)},'latest_user_message':value})}
    for sample,prior,answer in examples:
        messages.extend([user_message(sample,prior),{'role':'assistant','content':json.dumps(answer,separators=(',',':'))}])
    messages.append(user_message(text,has_inventory))
    return messages
