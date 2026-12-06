"""Exact literal controls: no inferred food, weight, date, goal or confirmation.

Shortcuts accept a complete supported utterance, never consume part of a mixed
request. Prep supplements copy explicit, validated strings from the same turn.
"""
import re
from datetime import datetime,date
from zoneinfo import ZoneInfo
from .intent import empty_intent,empty_quantity


def component_literal(text,options,*,prep=False):
    """Bind an explicit destination, never a model's example/default component."""
    clean=text.strip().rstrip('.!?。！？')
    clean=re.sub(r'^keep the main,? but\s+','',clean,flags=re.I)
    # Only discard an explicitly preservation-only suffix, never another edit.
    parts=re.split(r'[;.]\s*',clean,maxsplit=1)
    if len(parts)>1:
        words=re.findall(r'[a-z]+',parts[1].casefold())
        allowed=set('keep the main dish vegetable side stock and all other conditions unchanged'.split())
        if not words or words[0]!='keep' or any(w not in allowed for w in words):return None
        clean=parts[0]
    match=re.fullmatch(r'(.*?)\b(?:replace|swap|change)\s+(.*?)\b(staple|vegetable side|side)\s+(?:with|to)\s+(.+)',clean,re.I)
    if not match:return None
    prefix,before,kind,choice=match.groups()
    words=re.findall(r'[a-z]+|\d+',re.sub(r"['’]s\b",'',prefix+' '+before,flags=re.I).casefold())
    allowed=set('please on day the only separate added one two three four five monday tuesday wednesday thursday friday'.split())|set('12345')
    if any(w not in allowed for w in words):return None
    numbers={'one':1,'two':2,'three':3,'four':4,'five':5,'monday':1,'tuesday':2,'wednesday':3,'thursday':4,'friday':5,**{str(i):i for i in range(1,6)}}
    days={numbers[w] for w in words if w in numbers}
    if len(days)>1:return None
    day=next(iter(days)) if days else None
    if day is not None and day>(5 if prep else 3):return None
    role='staple' if kind.casefold()=='staple' else 'vegetable_side'
    candidates=options.get('staples' if role=='staple' else 'sides',[])
    choice=choice.strip()
    matches=[r['id'] for r in candidates if choice.casefold() in {r['id'].casefold(),r['title'].casefold()}]
    if len(matches)==1:identifier=matches[0]
    elif re.fullmatch(r'(?:any )?(?:other|another|alternative)(?: (?:staple|vegetable side|side))?',choice,re.I):identifier=None
    else:
        # Preserve a simple unmatched destination for ordinary server clarification.
        # Compound clauses must continue through the complete model contract.
        if len(choice)>160 or re.search(r'\b(?:and|but|also|avoid|exclude|require|without)\b|[;,]',choice,re.I):return None
        identifier=choice
    return {'day':day,'role':role,'id':identifier}


def simple_constraint_literal(text):
    """A complete explicit constraint, never a prefix of a compound request."""
    clean=re.sub(r'^please\s+','',text.strip().rstrip('.!?。！？'),flags=re.I)
    parts=re.split(r'[;.]\s*',clean,maxsplit=1)
    if len(parts)>1:
        words=re.findall(r'[a-z]+|\d+',parts[1].casefold())
        allowed=set('keep retain my the all other existing current saved stock amounts weights conditions targets menu days inventory unchanged same'.split())
        if not words or words[0] not in {'keep','retain'} or any(w not in allowed for w in words):return None
        clean=parts[0].strip()
    def foods(phrase):
        values=[re.sub(r'^(?:the|my|some)\s+','',x.strip(),flags=re.I) for x in re.split(r',|\band\b',phrase,flags=re.I) if x.strip()]
        banned=r'\b(?:add|use|include|replace|change|set|plan|buy|need|want|not|no|never|without|if|unless|except|but|also|only|or|must|should|from|every|all|keep|maintain|retain|lower|raise|increase|decrease|make|allow|avoid|exclude|require|ensure|have|found|bought|limit|kcal|calories|protein|goal|target|grams|because|allergic|please|i|you|we|they|it|them|this|that|these|those|mentioned|earlier|already|discussed)\b'
        if (1<=len(values)<=20 and all(re.fullmatch(r"[A-Za-z][A-Za-z '\-]{0,100}",v) for v in values)
                and not re.search(banned,phrase,re.I)):return values
        return None
    presence=[
        ('required_remove',r'(?:withdraw|drop|remove|cancel) (?:the )?(?:requirement|rule) to (?:use|include) (.+?)(?: at least once)?'),
        ('required_remove',r'(.+?) (?:is|are) no longer required(?: at least once)?'),
        ('required_remove',r'no longer require (.+?)(?: at least once)?'),
        ('required_add',r'(?:at least (?:one|1)|one|a single) (?:of (?:(?:my|the) )?)?(?:lunch(?:es)?|meal(?:s)?|days?) (?:needs? to|must|has to|should) (?:include|use|contain) (.+)'),
        ('required_add',r'(?:use|include|require) (.+?) (?:at least once|in at least (?:one|1) (?:lunch|meal)|in one of (?:my |the )?(?:lunches|meals))'),
        ('required_add',r'(?:make sure|ensure) (.+?) (?:appears?|is used|is included) at least once')]
    for field,pattern in presence:
        match=re.fullmatch(pattern,clean,re.I)
        if match:
            names=foods(match.group(1))
            if names:return {**empty_quantity(),field:names}
    exclude=re.fullmatch(r'(?:leave out|omit|skip) (.+?)(?: from (?:all (?:of )?)?(?:(?:the|my) )?(?:lunches|meals|menu))?',clean,re.I)
    if exclude:
        phrase=exclude.group(1)
        foods=[x.strip() for x in re.split(r',|\band\b',phrase,flags=re.I) if x.strip()]
        forbidden=r'\b(?:add|use|include|replace|change|set|plan|buy|need|want|not|no|never|without|if|unless|except|but|also|only|or|must|should|from|every|all|keep|maintain|retain|lower|raise|increase|decrease|make|allow|avoid|exclude|require|ensure|have|found|bought|limit|kcal|calories|protein|goal|target|grams|because|allergic|please)\b'
        if (1<=len(foods)<=20 and all(re.fullmatch(r"[A-Za-z][A-Za-z '\-]{0,100}",f) for f in foods)
                and not re.search(forbidden,phrase,re.I)):
            return {**empty_quantity(),'excluded_add':foods}
    core=re.sub(r' (?:this time|throughout (?:(?:this|my|the) )?(?:whole )?menu|across (?:(?:this|my|the) )?(?:whole )?menu)$','',clean,flags=re.I)
    patterns=[r'(?:i (?:can|will) eat )?only (.+?) for (?:(?:the|my) )?mains',
              r'only (.+?) mains (?:are )?(?:allowed|permitted)',
              r'(?:restrict|limit) (?:all (?:of )?)?(?:(?:my|the) )?(?:main dishes|mains) to (.+)']
    aliases={'chicken':'chicken','pork':'pork','beef':'beef','lamb':'lamb','duck':'duck',
             'fish':'fish','shrimp':'shrimp','prawn':'shrimp','prawns':'shrimp'}
    for pattern in patterns:
        match=re.fullmatch(pattern,core,re.I)
        if not match:continue
        names=[x.strip().casefold() for x in re.split(r',|\band\b',match.group(1),flags=re.I) if x.strip()]
        if names and len(names)<=7 and all(n in aliases for n in names):
            return {**empty_quantity(),'protein_groups':list(dict.fromkeys(aliases[n] for n in names))}
    return None


def combined_constraint_literal(text):
    """Compose ONLY fully recognized constraint clauses; otherwise use the model.

    Splitting requires an explicit new command, so food-name conjunctions are
    never split. Unrecognized stock, numeric, safety or schedule clauses prevent
    the entire shortcut. No partial edit is published.
    """
    command=r'(?:please\s+)?(?:omit|skip|leave out|include|use|require|withdraw|drop|remove|cancel|restrict|limit|only|make sure|ensure)\b'
    parts=re.split(r'\s*,?\s+and\s+(?='+command+r')',text,flags=re.I)
    if len(parts)<2:return simple_constraint_literal(text)
    result=empty_quantity()
    for part in parts:
        q=simple_constraint_literal(part)
        if q is None:return None
        for key in ['excluded_add','required_add','required_remove']:
            result[key]=list(dict.fromkeys([*result[key],*q[key]]))
            if len(result[key])>20:return None
        groups=q['protein_groups']
        if groups is not None:
            if result['protein_groups'] is not None and set(result['protein_groups'])!=set(groups):return None
            result['protein_groups']=groups
    added={n.casefold() for n in result['required_add']}
    if added & {n.casefold() for n in result['excluded_add']+result['required_remove']}:return None
    return result


def ordinary_literal(text,state):
    clean=text.strip().rstrip('.!?。！？').strip()
    constraint=combined_constraint_literal(clean)
    if constraint is not None:return {**empty_intent('plan'),'quantity':constraint}
    if re.fullmatch(r'(?:remove|clear|drop) all (?:numeric )?(?:nutrient |nutrition )?(?:targets|goals)(?:[.;] keep all stock and (?:the )?menu length)?',clean,re.I):
        return {**empty_intent('plan'),'quantity':{**empty_quantity(),'clear_targets':True}}
    if re.fullmatch(r'(?:make (?:this|it) (?:a )?)?dish[ -]only(?: plan)?(?:,? (?:without|with no) automatic (?:staple or vegetable|staple or side|staple and side) additions)?',clean,re.I):
        return {**empty_intent('plan'),'quantity':{**empty_quantity(),'complete_lunch':False}}
    slots=state.get('quantity_pending') or {}
    if not re.search(r'\d',clean) and re.fullmatch(r"(?:only )?(?:update|correct|change)(?: the)? (?:energy|calorie|protein|fat|carbohydrate) (?:minimum|maximum|min|max) unit to (?:grams|g|kcal|kilocalories)(?:[;,] (?:retain|keep|keeping) (?:its |the )?value)?",clean,re.I):
        nutrient=next((n for word,n in [('protein','protein_g'),('carbohydrate','carbohydrate_g'),('fat','fat_g'),('energy','energy_kcal'),('calorie','energy_kcal')] if re.search(r'\b'+word+r'\b',clean,re.I)),None)
        bound='max' if re.search(r'\b(?:maximum|max)\b',clean,re.I) else 'min'
        if bound in slots.get('target_units',{}).get(nutrient,{}):
            unit='kcal' if re.search(r'\b(?:kcal|kilocalories)\b',clean,re.I) else 'g'
            q={**empty_quantity(),'target_updates':[{'nutrient':nutrient,'bound':bound,'value':None,'unit':unit}]}
            return {**empty_intent('plan'),'quantity':q}
    match=re.fullmatch(r'(?:the|my) (.+?) is (.+?)[.;] keep its existing (?:weight|amount)',clean,re.I)
    if match:
        original,phrase=match.groups()
        names={i['ingredient'].casefold():i['ingredient'] for i in slots.get('items',[])}
        if original.casefold() in names:
            form='raw' if re.search(r'\braw\b',phrase,re.I) else 'dry' if re.search(r'\bdry\b',phrase,re.I) else 'cooked' if re.search(r'\bcooked\b',phrase,re.I) else None
            q={**empty_quantity(),'inventory_mode':'patch','items':[{'ingredient':phrase,'operation':'set','quantity':None,'unit':None,'state':form,'basis_confirmed':False,'replaces':names[original.casefold()]}]}
            return {**empty_intent('plan'),'ingredient_context':'inventory','quantity':q}
    return None


def prep_literals(text):
    """Supplement only unambiguous asserted literals; never fix by guessing."""
    updates={}
    for pattern,key,value in [
        (r'weekend[ -]only','strategy','weekend_only'),(r'split[ -]week','strategy','split_week'),
        (r'moderate repetition','repetition','moderate'),(r'five (?:different|distinct) mains','repetition','variety'),
        (r'few batches','repetition','few_batches')]:
        for match in re.finditer(pattern,text,re.I):
            if re.search(r"not\b|n't\b|without\b|no longer|不要|不想",text[max(0,match.start()-30):match.start()],re.I):continue
            if key in updates and updates[key]!=value:raise ValueError('Conflicting preparation preferences')
            updates[key]=value
    first=re.search(r'\bfirst lunch (?:is|on|:)\s*(?:Monday\s+)?(\d{4}-\d{2}-\d{2}) at (\d{2}:\d{2})(?: in ([A-Za-z_]+/[A-Za-z_]+))?',text,re.I)
    if first:
        day,time,zone=first.groups();date.fromisoformat(day);datetime.strptime(time,'%H:%M')
        updates.update(first_lunch_date=day,lunch_time=time)
        if zone:ZoneInfo(zone);updates['timezone']=zone
    prep=re.search(r'\bprep(?:are|aration)? on (\d{4}-\d{2}-\d{2}) from (\d{2}:\d{2}) to (\d{2}:\d{2})',text,re.I)
    if prep:
        day,start,end=prep.groups();a=datetime.fromisoformat(day+'T'+start);b=datetime.fromisoformat(day+'T'+end)
        if b<=a:raise ValueError('Give an explicit valid preparation end date and time')
        updates.update(prep_start=a.isoformat(timespec='minutes'),prep_end=b.isoformat(timespec='minutes'))
    return updates


def project_owned_literals(parsed,text):
    """Restore user-stated qualifiers/decisions, never estimate missing data."""
    q=parsed.get('quantity');changes=[]
    if not q or parsed.get('ingredient_context')!='inventory':return changes
    from decimal import Decimal
    from .food_lookup import terms
    pattern=r'(?<![\w.])(?P<amount>\d+(?:\.\d+)?)\s*(?P<unit>kg|kilograms?|g|grams?)\b\s*(?:of\s+)?(?P<food>.+?)(?=[,;.?!]|\s+and\s+(?:\d|keep|use|add|plan)\b|$)'
    matches=list(re.finditer(pattern,text,re.I))
    for item in q['items']:
        if item.get('quantity') is None or item.get('unit') not in {'g','kg'}:continue
        candidates=[]
        for match in matches:
            unit='kg' if match['unit'].lower().startswith('k') else 'g'
            if unit!=item['unit'] or Decimal(match['amount'])!=Decimal(item['quantity']):continue
            phrase=match['food'].strip()
            if re.search(r'\b(?:add|use|plan|keep|make|have|found|want|need)\b|\d',phrase,re.I):continue
            original=set(terms(phrase));model=set(terms(item['ingredient']))-{'raw','dry','cooked','edible'}
            if model and model<=original:candidates.append(phrase)
        if len(candidates)!=1:continue
        phrase=candidates[0]
        forms=[form for form in ['raw','dry','cooked'] if re.search(r'\b'+form+r'\b',phrase,re.I)]
        # Form moves to its own field, while species, cut, farming/packaging etc.
        # remain literal identity text. "Edible" describes weighing, not a species.
        identity=re.sub(r'^\s*(?:(?:raw|dry|cooked|edible)\s+)+','',phrase,flags=re.I).strip()
        if item['ingredient']!=identity:item['ingredient']=identity;changes.append('source_food_qualifiers')
        if len(forms)==1 and item['state']!=forms[0]:item['state']=forms[0];changes.append('source_input_form')
    if q['items']:
        positive=bool(re.search(r'\buse (?:it|them|this|these) (?:in )?at least (?:one|once)|\bmust (?:use|include) (?:it|them|this|these)\b',text,re.I))
        negative=bool(re.search(r'optional stock|(?:does|do) not have to appear|not required|need not (?:appear|include)',text,re.I))
        if positive and negative:raise ValueError('Confirm whether the new stock is required or optional')
        if positive or negative:
            decision=positive
            if q['addition_use']!=decision:q['addition_use']=decision;changes.append('source_inclusion_decision')
    return changes
