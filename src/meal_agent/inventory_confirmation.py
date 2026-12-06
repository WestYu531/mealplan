"""Human-readable inventory confirmation; submissions use validated local intents."""
import hashlib
import json

from .intent import empty_intent,empty_quantity
from .western_conversation import get_lexicon
from .western_data_quality import classify_ingredient
from .quantified import grams

UNKNOWN='Other / not sure'
REMOVE='Remove from inventory'


def confirmation_rows(pending,catalog,*,only_missing=False):
    lexicon=get_lexicon(catalog)
    rows=[]
    for item in pending.get('items',[]):
        name=item['ingredient']
        match=classify_ingredient(name,lexicon,catalog['foods'])
        identity=match.get('food_id') if match['status']=='exact' else None
        if name in catalog['foods'] and (not item.get('identity_question') or (item.get('basis_confirmed') and item.get('state')==catalog['foods'][name]['state'])):identity=name
        candidates=[k for k in match.get('candidate_food_ids',[]) if k in catalog['foods']]
        # Related cuts are choices to confirm, never automatic substitutions.
        if not identity and not candidates and not catalog.get('runtime_repository'):
            tokens=set(name.casefold().replace('_',' ').split())
            candidates=[k for k,f in catalog['foods'].items()
                if any(t in f['label'].casefold().split(',')[0].split() for t in tokens if len(t)>2)]
            # Broad phrases such as 'some vegetables' still stay in their family.
            for category in lexicon['categories']:
                if any((alias.casefold() in name.casefold() if not alias.isascii() else
                        set(alias.casefold().split()) <= tokens) for alias in category['aliases']):
                    candidates.extend(k for k in category['candidate_food_ids'] if k in catalog['foods'])
        choices=list(dict.fromkeys([identity] if identity else candidates))
        rows.append({'original':name,'identity':identity,'choices':choices,
            'quantity':item.get('quantity'),'unit':item.get('unit'),
            'basis_confirmed':bool(identity and item.get('basis_confirmed') and item.get('state')==catalog['foods'][identity]['state']),
            'needs_total':bool(item.get('needs_total')),
            'needs_input_weight':(item.get('state')=='cooked' and not (identity and catalog['foods'][identity].get('source_form')=='cooked')) or item.get('unit') not in [None,'g','kg']})
    if only_missing:
        def missing(row):
            if (not row['identity'] or not row['basis_confirmed'] or row['quantity'] is None or
                    row['unit'] not in ['g','kg'] or row['needs_total'] or row['needs_input_weight']):return True
            try:grams(str(row['quantity']),row['unit'])
            except (ValueError,TypeError):return True
            return False
        rows=[r for r in rows if missing(r)]
    return rows


def confirmation_intent(pending,catalog,selections,days,use_each,*,only_missing=False):
    """Validate the complete form before applying any change to the saved draft."""
    if type(days) is not int or not 1<=days<=3:raise ValueError('Choose 1–3 lunches.')
    rows=confirmation_rows(pending,catalog,only_missing=only_missing)
    if len(selections)!=len(rows):raise ValueError('The ingredient list changed. Please refresh the form.')
    q=empty_quantity();q.update(inventory_mode='patch' if only_missing else 'set',addition_use=use_each)
    edited={r['original'] for r in rows}
    chosen={r['identity'] for r in confirmation_rows(pending,catalog) if r['original'] not in edited and r['identity']}
    for row,selection in zip(rows,selections):
        identifier=selection['food']
        if identifier==REMOVE:
            # Explicit removal also clears any requirement referring to that row.
            q['required_remove'].append(row['original'])
            if only_missing:q['items'].append(dict(ingredient=row['original'],operation='remove',quantity=None,unit=None,state=None,basis_confirmed=False,replaces=None))
            continue
        if identifier not in catalog['foods']:
            raise ValueError('Choose a specific food for '+row['original']+', or remove it from inventory. If unsure, keep the form open and tell me more in chat.')
        if identifier in chosen:raise ValueError('Two rows select the same food. Enter its total in one row and remove the duplicate row.')
        if identifier not in row['choices']:raise ValueError('Choose a related food for '+row['original']+'. To change food families, update it in chat.')
        chosen.add(identifier)
        amount=selection.get('quantity');unit=selection.get('unit')
        if amount is None:raise ValueError('Enter the amount for '+row['original']+'.')
        try:grams(str(amount),unit)
        except (ValueError,TypeError):raise ValueError('Enter a nonnegative amount in g or kg for '+row['original']+'.')
        if not selection.get('basis_confirmed'):
            raise ValueError('Confirm the weighing form for '+row['original']+'. Cooked or bone-in weights cannot be used as raw edible weights.')
        # Submit the full selected reference, not a key such as 'salmon' that
        # intentionally also names an unresolved category in natural-language chat.
        q['items'].append({'ingredient':catalog['foods'][identifier]['label'],'operation':'set','quantity':str(amount),'unit':unit,
            'state':catalog['foods'][identifier]['state'],'basis_confirmed':True,'replaces':row['original']})
        if use_each:q['required_add'].append(identifier)
    return {**empty_intent('plan'),'planning_mode':'quantified','ingredient_context':'inventory','days':days,'quantity':q}


def render_inventory_confirmation(pending,catalog,action,session_name):
    import streamlit as st
    rows=confirmation_rows(pending,catalog,only_missing=True)
    if not rows:
        if pending.get('inventory_confirmed'):
            if type(pending.get('days')) is int and st.button('Generate plan',key='stock_ready_plan'):
                action('Generate the plan with my confirmed ingredients.',empty_intent('plan'));st.rerun()
            return
        if st.button('These ingredients are my stock',key='stock_confirm_ownership'):
            parsed={**empty_intent('plan'),'planning_mode':'quantified','ingredient_context':'inventory'}
            action('These ingredients are my stock.',parsed);st.rerun()
        return
    # A changed chat draft gets new widgets; ordinary rerenders retain form edits.
    signature=hashlib.sha256(json.dumps(['related-foods-v2',session_name,pending],sort_keys=True,default=str).encode()).hexdigest()[:12]
    prefix='stock_'+signature
    st.subheader('Fill in the missing ingredient details')
    kept=len(confirmation_rows(pending,catalog))-len(rows)
    st.caption(('Your '+str(kept)+' confirmed ingredients are kept. ' if kept else '')+'Only missing details are shown below.')
    st.caption('Use grams in the exact selected reference form. Cooked, canned and frozen profiles remain separate from raw inputs; no yield conversion is inferred.' if catalog.get('runtime_repository') else 'Weigh raw edible meat/vegetables without bones, dry grains, and packaged foods as sold.')
    labels={k:f['label'] for k,f in catalog['foods'].items()}
    def label(key):return labels.get(key,key)
    with st.form(prefix):
        heads=st.columns([2,4,2,1])
        for column,title in zip(heads,['You mentioned','Specific food','Amount','Unit']):column.markdown('**'+title+'**')
        selections=[]
        for index,row in enumerate(rows):
            key=prefix+'_'+str(index)
            cols=st.columns([2,4,2,1])
            cols[0].write(row['original'])
            options=[UNKNOWN,*row['choices'],REMOVE]
            selected=cols[1].selectbox('Specific food for '+row['original'],options,
                index=options.index(row['identity']) if row['identity'] else 0,
                format_func=label,key=key+'_food',label_visibility='collapsed')
            try:quantity=float(row['quantity']) if row['quantity'] is not None and not row['needs_total'] and not row['needs_input_weight'] else None
            except (ValueError,TypeError):quantity=None
            amount=cols[2].number_input('Amount for '+row['original'],min_value=0.0,value=quantity,
                step=1.0,key=key+'_amount',label_visibility='collapsed')
            unit=cols[3].selectbox('Unit for '+row['original'],['g','kg'],index=1 if row['unit']=='kg' else 0,
                key=key+'_unit',label_visibility='collapsed')
            confirmed=st.checkbox('For '+row['original']+': food type and weighing form confirmed',
                value=row['basis_confirmed'],key=key+'_basis',
                help='The selected food must match what you own. Confirm raw edible meat/vegetables without bones, dry grains, or packaged foods as sold. Cooked weights cannot be converted.')
            if not row['choices']:st.caption('No matching food is currently available for this name. Tell me a more specific name in chat, or explicitly remove this row.')
            if row['needs_input_weight']:st.caption('The earlier amount used a cooked weight or unsupported unit. Enter a new edible input weight in g or kg; no conversion was made.')
            if row['needs_total']:st.caption('Enter the current total for this ingredient; previous amounts were not combined.')
            selections.append({'food':selected,'quantity':amount,'unit':unit,'basis_confirmed':confirmed})
        days=pending.get('days')
        if type(days) is not int or not 1<=days<=3:
            days=st.selectbox('Number of lunches',[None,1,2,3],index=0,
                format_func=lambda value:'Choose lunch days' if value is None else str(value),key=prefix+'_days')
        else:st.caption(f'{days} lunches · your existing goal and preferences are kept.')
        use_each=st.checkbox('Use each listed ingredient at least once',value=False,key=prefix+'_use_each',
            help='Existing ingredient requirements are retained even when this is unchecked.')
        st.caption('No automatic bone removal or cooked-weight conversion. If your food is not listed, choose Other / not sure and tell me more in chat.')
        submitted=st.form_submit_button('Confirm and plan',type='primary')
    if submitted:
        try:parsed=confirmation_intent(pending,catalog,selections,days,use_each,only_missing=True)
        except ValueError as exc:st.warning(str(exc));return
        action('Confirm the selected foods, input weights and lunch days; keep my other conditions.',parsed)
        st.rerun()
