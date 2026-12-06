"""Local sparse edits compiled into the unchanged business-tool contracts.

One bounded local inference per model turn; no repairs, retries, cloud SDK, or
model-generated menus. Missing wire fields mean neutral edits, not lost state.
"""
import copy
from decimal import Decimal,InvalidOperation
from datetime import datetime
import json
import re
from pathlib import Path
from zoneinfo import ZoneInfo

from .intent import (INTENT_SCHEMA,FIELDS,QUANTITY_PROPERTIES,empty_intent,empty_quantity,
                     validate_intent,retain_explicit_target_units,IntentResponseError)
from .local_llm import LocalOllama,LocalModelError
from .local_intent_probe import PROBE_SCHEMA,PROBE_PROMPT,probe_messages,compile_probe
from .local_literal_edits import ordinary_literal,prep_literals,component_literal,project_owned_literals

SOURCE=Path(__file__).resolve().parents[2]


def sparse_schema(schema):
    if isinstance(schema,list):return [sparse_schema(x) for x in schema]
    if not isinstance(schema,dict):return schema
    return {k:sparse_schema(v) for k,v in schema.items() if k!='required'}


SPARSE_INTENT_SCHEMA=sparse_schema(INTENT_SCHEMA)
SPARSE_INTENT_SCHEMA['required']=['intent']

CORE_QUANTITY={'inventory_mode','items','target_updates','target_scope','prefer_simple','addition_use'}
EXTENDED_SCHEMA=copy.deepcopy(PROBE_SCHEMA)
EXTRA_TOP=set(FIELDS)-{'intent','ingredients','ingredient_context','days','replace_day','question','quantity'}
EXTENDED_SCHEMA['properties']['extra']={'type':'object','properties':{
    **{k:sparse_schema(FIELDS[k]) for k in FIELDS if k in EXTRA_TOP},
    'quantity':{'type':'object','properties':{k:sparse_schema(v) for k,v in QUANTITY_PROPERTIES.items() if k not in CORE_QUANTITY},'additionalProperties':False}},'additionalProperties':False}
wire_item=EXTENDED_SCHEMA['properties']['items']['items']['properties']
wire_item.update(basis_confirmed={'type':'boolean'},replaces={'type':['string','null']})


def compile_extended(raw,text):
    _keys(raw,EXTENDED_SCHEMA['properties'],'local wire')
    core={k:copy.deepcopy(v) for k,v in raw.items() if k!='extra'}
    qualifiers=[]
    for item in core.get('items',[]):
        qualifiers.append({k:item.pop(k) for k in ['basis_confirmed','replaces'] if k in item})
    result=compile_probe(core,text)
    if qualifiers:
        for item,fields in zip(result['quantity']['items'],qualifiers):item.update(fields)
    extra=raw.get('extra',{});_keys(extra,[*EXTRA_TOP,'quantity'],'extra')
    result.update({k:copy.deepcopy(v) for k,v in extra.items() if k!='quantity'})
    if 'quantity' in extra:
        fields=extra['quantity'];_keys(fields,set(QUANTITY_PROPERTIES)-CORE_QUANTITY,'extra quantity')
        if 'replacement_groups' in fields and result.get('quantity') and result['quantity']['replacement_groups']:
            if fields['replacement_groups']!=result['quantity']['replacement_groups']:raise ValueError('Conflicting replacement targets')
        q=copy.deepcopy(result.get('quantity') or empty_quantity())
        q.update(copy.deepcopy(fields));result['quantity']=expand_quantity(q)
    result=retain_explicit_target_units(validate_intent(result),text)
    validate_numeric_edits(result.get('quantity'))
    return result


def validate_numeric_edits(quantity):
    if not quantity:return
    for row,key in [(i,'quantity') for i in quantity['items']]+[(t,'value') for t in quantity['target_updates']]:
        value=row.get(key)
        if value is None:continue
        try:
            if not Decimal(value).is_finite():raise ValueError('Non-finite numeric edit')
        except InvalidOperation as exc:raise ValueError('A numeric edit must be a numeric string') from exc


def scoped_schema(text,context):
    """Expose only plausible controls; inactive requests must clarify, never vanish.

    This gates wire fields, not ingredient identities, numeric values or defaults.
    All supported controls remain representable; unknown wording fails closed.
    """
    # Keep compact semantic controls representable even for unseen wording.
    # Their values still require explicit user evidence; this is not consent
    # to fill them. Day/component controls remain separately scoped.
    t=text.casefold();qkeys={'excluded_add','excluded_remove','required_add','required_remove','protein_groups'};top=set()
    def has(pattern):return bool(re.search(pattern,t,re.I))
    if has(r'\b(?:staple|carb|pasta|potato|rice|barley|quinoa|couscous)\b|主食') and has(r'swap|replace|change|default|prefer|choose|use|换|改|主食'):
        qkeys.update(['replacement_component','staple_action','staple_component_id'])
    if has(r'\b(?:side|vegetable side)\b|配菜'):
        qkeys.update(['replacement_component','side_action','side_recipe_id'])
    if has(r'dish.only|complete lunch|without automatic|full lunch|只要菜|完整午餐'):qkeys.add('complete_lunch')
    if has(r'\b(?:only|allowed|restrict|filter)\b|只能|只吃|限定'):qkeys.add('protein_groups')
    if has(r'\bmeat\b|肉|荤'):qkeys.add('require_meat')
    if has(r'portion|serving size|份量'):qkeys.add('allow_portion_adjustment')
    if has(r"do not use|don't use|don't want|do not want|tired of|avoid|exclude|exclusion|ban|leave out|omit|skip|without|keep .{0,60} out|no (?:onion|mushroom|fish|beef|chicken)|不吃|不要|不想吃|禁|过敏"):
        qkeys.update(['excluded_add','excluded_remove'])
    if has(r'at least (?:once|one|1)|at minimum (?:one|1)|must (?:use|include)|use .*once|require .*once|(?:one|a single) (?:lunch|meal|day).{0,40}(?:use|include|contain)|(?:use|include).{0,60}(?:somewhere|one of)|withdraw.*require|至少|必须|取消.*必须'):
        qkeys.update(['required_add','required_remove'])
    if has(r'remove|clear|drop|withdraw|取消|清除|删除') and has(r'target|goal|bound|目标|上限|下限'):
        qkeys.add('clear_targets')
    if has(r'cancel|pending|keep my saved|取消|保留原'):qkeys.add('cancel_pending')
    if has(r'confirm|weighing|edible|basis|确认|可食|生重|干重') or (context.get('awaiting_basis') and has(r'^(?:yes|correct|ok|是|对|确认)[.!。！ ]*$')):
        qkeys.add('confirm_requested_basis')
    if has(r'swap|replace|换'):
        qkeys.update(['replacement_ingredients','replacement_groups'])
    if has(r'minute|time|分钟|时间'):
        top.update(['max_minutes','clear_time_limit'])
    if has(r'drop|ignore|withdraw|stop considering|不考虑|忽略|取消.*限制'):top.add('drop_unsupported_constraints')
    if has(r'person|people|servings|[一二两三四五六七八九十\d]+人'):top.add('people')
    if has(r'breakfast|dinner|早餐|晚餐'):top.add('meal_type')
    if has(r'legacy|ingredient.type|旧版|只按食材'):top.add('planning_mode')
    if has(r'vegetable|seafood|蔬菜|海鲜'):top.add('ingredient_categories')
    schema=copy.deepcopy(EXTENDED_SCHEMA)
    fields=schema['properties']['extra']['properties']
    fields={k:v for k,v in fields.items() if k in top or k=='quantity' and qkeys}
    if qkeys:fields['quantity']['properties']={k:v for k,v in fields['quantity']['properties'].items() if k in qkeys}
    schema['properties']['extra']['properties']=fields
    schema['required']=[*schema['required'],'extra']
    return schema


def extended_messages(text,context,schema):
    # Keep the balanced, qualified M1 examples and their neutral-field semantics.
    messages=probe_messages(text,context['has_prior_inventory'])
    messages[0]['content']=PROBE_PROMPT+'\n'+(SOURCE/'config/local-intent-m2-extra.txt').read_text()+'\nWIRE SCHEMA:\n'+json.dumps(schema,separators=(',',':'))
    for message in messages:
        if message['role']=='assistant':message['content']=json.dumps({**json.loads(message['content']),'extra':{}},separators=(',',':'))
    neutral=dict(action='plan',days=None,replace_day=None,ownership=None,inventory_mode='keep',items=[],desired_foods=None,
                 replace_protein_group=None,targets=[],target_scope=None,prefer_simple=None,addition_use=None,unsupported_constraints=[],question='')
    samples=[
        ('Keep the main but change day two pasta to potatoes.',{**neutral,'action':'replace','replace_day':2,'extra':{'quantity':{'replacement_component':{'role':'staple','id':'Plain boiled potatoes'}}}}),
        ('Do not use mushrooms, and use chicken at least once.',{**neutral,'extra':{'quantity':{'excluded_add':['mushrooms'],'required_add':['chicken']}}}),
        ('Only lamb mains are allowed across my menu.',{**neutral,'extra':{'quantity':{'protein_groups':['lamb']}}}),
        ('Omit celery from my lunches.',{**neutral,'extra':{'quantity':{'excluded_add':['celery']}}}),
        ('One lunch needs to include pork.',{**neutral,'extra':{'quantity':{'required_add':['pork']}}}),
        ('Remove the requirement to include shrimp at least once.',{**neutral,'extra':{'quantity':{'required_remove':['shrimp']}}}),
        ('Leave out celery, and include peas in at least one lunch.',{**neutral,'extra':{'quantity':{'excluded_add':['celery'],'required_add':['peas']}}}),
        ('Cancel the pending changes.',{**neutral,'extra':{'quantity':{'cancel_pending':True}}}),
        ('Yes, I confirm the raw edible basis you asked about.',{**neutral,'extra':{'quantity':{'confirm_requested_basis':True}}}),
        ('Only correct the fat minimum unit to grams, keeping its value.',{**neutral,'targets':[{'nutrient':'fat_g','bound':'min','value':None,'unit':'g'}],'extra':{}}),
        ('Cooking must take at most 13 minutes.',{**neutral,'unsupported_constraints':['Verified cooking-time limits are not supported.'],'extra':{'max_minutes':13}}),
        ('Make it dish-only, without automatic staple or side additions.',{**neutral,'extra':{'quantity':{'complete_lunch':False}}}),
        ('Each lunch must include meat; allow portion adjustments.',{**neutral,'extra':{'quantity':{'require_meat':True,'allow_portion_adjustment':True}}}),
        ('Clear all numeric nutrient targets.',{**neutral,'extra':{'quantity':{'clear_targets':True}}}),
    ]
    tail=messages.pop()
    active=schema['properties']['extra']['properties'].get('quantity',{}).get('properties',{})
    for sample,answer in samples:
        if not set(answer['extra'])<=set(schema['properties']['extra']['properties']):continue
        if not set(answer['extra'].get('quantity',{}))<=set(active):continue
        if answer.get('targets') and not context.get('missing_target_units'):continue
        messages.extend([_message(sample,{'has_prior_inventory':True}),{'role':'assistant','content':json.dumps(answer,separators=(',',':'))}])
    if context.get('questions') and re.search(r'\b(?:is|meant|actually|that|keep.*(?:weight|amount))\b|其实|就是|原来的量',text,re.I):
        sample='That fish is raw Atlantic salmon. Keep its existing weight.'
        answer={**neutral,'ownership':'inventory','inventory_mode':'patch','items':[{'food':'Atlantic salmon','operation':'set','amount':None,'unit':None,'input_form':'raw','replaces':'fish'}],'extra':{}}
        messages.extend([_message(sample,{'has_prior_inventory':True,'stock_names':['fish'],'questions':['Which exact fish do you have?']}),{'role':'assistant','content':json.dumps(answer,separators=(',',':'))}])
    tail=_message(text,context);messages.append(tail)
    return messages


def _keys(value,allowed,label):
    if not isinstance(value,dict) or set(value)-set(allowed):raise ValueError('Unknown or invalid '+label+' fields')


def expand_quantity(raw):
    _keys(raw,QUANTITY_PROPERTIES,'quantity')
    result=empty_quantity();result.update(copy.deepcopy(raw))
    if not isinstance(result['items'],list) or not isinstance(result['target_updates'],list):raise ValueError('Invalid edit lists')
    expanded=[]
    for item in result['items']:
        neutral=dict(quantity=None,unit=None,state=None,basis_confirmed=False,replaces=None)
        _keys(item,[*neutral,'ingredient','operation'],'inventory')
        if 'ingredient' not in item or 'operation' not in item:raise ValueError('Stock identity and operation are required')
        expanded.append({**neutral,**item})
    result['items']=expanded
    targets=[]
    for target in result['target_updates']:
        _keys(target,['nutrient','bound','value','unit'],'target')
        if not {'nutrient','bound'}<=set(target):raise ValueError('Target nutrient and bound are required')
        targets.append({'value':None,'unit':None,**target})
    result['target_updates']=targets
    if result['replacement_component'] is not None:
        component=result['replacement_component'];_keys(component,['role','id'],'component')
        if 'role' not in component:raise ValueError('Missing component role')
        result['replacement_component']={'id':None,**component}
    return result


def compile_intent(raw,text):
    _keys(raw,FIELDS,'intent')
    if 'intent' not in raw:raise ValueError('Missing action')
    result=empty_intent();result.update(copy.deepcopy(raw))
    if result['quantity'] is not None:result['quantity']=expand_quantity(result['quantity'])
    return retain_explicit_target_units(validate_intent(result),text)


def compile_prep(raw,text):
    from .meal_prep_conversation import PREP_SCHEMA,UPDATE_PROPERTIES,empty_prep_intent,validate_prep_intent
    _keys(raw,PREP_SCHEMA['properties'],'prep intent')
    if 'action' not in raw:raise ValueError('Missing preparation action')
    result=empty_prep_intent();result.update(copy.deepcopy(raw))
    _keys(result['updates'],UPDATE_PROPERTIES,'preparation updates')
    result['updates']={**dict.fromkeys(UPDATE_PROPERTIES),**result['updates']}
    if result['quantity'] is not None:
        result['quantity']=expand_quantity(result['quantity'])
        # Use the same explicit-unit guard as the ordinary workflow.
        result['quantity']=retain_explicit_target_units({'quantity':result['quantity']},text)['quantity']
    result=validate_prep_intent(result)
    validate_numeric_edits(result.get('quantity'))
    return result


def legacy_compat(parsed,state):
    """Keep unmeasured legacy stock edits in their saved workflow, without an API."""
    if not state.get('legacy_requested') or parsed['planning_mode']=='quantified':return parsed
    q=parsed.get('quantity')
    if q and (any(i.get('quantity') is not None for i in q['items']) or q['target_updates']):return parsed
    result=copy.deepcopy(parsed)
    if q:
        neutral=empty_quantity();other={k:v for k,v in q.items() if k not in {'items','inventory_mode'} and v!=neutral[k]}
        if other:
            result['unsupported_constraints'].append('These quantity or component controls require the Western measured planner.')
        if q['items'] or q['inventory_mode']=='clear':
            pending=(state.get('pending') or {}).get('slots',{})
            foods=list(pending.get('ingredients',(state.get('plan') or {}).get('inventory_ingredients',[])))
            if q['inventory_mode'] in {'set','clear'}:foods=[]
            for item in q['items']:
                if item['operation']=='remove':foods=[s for s in foods if s.casefold()!=item['ingredient'].casefold()]
                elif item['ingredient'].casefold() not in {s.casefold() for s in foods}:foods.append(item['ingredient'])
            result.update(ingredients=foods,ingredient_context='inventory')
        result['quantity']=None
    result['planning_mode']='types'
    return validate_intent(result)


def _options(catalog):
    return {'staples':[{'id':x['id'],'title':x['title']} for x in catalog.get('lunch_composition',{}).get('staples',[])],
            'sides':[{'id':x['id'],'title':x['title']} for x in catalog['recipes'] if x['role']=='vegetable_side']}


def _pending_context(slots):
    # Old numeric values, entire chat transcripts and personal profile data are
    # deliberately absent. Python state retains them without model replay.
    return {'stock_names':[x['ingredient'] for x in slots.get('items',slots.get('inventory',[]))],
            'has_prior_inventory':bool(slots.get('items',slots.get('inventory',[]))),
            'questions':slots.get('questions',[]),
            'awaiting_basis':slots.get('awaiting_basis',[]),
            'awaiting_inclusion':slots.get('awaiting_inclusion',[]),
            'queued_swap':slots.get('queued_swap') or slots.get('pending_swap'),
            'preference_pending':slots.get('preference_pending'),
            'missing_target_units':{k:[b for b,u in bounds.items() if u is None] for k,bounds in slots.get('target_units',{}).items()},
            'target_scope':slots.get('target_scope')}


def ordinary_context(root,state):
    slots=state.get('quantity_pending') or (state.get('quantity_plan') or {}).get('request',{})
    context=_pending_context(slots)
    options=slots.get('catalog_options',slots)
    context.update(days=slots.get('days'),required_foods=slots.get('required_mentions',options.get('required_ingredients',[])),
                   excluded_foods=slots.get('excluded',[]),allowed_main_groups=options.get('protein_groups',[]),
                   recent_inventory_names=state.get('recent_inventory_ids',[]))
    context.update(active_mode=state.get('active_mode'),legacy_requested=bool(state.get('legacy_requested')),
                   pending_type_action=(state.get('pending') or {}).get('action'))
    from .quantified import load_active_catalog
    try:context['component_options']=_options(load_active_catalog(root,state.get('quantity_plan')))
    except (OSError,ValueError,KeyError,TypeError):context['component_options_unavailable']=True
    return context


def _message(text,context):
    return {'role':'user','content':json.dumps({'reference_state':context,'latest_user_message':text},ensure_ascii=False,separators=(',',':'))}


def scoped_prep_schema(text,state,catalog):
    from .meal_prep_conversation import PREP_SCHEMA
    t=text.casefold()
    def has(pattern):return bool(re.search(pattern,t,re.I))
    updates=set();quantity=set();top={'action','question','unsupported_constraints','drop_unsupported_constraints'}
    if has(r'\d{4}-\d{2}-\d{2}|\d{1,2}:\d{2}|date|monday|sunday|tomorrow|timezone|日期|周一|周日|明天|时区'):
        updates.update(['first_lunch_date','lunch_time','timezone','prep_start','prep_end','second_prep_start','second_prep_end'])
    if has(r'weekend|split.week|cook once|cook twice|one session|two sessions|周末|两次|一次'):updates.add('strategy')
    if has(r'repetit|repeat|variety|varied|different main|distinct|unique|non.repeating|few.*batch|重复|不同|少.*批'):updates.add('repetition')
    if has(r'oven|hob|grill|equipment|stove|烤箱|炉|锅|设备'):updates.add('equipment')
    for key,pattern in [('freezer',r'freez|冷冻'),('cold_chain',r'cold.chain|transport|at work|workplace|travel|commut|office|chill|refrigerat|冷链|运输|公司.*冷藏'),
                        ('microwave',r'microwave|微波'),('thermometer',r'thermometer|温度计'),('future_supply_confirmed',r'future.*suppl|ingredients.*later|usable.*later|later.*ingredients|后续.*食材')]:
        if has(pattern):updates.add(key)
    from .food_lookup import registry,terms
    heads=registry(catalog['foods'])[1]
    food_words={w for w in terms(text) if len(w)>2 and w not in {'have','some','food','foods','work','lunch','lunches'}}&set(heads)
    stock=has(r'\b(?:stock|inventory|bought|found|own|have|picked up)\b|库存|买|有|发现') and (bool(food_words) or has(r'\b(?:g|grams?|kg|kilograms?|ingredients)\b|克|公斤|食材'))
    if stock:quantity.update(['inventory_mode','items','addition_use']);top.add('ingredient_context')
    if has(r'no stock|buy everything|buy all|没有库存|都需要买'):quantity.add('inventory_mode')
    if has(r'protein|kcal|calori|nutrient|target|carbohydrate|\bfat\b|蛋白|热量|营养|目标|碳水|脂肪'):
        quantity.update(['target_scope','target_updates'])
        if has(r'clear|remove|drop|清除|取消|删除'):quantity.add('clear_targets')
    if has(r'confirm|basis|weigh|edible|确认|可食|生重|干重'):quantity.add('confirm_requested_basis')
    if has(r'swap|replace|change.*(?:main|staple|side)|换|替换'):
        top.add('swap_day')
        if has(r'staple|side|pasta|potato|rice|配菜|主食'):quantity.add('replacement_component')
        else:
            quantity.update(['replacement_groups','replacement_ingredients']);top.add('swap_recipe_id')
    if has(r'require.*once|at least (?:once|one|1)|(?:one|a single) (?:lunch|meal|day).{0,40}(?:use|include|contain)|必须|至少'):quantity.update(['required_add','required_remove'])
    if has(r"avoid|exclude|do not use|don't use|leave out|omit|skip|without|keep .{0,60} out|不要|不吃"):quantity.update(['excluded_add','excluded_remove'])
    if has(r'only|allowed|restrict|只能|只吃'):quantity.add('protein_groups')
    if has(r'meat|荤|肉'):quantity.add('require_meat')
    if has(r'portion|份量'):quantity.add('allow_portion_adjustment')
    if has(r'simple|easy|easier|简单'):quantity.add('prefer_simple')
    if updates:top.add('updates')
    if quantity:top.add('quantity')
    schema=sparse_schema(PREP_SCHEMA)
    schema['properties']={k:v for k,v in schema['properties'].items() if k in top}
    schema['required']=['action']
    if updates:schema['properties']['updates']['properties']={k:v for k,v in schema['properties']['updates']['properties'].items() if k in updates}
    if quantity:
        for branch in schema['properties']['quantity']['anyOf']:
            if branch.get('type')=='object':branch['properties']={k:v for k,v in branch['properties'].items() if k in quantity}
    return schema,quantity,updates



class LocalIntentParser:
    def __init__(self,root,config):
        self.root=Path(root);self.client=LocalOllama(config)

    def parse(self,text,state):
        if not isinstance(text,str) or not text.strip() or len(text)>4000:raise ValueError('Enter 1–4000 characters.')
        from .dialogue_policy import direct_edit
        if not state.get('legacy_requested'):
            from .quantified import load_active_catalog
            try:dialogue_catalog=load_active_catalog(self.root,state.get('quantity_plan'))
            except (OSError,ValueError,KeyError,TypeError):dialogue_catalog=None
            conversational=direct_edit(text,state,dialogue_catalog)
            if conversational is not None:
                return validate_intent(conversational),{'provider':'local_rules','model_calls':0,'protocol':'conversational-edit-1'}
        direct=ordinary_literal(text,state)
        if direct is not None:return validate_intent(direct),{'provider':'local_rules','model_calls':0,'protocol':'explicit-literal-edit-1'}
        context=ordinary_context(self.root,state)
        component=component_literal(text,context.get('component_options',{}))
        if component is not None:
            parsed={**empty_intent('replace'),'replace_day':component['day'],'quantity':{**empty_quantity(),'replacement_component':{'role':component['role'],'id':component['id']}}}
            return legacy_compat(parsed,state),{'provider':'local_rules','model_calls':0,'protocol':'explicit-component-edit-1'}
        schema=scoped_schema(text,context);messages=extended_messages(text,context,schema)
        try:
            self.client.preflight()
            raw,usage=self.client.chat(messages,schema)
            extra=raw.get('extra',{})
            _keys(extra,schema['properties']['extra']['properties'],'inactive extra')
            if 'quantity' in extra:_keys(extra['quantity'],schema['properties']['extra']['properties']['quantity']['properties'],'inactive quantity')
            parsed=legacy_compat(compile_extended(raw,text),state)
            if parsed['intent']!='replace' and (parsed.get('quantity') or {}).get('replacement_groups'):
                q=parsed['quantity']
                # The model can redundantly emit the same explicit whole-menu
                # restriction in both fields. Remove only that exact duplicate;
                # a lone/mismatched swap group still fails closed.
                global_scope=re.search(r'\b(?:throughout|across|only)\b|全部|都只|只吃',text,re.I)
                swap_scope=re.search(r'\b(?:replace|swap|change.*day)\b|换|替换',text,re.I)
                if (parsed['intent']=='plan' and parsed['replace_day'] is None and global_scope and not swap_scope
                        and q['protein_groups'] and sorted(q['protein_groups'])==sorted(q['replacement_groups'])):
                    q['replacement_groups']=[]
                    usage['normalized_duplicate_global_group']=True
                else:raise ValueError('A day-replacement field cannot silently become a plan-wide condition.')
            projected=project_owned_literals(parsed,text)
            if projected:usage['source_literal_fields']=projected
            items=(parsed.get('quantity') or {}).get('items',[])
            if len(items)==1 and items[0]['state']=='raw' and items[0]['unit'] in {'g','kg'} and items[0]['quantity'] is not None:
                if re.search(r'\b(?:raw edible|edible raw)\b',text,re.I) and re.search(r'without skin or bones|boneless.*skinless|skinless.*boneless',text,re.I):
                    items[0]['basis_confirmed']=True
                    usage['literal_basis_confirmation']=True
            # A source-explicit time cap remains unsupported in the measured
            # planner even if the model omitted its explanatory label.
            if parsed['max_minutes'] is not None and not parsed['clear_time_limit']:
                parsed['unsupported_constraints'].append('Verified cooking-time limits are not supported by the measured planner.')
        except (LocalModelError,ValueError,KeyError,TypeError,RecursionError) as exc:
            raise IntentResponseError('The local model is unavailable or its edit was invalid. Your saved plan and conditions are retained. Start the local model service and retry.') from exc
        return parsed,{'provider':'ollama','model':self.client.model,'protocol':'sparse-partial-edit-1',**usage}


class LocalPrepParser:
    def __init__(self,root,config):
        self.root=Path(root);self.client=LocalOllama(config)

    def parse(self,text,state,catalog,library):
        from .meal_prep_conversation import PREP_SCHEMA,PREP_PROMPT
        if not isinstance(text,str) or not text.strip() or len(text)>4000:raise ValueError('Enter 1–4000 characters.')
        from .meal_preferences import simple_utterance
        simple=simple_utterance(text)
        if simple is not None:
            return compile_prep({'action':'plan','quantity':{'prefer_simple':simple}},text),{'provider':'local_rules','model_calls':0,'protocol':'conversational-style-1'}
        component=component_literal(text,_options(catalog),prep=True)
        if component is not None:
            parsed=compile_prep({'action':'replace','swap_day':component['day'],'quantity':{'replacement_component':{'role':component['role'],'id':component['id']}}},text)
            return parsed,{'provider':'local_rules','model_calls':0,'protocol':'explicit-component-edit-1'}
        schema,quantity_keys,update_keys=scoped_prep_schema(text,state,catalog)
        ordinary_keys={'inventory_mode','items','addition_use','target_scope','target_updates','clear_targets','required_add','required_remove','excluded_add','excluded_remove','require_meat','allow_portion_adjustment','prefer_simple','protein_groups'}
        if quantity_keys and quantity_keys<=ordinary_keys and not update_keys and 'swap_day' not in schema['properties']:
            # Same local model/client, chosen before any inference. This is one
            # extraction route, not a retry/fallback after a failed model call.
            synthetic={'active_mode':'quantified','quantity_pending':copy.deepcopy(state),'quantity_plan':None}
            parser=LocalIntentParser(self.root,self.client.config);parser.client=self.client
            ordinary,usage=parser.parse(text,synthetic)
            result={'action':ordinary['intent'],'quantity':ordinary['quantity'],'ingredient_context':ordinary['ingredient_context'],
                    'unsupported_constraints':ordinary['unsupported_constraints'],'question':ordinary['question']}
            return compile_prep(result,text),{**usage,'prep_quantity_route':True}
        zone=state['draft'].get('timezone') or 'America/Los_Angeles'
        try:today=datetime.now(ZoneInfo(zone)).date().isoformat()
        except (ValueError,KeyError):today=datetime.now(ZoneInfo('America/Los_Angeles')).date().isoformat()
        context=_pending_context(state)
        context.update(today=today,timezone=zone,pending_swap=state.get('pending_swap'),
                       confirmed_strategy=state['draft'].get('strategy'))
        if 'replacement_component' in quantity_keys:context['component_options']=_options(catalog)
        if 'items' not in quantity_keys:context.pop('stock_names',None)
        prompt=(SOURCE/'config/local-prep-m2.txt').read_text()
        examples=[
            ('I have an oven and hob, and a freezer. Cook once on the weekend with moderate repetition.',{'action':'plan','updates':{'equipment':['hob','oven'],'freezer':True,'strategy':'weekend_only','repetition':'moderate'}}),
            ('I bought another 45 g cod. It is optional stock.',{'action':'plan','ingredient_context':'inventory','quantity':{'inventory_mode':'patch','items':[{'ingredient':'cod','operation':'add','quantity':'45','unit':'g'}],'addition_use':False}}),
            ('Replace Tuesday with fish.',{'action':'replace','swap_day':2,'quantity':{'replacement_groups':['fish']}}),
            ('Cancel the pending changes.',{'action':'cancel'}),
            ('Each lunch must have at least 28 g protein.',{'action':'plan','quantity':{'target_scope':'per_meal','target_updates':[{'nutrient':'protein_g','bound':'min','value':'28','unit':'g'}]}}),
            ('Keep the main, but change Monday\'s added staple to Plain pasta.',{'action':'replace','swap_day':1,'quantity':{'replacement_component':{'role':'staple','id':'Plain pasta'}}}),
        ]
        messages=[{'role':'system','content':PREP_PROMPT+'\n'+prompt+'\nWIRE SCHEMA:\n'+json.dumps(schema,separators=(',',':'))}]
        for sample,answer in examples:
            if not set(answer)<=set(schema['properties']):continue
            if not set(answer.get('updates',{}))<=update_keys:continue
            if not set(answer.get('quantity',{}))<=quantity_keys:continue
            messages.extend([_message(sample,{}),{'role':'assistant','content':json.dumps(answer,separators=(',',':'))}])
        messages.append(_message(text,context))
        try:
            self.client.preflight()
            raw,usage=self.client.chat(messages,schema)
            _keys(raw,schema['properties'],'inactive prep')
            if 'updates' in raw:_keys(raw['updates'],update_keys,'inactive prep update')
            if raw.get('quantity') is not None:_keys(raw['quantity'],quantity_keys,'inactive prep quantity')
            parsed=compile_prep(raw,text)
            if parsed['action']!='replace' and (parsed.get('quantity') or {}).get('replacement_groups'):
                raise ValueError('A day-replacement field cannot silently become a plan-wide condition.')
            if parsed['action']=='plan':
                literal=prep_literals(text)
                parsed['updates'].update(literal)
                usage['literal_update_fields']=list(literal)
        except (LocalModelError,ValueError,KeyError,TypeError,RecursionError) as exc:
            raise IntentResponseError('The local model is unavailable or its preparation edit was invalid. Your saved preparation plan is retained. Start the local model service and retry.') from exc
        return parsed,{'provider':'ollama','model':self.client.model,'protocol':'sparse-prep-edit-1',**usage}
