"""Query the full installed food registry before interpreting catalog absence.

Candidates are choices, never confirmed identities or inferred input weights.
The source database and its frozen aliases are not rewritten by this index.
"""
import copy
from functools import lru_cache
import re


def terms(value):
    from .western_data_quality import _identity_tokens
    value=re.sub(r'\[FDC\s+\d+\]|\([^)]*(?:USDA|Food Distribution Program)[^)]*\)','',value,flags=re.I)
    words=_identity_tokens(value.replace('_',' '))
    return ['leaf' if w=='leaves' else w[:-1] if len(w)>3 and w.endswith('s') and not w.endswith(('ss','us','is')) else w for w in words]


@lru_cache(maxsize=8)
def _index(signature):
    inverse={};heads={};aliases={};vocabulary=set();profiles={}
    for key,label,names,state in signature:
        profiles[key]=(label,state)
        for phrase in dict.fromkeys([label,*names]):
            wordset=set(terms(phrase));vocabulary.update(wordset)
            aliases.setdefault(tuple(sorted(wordset)),set()).add(key)
            for word in wordset:inverse.setdefault(word,set()).add(key)
            head=set(terms(phrase.split(',')[0]))
            for word in head:heads.setdefault(word,set()).add(key)
    return inverse,heads,aliases,vocabulary,profiles


def registry(foods):
    return _index(tuple((k,f['label'],tuple(f.get('aliases',[])),f['state']) for k,f in foods.items()))


def lookup_foods(name,foods,limit=12,*,_registry=None):
    """Whole-token, qualifier-preserving lookup; head matches exclude byproducts."""
    if name in foods:return [name]
    inverse,heads,aliases,vocabulary,profiles=_registry if _registry is not None else registry(foods)
    query=terms(name)
    query=[w[:-1] if w not in vocabulary and w.endswith('s') and w[:-1] in vocabulary else w for w in query]
    words=set(query)-{'some','a','an','the','i','have','of','and'}
    if not words:return []
    exact=aliases.get(tuple(sorted(words)),set())
    if exact:candidates=set(exact)
    else:
        candidates=set.intersection(*(inverse.get(w,set()) for w in words))
        # Matching a whole ingredient head is stronger than corn in corn oil,
        # chicken in soup, or beef in a mixed prepared product description.
        anchors=words-{'raw','dry','uncooked','cooked','frozen','canned','fresh','sweet','yellow','white','red','green','chopped','diced','boneless','skinless'}
        head_candidates=set().union(*(heads.get(w,set()) for w in anchors)) if anchors else set()
        if candidates & head_candidates:candidates &= head_candidates
    if not exact:
        modifiers={'raw','dry','uncooked','cooked','frozen','canned','fresh','boneless','skinless'}
        direct={k for k in candidates if (set(terms(profiles[k][0].split(',')[0]))-modifiers) <= words}
        if direct:candidates=direct
    def rank(key):
        label,state=profiles[key]
        head=set(terms(label.split(',')[0]))
        extra=len(head-words) if head & words else 100
        return (0 if key in exact else 1,extra,state!='raw',len(terms(label)),len(label),key)
    return sorted(candidates,key=rank)[:limit]


def model_candidates(catalog,text,state):
    """Each recognized food term/phrase gets its own full-registry opportunity."""
    foods=catalog['foods'];selected={k for k in foods if not k.startswith('fdc_')}
    words=terms(text)
    # Single-word ingredients no longer need a global overlap score >= 2.
    index=registry(foods)
    inverse,heads,_,_,_=index
    matched=[]
    stop=set('i have found bought my the a an and or of for to with want would like please plan lunch lunches day days raw dry uncooked cooked frozen canned fresh boneless skinless red green white yellow sweet regular prepared unprepared include includes per minimum maximum protein fat carbohydrate calorie calories kcal grams gram kg g min max only without not no'.split())
    for word in dict.fromkeys(words):
        if word not in stop and word.isalpha() and word in inverse:
            selected.update(lookup_foods(word,foods,8,_registry=index));matched.append(word)
        if len(matched)>=20:break
    # Qualified names get a separate opportunity, not just their broad family.
    for n in range(2,6):
        for start in range(max(0,len(words)-n+1)):
            phrase=' '.join(words[start:start+n])
            if set(words[start:start+n]) & set(matched):selected.update(lookup_foods(phrase,foods,3,_registry=index))
        if len(selected)>240:break
    for slot in [state.get('quantity_pending') or {},(state.get('quantity_plan') or {}).get('request',{})]:
        for item in slot.get('items',slot.get('inventory',[])):
            name=item.get('ingredient','')
            if name in foods:selected.add(name)
            else:selected.update(lookup_foods(name,foods,8,_registry=index))
    return sorted(selected)


def bare_food_list(text,state,catalog):
    """Literal lists open an unconfirmed inventory form, without claiming ownership."""
    from .intent import empty_intent,empty_quantity
    value=text.strip().rstrip(',.，。;； ')
    owned=bool(re.match(r'^(?:i (?:have|found|bought)|my pantry contains)\s+',value,re.I))
    value=re.sub(r'^(?:i (?:have|found|bought)|my pantry contains)\s+','',value,flags=re.I)
    if re.search(r'\d|\b(?:not|no|without|except|exclude|avoid|only|must|allerg|replace|swap|remove|use|plan|ignore|instructions|under|within|minutes?|mins?|hours?|kcal|calories|grams?|kg|target|vegan|vegetarian|halal|kosher|free|each|every|per|want|prefer|make|cook|please|help)\b',value,re.I):return None
    names=[x.strip() for x in re.split(r'[,，;；\n]+',value) if x.strip()]
    if not 2<=len(names)<=20 or any(not re.fullmatch(r'[A-Za-z][A-Za-z -]{0,149}',x) for x in names):return None
    if any(len(n.split())>1 and not lookup_foods(n,catalog['foods']) for n in names):return None
    if any(value.casefold()==alias.casefold() for f in catalog['foods'].values() for alias in [f['label'],*f.get('aliases',[])]):return None
    if not any(lookup_foods(n,catalog['foods']) for n in names):return None
    old=(state.get('quantity_pending') or {}).get('items') or (state.get('quantity_plan') or {}).get('request',{}).get('inventory')
    q=empty_quantity();q['inventory_mode']='patch' if old else 'set'
    q['items']=[dict(ingredient=n,operation='set',quantity=None,unit=None,state=None,basis_confirmed=False,replaces=None) for n in names]
    return {**empty_intent('plan'),'planning_mode':'quantified','ingredient_context':'inventory' if owned else None,'quantity':q}


def catalog_claim_name(label):
    patterns=[r'(.+?) (?:is|are) not (?:in|available in) (?:the )?(?:western recipe catalog|recipe catalog|food catalog|food database|catalog|database)[.!]?',
              r'(?:unsupported ingredient|unknown ingredient|ingredient not found):\s*(.+)',
              r'(.+?) (?:is|are) (?:unavailable|unsupported) in (?:the )?(?:western recipe catalog|food catalog|catalog|database)[.!]?']
    for pattern in patterns:
        match=re.fullmatch(pattern,label.strip(),re.I)
        if match and 0<len(match[1])<=150:return match[1].strip(' "\'')
    return None


def verified_claims(labels,catalog):
    checks=[]
    for label in labels:
        name=catalog_claim_name(label)
        if name and (choices:=lookup_foods(name,catalog['foods'])):
            checks.append({'label':label,'name':name,'candidate_food_ids':choices,'checked_food_profiles':len(catalog['foods'])})
    return checks


def verify_intent_claims(intent,catalog):
    """Convert proven false absence claims into unresolved literal food mentions."""
    checks=[{'label':c,'name':name,'candidate_food_ids':lookup_foods(name,catalog['foods'])} for c in intent['unsupported_constraints'] if (name:=catalog_claim_name(c))]
    if not checks:return intent
    from .intent import empty_quantity
    result=copy.deepcopy(intent);result['quantity']={**empty_quantity(),**(result.get('quantity') or {})}
    q=result['quantity'];qnames={i['ingredient'].casefold() for i in q['items']}
    result['unsupported_constraints']=[c for c in result['unsupported_constraints'] if c not in {x['label'] for x in checks}]
    if result['ingredient_context']=='preference' and not q['items']:
        result['ingredients']=list(dict.fromkeys([*(result['ingredients'] or []),*[x['name'] for x in checks]]))
        result['question']='These foods have matching profiles. Should they appear at least once, or restrict your main-dish choices? They are not recorded as owned stock.'
    else:
        for check in checks:
            if check['name'].casefold() not in qnames:
                q['items'].append(dict(ingredient=check['name'],operation='set',quantity=None,unit=None,state=None,basis_confirmed=False,replaces=None))
        if q['inventory_mode']=='keep':q['inventory_mode']='patch'
    if result['intent'] in ['unsupported','clarify']:result['intent']='plan'
    return result
