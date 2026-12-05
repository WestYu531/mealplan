"""English five-day workspace, sharing one state across form, chat and buttons."""
import copy
import html
from datetime import date,datetime,time,timedelta
import json
import math
from pathlib import Path
import uuid
from zoneinfo import ZoneInfo

import streamlit as st

from .intent import empty_quantity,IntentResponseError
from .meal_prep_conversation import empty_prep_intent,PrepIntentParser
from .meal_prep_data import load_prep_library,review_markdown
from .meal_prep_storage import load_prep_state,prep_session_path,render_prep_plan
from .meal_prep_workflow import execute_prep_turn
from .quantified import display_number,display_row,parse_inventory_lines,validate_request
from .view_model import meal_card,shopping_items
from .western_ui import (EXAMPLE_INVENTORY,inventory_entries,inventory_inputs,inventory_options,inventory_rows,
                         pills_html,set_inventory)


AUTO='auto'  # Explicit option: Streamlit shows a None selectbox value as "nothing selected".
SAFETY_KEYS=['cold_chain','microwave','thermometer']
TIMEZONES={'America/Los_Angeles':'Pacific (Los Angeles)','America/Denver':'Mountain (Denver)','America/Phoenix':'Arizona (Phoenix)',
           'America/Chicago':'Central (Chicago)','America/New_York':'Eastern (New York)','America/Anchorage':'Alaska (Anchorage)',
           'Pacific/Honolulu':'Hawaii (Honolulu)','Europe/London':'London','Asia/Shanghai':'China (Shanghai)','UTC':'UTC'}
EQUIPMENT={'hob':'Hob','oven':'Oven','grill_pan':'Grill pan'}
REPETITION={'variety':'Five different mains','moderate':'At most two lunches per main','few_batches':'At most three lunches per main'}


def _initial_dates():
    today=datetime.now(ZoneInfo('America/Los_Angeles')).date();monday=today+timedelta(days=(7-today.weekday())%7 or 7)
    return monday,monday-timedelta(days=1),monday+timedelta(days=2)


def _when(value):
    """ISO timestamp -> 'Sun Nov 29, 2:00 pm'."""
    moment=datetime.fromisoformat(value)
    return moment.strftime('%a %b ')+str(moment.day)+', '+_clock(moment)


def _clock(moment):
    return moment.strftime('%I:%M').lstrip('0')+' '+moment.strftime('%p').lower()


def _window(start,end):
    a,b=datetime.fromisoformat(start),datetime.fromisoformat(end)
    return _when(start)+'–'+(_clock(b) if a.date()==b.date() else _when(end))


def _item_rows(items,catalog):
    """Saved prep items -> inventory rows; foods still awaiting confirmation in chat are left out."""
    names={key:name for name,key in inventory_options(catalog).items()}
    rows=[]
    for item in items:
        if item.get('ingredient') in names and item.get('quantity') is not None:
            rows.append({'Ingredient':names[item['ingredient']],'Amount':float(item['quantity']),'Unit':item.get('unit') if item.get('unit') in ('g','kg') else 'g'})
    return rows


def _hydrate(state,catalog,name):
    # Streamlit drops widget values when another workspace is shown, so reload when they are missing.
    if st.session_state.get('prep_form_loaded_for')==name and 'p4_first' in st.session_state:return
    draft=state['draft'];lunch=draft.get('lunch',{});monday,sunday,wednesday=_initial_dates()
    def stamp(key,default):
        try:return datetime.fromisoformat(draft.get(key) or default)
        except (ValueError,TypeError):return datetime.fromisoformat(default)
    a=stamp('prep_start',sunday.isoformat()+'T14:00');b=stamp('prep_end',sunday.isoformat()+'T18:00')
    c=stamp('second_prep_start',wednesday.isoformat()+'T18:00');d=stamp('second_prep_end',wednesday.isoformat()+'T20:00')
    try:first=date.fromisoformat(draft.get('first_lunch_date',monday.isoformat()))
    except (ValueError,TypeError):first=monday
    try:lunch_clock=time.fromisoformat(draft.get('lunch_time') or '12:00')
    except (ValueError,TypeError):lunch_clock=time(12)
    values={'first':first,'lunch_time':lunch_clock,
        'timezone':draft.get('timezone','America/Los_Angeles'),'prep_date':a.date(),'prep_time':a.time(),'prep_end_time':b.time(),
        'second_date':c.date(),'second_time':c.time(),'second_end_time':d.time(),'strategy':draft.get('strategy','weekend_only'),
        'repetition':draft.get('repetition','moderate'),'equipment':draft.get('equipment',['hob','oven']),
        'freezer':draft.get('freezer',False),'safety':all(draft.get(k,False) for k in SAFETY_KEYS),
        'future_supply':draft.get('future_supply_confirmed',False),'basis':bool(state['inventory_confirmed'] and not state['awaiting_basis']),
        'groups':lunch.get('protein_groups',[]),'excluded':lunch.get('excluded',[]),'required':lunch.get('required_ingredients',[]),
        'side':lunch.get('side_recipe_id') or AUTO,'staple':lunch.get('staple_component_id') or AUTO,'adjust':lunch.get('allow_portion_adjustment',False)}
    for macro in ['energy_kcal','protein_g','fat_g','carbohydrate_g']:
        for bound in ['min','max']:
            value=lunch.get('targets',{}).get(macro,{}).get(bound)
            try:parsed=float(value) if value is not None else None
            except (ValueError,TypeError):parsed=None
            values[macro+'_'+bound]=parsed if parsed is not None and math.isfinite(parsed) and parsed>=0 else None
    st.session_state['p4_defaults']={'p4_'+key:value for key,value in values.items()}
    for key,value in values.items():st.session_state['p4_'+key]=value
    set_inventory(_item_rows(state['items'],catalog),'p4')
    st.session_state['p4_unshown_items']=sum(1 for i in state['items'] if i.get('ingredient') not in catalog['foods'] or i.get('quantity') is None)
    st.session_state['prep_form_loaded_for']=name


def _session_row(label,date_key,start_key,end_key):
    head,day,start,arrow,end=st.columns([1.2,2,1.4,0.3,1.4],vertical_alignment='center')
    head.markdown(f'<div class="mp-colhead">{label}</div>',unsafe_allow_html=True)
    day.date_input(label+' date',key=date_key,label_visibility='collapsed',format='MM/DD/YYYY')
    start.time_input(label+' start',key=start_key,label_visibility='collapsed',step=900)
    arrow.markdown('→')
    end.time_input(label+' end',key=end_key,label_visibility='collapsed',step=900)


def _render_form(catalog,library,action,has_plan):
    ss=st.session_state
    for key,value in ss.get('p4_defaults',{}).items():
        if key not in ss:ss[key]=copy.deepcopy(value)  # Hidden or unmounted fields lose their values; restore the loaded ones.
    with st.container(key='p4_card_when'):
        st.markdown('<div class="mp-section">① When</div>',unsafe_allow_html=True)
        a,b,c=st.columns(3)
        a.date_input('Week starting (Monday)',key='p4_first',format='MM/DD/YYYY')
        b.time_input('Lunch at',key='p4_lunch_time',step=900)
        zones=dict(TIMEZONES)
        if ss.get('p4_timezone') and ss['p4_timezone'] not in zones:zones[ss['p4_timezone']]=ss['p4_timezone']
        c.selectbox('Timezone',list(zones),format_func=zones.get,key='p4_timezone')
        strategy=st.radio('Cooking sessions',['weekend_only','split_week'],horizontal=True,key='p4_strategy',
                          format_func=lambda x:'One session' if x=='weekend_only' else 'Two sessions (second one mid-week)')
        _session_row('Session 1','p4_prep_date','p4_prep_time','p4_prep_end_time')
        if strategy=='split_week':
            _session_row('Session 2','p4_second_date','p4_second_time','p4_second_end_time')
            st.checkbox('Ingredients for session 2 will still be usable on that day',key='p4_future_supply',
                        help='Raw ingredients bought for the second session have their own storage limits; check them before planning.')
        st.caption('Session times are your plan, not a cooking-time estimate. Storage time is counted from the start of each session.')
    with st.container(key='p4_card_have'):
        head,example=st.columns([4,1],vertical_alignment='center')
        head.markdown('<div class="mp-section">② What you have</div>',unsafe_allow_html=True)
        if example.button('Fill example',key='p4_example',width='stretch'):
            set_inventory(inventory_rows(parse_inventory_lines(EXAMPLE_INVENTORY,catalog),catalog),'p4')
        rows=inventory_inputs(catalog,'p4')
        if ss.get('p4_unshown_items'):
            st.warning(f"{ss['p4_unshown_items']} ingredient(s) from chat still need confirming, so they are not listed here. "
                       'Confirm or remove them in chat first; updating from this form would drop them.')
        filled=any(r['Ingredient'] or r['Amount'] for r in rows)
        if filled:
            st.checkbox('Weights are raw, dry or as sold (not cooked)',key='p4_basis')
        else:
            st.caption('Leave empty to buy everything.')
    with st.container(key='p4_card_setup'):
        st.markdown('<div class="mp-section">③ Your setup</div>',unsafe_allow_html=True)
        equipment,storage,variety=st.columns(3,gap='large')
        equipment.markdown('**Equipment**')
        equipment.pills('Cooking equipment',list(EQUIPMENT),format_func=EQUIPMENT.get,selection_mode='multi',key='p4_equipment',label_visibility='collapsed')
        storage.markdown('**Storage and reheating**')
        storage.checkbox('Kept cold, microwaved to 74 °C',key='p4_safety',
                         help='Required. I keep lunches at 4 °C or colder on the way to and at work, and reheat them in a microwave '
                              'until a food thermometer reads 74 °C. This planner only supports chilled or frozen lunches reheated this way.')
        storage.checkbox('I have freezer space (−18 °C)',key='p4_freezer',
                         help='Needed when a lunch is eaten more than 72 hours after its cooking session starts.')
        variety.markdown('**Variety**')
        variety.selectbox('Main-dish repetition',list(REPETITION),format_func=REPETITION.get,key='p4_repetition',label_visibility='collapsed')
    sides={r['id']:r['title'] for r in catalog['recipes'] if r['role']=='vegetable_side'}
    staples={r['id']:r['title'] for r in catalog['lunch_composition']['staples']}
    foods=list(catalog['foods']);label=lambda x:catalog['foods'][x]['aliases'][0]
    with st.container(key='p4_card_prefs'):
        st.markdown('<div class="mp-section">④ Your preferences</div>',unsafe_allow_html=True)
        lunches,likes,avoid=st.columns(3,gap='large')
        lunches.markdown('**Lunches**')
        lunches.selectbox('Staple',[AUTO,*staples],format_func=lambda x:staples.get(x,'Auto'),key='p4_staple',
                          help='Added when the main dish has no staple of its own.')
        lunches.selectbox('Vegetable side',[AUTO,*sides],format_func=lambda x:sides.get(x,'Auto'),key='p4_side',
                          help='The same side for every lunch. A fixed choice also limits later swaps.')
        likes.markdown('**What you like**')
        likes.multiselect('Meats',['chicken','pork','beef','lamb','duck','fish','shrimp'],key='p4_groups',placeholder='Any',
                          help='Main dishes come only from these protein groups. Leave empty for any.')
        likes.multiselect('Must use',foods,format_func=label,key='p4_required',placeholder='None',help='Each appears in at least one lunch.')
        avoid.markdown('**What you avoid**')
        avoid.multiselect('Exclude ingredients',foods,format_func=label,key='p4_excluded',placeholder='None',
                          help='Excluding an ingredient is not an allergy-safety check.')
    with st.expander('Nutrition targets per lunch (optional)'):
        for macro,text in [('energy_kcal','Energy (kcal)'),('protein_g','Protein (g)'),('fat_g','Fat (g)'),('carbohydrate_g','Carbohydrate (g)')]:
            a,b=st.columns(2)
            a.number_input(text+' minimum',min_value=0.0,value=None,key='p4_'+macro+'_min')
            b.number_input(text+' maximum',min_value=0.0,value=None,key='p4_'+macro+'_max')
        st.checkbox('Allow 0.75, 1, 1.25 or 1.5 main-dish portions to meet targets; added components stay at base portions',key='p4_adjust')
    pending=bool(ss.get('p4_unshown_items'))
    ready=ss.get('p4_safety') and ss.get('p4_equipment') and not pending
    submitted=st.button('Update five-day prep plan' if has_plan else 'Generate five-day prep plan',type='primary',key='p4_generate',disabled=not ready)
    if pending:
        st.caption('Confirm the ingredients waiting in chat (see ②) before updating from this form.')
    elif not ready:
        st.caption('To continue, confirm storage and reheating and choose at least one piece of equipment in ③.')
    if not submitted:return
    try:
        if filled and not ss.get('p4_basis'):raise ValueError('Confirm that the ingredient weights are raw, dry or as sold.')
        def dt(d,t):return datetime.combine(ss['p4_'+d],ss['p4_'+t])
        def window(d,start,end):
            begin=dt(d,start);finish=datetime.combine(begin.date(),ss['p4_'+end])
            if finish<=begin:finish+=timedelta(days=1)  # An end time before the start means the session runs past midnight.
            return begin.isoformat(timespec='minutes'),finish.isoformat(timespec='minutes')
        targets={}
        for macro in ['energy_kcal','protein_g','fat_g','carbohydrate_g']:
            bounds={bound:str(ss['p4_'+macro+'_'+bound]) for bound in ['min','max'] if ss['p4_'+macro+'_'+bound] is not None}
            if bounds:targets[macro]=bounds
        lunch=validate_request({'days':1,'complete_lunch':True,'inventory':inventory_entries(rows,catalog),
            'targets':targets,'protein_groups':ss['p4_groups'],'excluded':ss['p4_excluded'],
            'required_ingredients':ss['p4_required'],'side_recipe_id':None if ss['p4_side']==AUTO else ss['p4_side'],
            'staple_component_id':None if ss['p4_staple']==AUTO else ss['p4_staple'],'allow_portion_adjustment':ss['p4_adjust']},catalog)
        first=window('prep_date','prep_time','prep_end_time')
        second=window('second_date','second_time','second_end_time') if strategy=='split_week' else (None,None)
        request={'first_lunch_date':ss['p4_first'].isoformat(),'lunch_time':ss['p4_lunch_time'].strftime('%H:%M'),
            'timezone':ss['p4_timezone'],'prep_start':first[0],'prep_end':first[1],'second_prep_start':second[0],'second_prep_end':second[1],
            'strategy':strategy,'repetition':ss['p4_repetition'],'equipment':list(ss['p4_equipment']),'freezer':ss['p4_freezer'],
            **{k:bool(ss['p4_safety']) for k in SAFETY_KEYS},'future_supply_confirmed':bool(ss.get('p4_future_supply')),'lunch':lunch}
        action('Generate the five-day menu from my confirmed form conditions.',empty_prep_intent(),request);st.rerun()
    except (ValueError,TypeError,KeyError) as exc:st.error(str(exc)+' The saved plan is retained.')


def _storage_badge(handling):
    frozen=handling['storage']=='frozen'
    return f'<span class="mp-badge {"mp-frozen" if frozen else "mp-chilled"}">{"Freezer" if frozen else "Fridge"}</span>'


def _render_results(plan,catalog,library,state,action):
    sources={s['id']:s for s in library['guidance']['sources']}
    paused=bool(state['questions'] or state['pending_swap'])
    sessions={s['id']:(n,s) for n,s in enumerate(plan['prep_sessions'],1)}
    handlings=plan['daily_handling']
    st.markdown(f'<div class="mp-week"><h3>Your five lunches</h3><span>{sum(h["storage"]=="frozen" for h in handlings)} frozen · '
                f'{sum(h["storage"]!="frozen" for h in handlings)} in the fridge</span></div>',unsafe_allow_html=True)
    st.caption('Reheat every lunch in a covered, vented microwave-safe container until it reaches 74 °C in several places; bring sauces to a rolling boil. '
               f'[Storage and reheating guidance]({sources["FS_LEFTOVERS"]["url"]}) · [Freezing quality limitations]({sources["NCHFP_QUALITY"]["url"]})')
    with st.expander('About these estimates'):
        for warning in plan['warnings']:st.caption(warning)
    eligible_ids={r['id'] for r in library['reviews'] if r['eligible_for_m4']}
    for meal,handling in zip(plan['meals'],handlings):
        card=meal_card(meal,catalog);parts=[c['title'] for c in meal['components'] if c['role']!='protein_dish']
        main=next((c['title'] for c in meal['components'] if c['role']=='protein_dish'),meal['title'])
        number,session=sessions.get(handling['prep_session_id'],(1,None))
        cooked=_when(session['window_start']) if session else handling['prep_session_id']
        with st.container(key=f"p4_meal_card_{meal['day']}"):
            st.markdown(f'<div class="mp-day">Day {meal["day"]} · {_when(handling["eat_at"]).split(",")[0]} {_storage_badge(handling)}</div>'
                        f'<div class="mp-title">{html.escape(main)}</div>'
                        +(f'<div class="mp-meta">with {html.escape(" · ".join(parts))}</div>' if parts else '')+
                        f'<div class="mp-meta">{card["energy_kcal"]} kcal · P {card["protein_g"]} · C {card["carbohydrate_g"]} · F {card["fat_g"]} g</div>'
                        f'<div class="mp-meta">Cooked in session {number} ({html.escape(cooked)}) · eaten {handling["conservative_age_hours"]} h later · '
                        f'{html.escape(handling["take_from_storage"])}</div>',unsafe_allow_html=True)
            if handling.get('rice_handling'):
                st.info(handling['rice_handling'])
                st.markdown(f"[Rice-specific handling]({sources['USU_RICE']['url']}) · [One-hour rice chilling guidance]({sources['UCCE_RICE']['url']})")
            mains={r['id']:r['title'] for r in catalog['recipes'] if r['role']=='protein_dish' and r['id'] in eligible_ids and r['id']!=meal['recipe_id']}
            with st.expander('Swap main dish'):
                pick,go=st.columns([3,1],vertical_alignment='bottom')
                chosen=pick.selectbox('Alternative main for day '+str(meal['day']),[None,*mains],format_func=lambda x,t=mains:t.get(x,'Choose automatically'),
                                      key=f"p4_main_choice_{meal['day']}",disabled=paused)
                if go.button('Swap main',key=f"p4_swap_{meal['day']}",disabled=paused,width='stretch',help='Rebuilds cooking groups, storage and shopping.'):
                    intent=empty_prep_intent('replace');intent.update(swap_day=meal['day'],swap_recipe_id=chosen)
                    action(f"Replace lunch day {meal['day']}; keep all confirmed prep conditions.",intent);st.rerun()
            with st.expander('Components, methods and references'):
                for component in meal['components']:
                    st.write(component['role'].replace('_',' ').title()+': '+component['title'])
                    st.write(', '.join(catalog['foods'][k]['aliases'][0]+' '+display_number(v)+' g' for k,v in component['ingredients_g'].items()))
                    for step in component['steps']:st.caption(step)
                    from .provenance import component_sources
                    for line in component_sources(component):st.markdown(line)
    st.markdown('<div class="mp-week"><h3>Cooking plan</h3><span>Sequential tasks; no exact cooking times</span></div>',unsafe_allow_html=True)
    for number,(session_id,(n,session)) in enumerate(sessions.items(),1):
        with st.expander(f"Session {n} · {_window(session['window_start'],session['window_end'])}",expanded=True):
            for i,task in enumerate(session['ordered_tasks'],1):st.write(str(i)+'. '+task)
            st.info(session['cooling'])
            for batch in [b for b in plan['batches'] if b['session_id']==session_id]:
                st.write(f"**{batch['title']}** · {batch['portion_runs']} cooking run(s)")
                st.caption(batch['execution'])
                if batch.get('rice_handling'):st.caption(batch['rice_handling'])
            buy=[r for r in session['ingredient_requirements'] if float(r['purchase_g'])>0]
            if buy:
                st.markdown('**Buy for this session**')
                st.markdown(pills_html([(f"{catalog['foods'][r['ingredient']]['aliases'][0]} {display_number(r['purchase_g'])} g",'buy') for r in buy]),unsafe_allow_html=True)
            with st.expander('Ingredient amounts for this session'):
                st.dataframe([{'Food':catalog['foods'][r['ingredient']]['aliases'][0],'Required g':r['required_g'],'From stock g':r['from_stock_g'],'Buy g':r['purchase_g']}
                              for r in map(display_row,session['ingredient_requirements'])],hide_index=True,width='stretch')
    st.markdown('<div class="mp-week"><h3>Shopping list</h3><span>All sessions combined</span></div>',unsafe_allow_html=True)
    items=shopping_items(plan,catalog)
    if items:st.markdown(pills_html([(f"{i['name']} {i['grams']} g",'buy') for i in items]),unsafe_allow_html=True)
    else:st.caption('Nothing to buy: your stock covers every listed ingredient.')
    with st.expander('Full stock and purchase balance'):
        st.dataframe([{'Food':r['label'],'Required g':r['required_g'],'Available g':r['available_g'],'From stock g':r['from_stock_g'],
                       'Buy g':r['purchase_g'],'Remaining g':r['remaining_g']} for r in map(display_row,plan['ingredient_balance'])],hide_index=True,width='stretch')
    with st.expander('Nutrient and preparation guidance sources'):
        for source in library['guidance']['sources']:st.markdown(f"[{source['title']}]({source['url']}) — {source['notes']}")
    a,b=st.columns(2)
    a.download_button('Download five-day preparation plan',render_prep_plan(plan,catalog),'mealplan-five-day-prep.md',mime='text/markdown',key='p4_download',on_click='ignore',width='stretch')
    b.download_button('Download five-day plan JSON',json.dumps(plan,ensure_ascii=False,indent=2),'mealplan-five-day-prep.json',mime='application/json',key='p4_json',on_click='ignore',width='stretch')


def render_meal_prep(root):
    name=st.query_params.get('prep_session') or st.session_state.get('active_prep_session') or 'prep-'+uuid.uuid4().hex[:12]
    try:
        if st.session_state.get('active_prep_session')!=name:
            st.session_state['prep_state']=load_prep_state(root,name)
            st.session_state['active_prep_session']=name
            st.session_state.pop('prep_form_loaded_for',None)
        state=st.session_state['prep_state'];catalog,library=load_prep_library(root,state.get('plan'))
    except (OSError,ValueError,KeyError,TypeError):
        st.error('The prep library or saved conversation could not be loaded. Build the checked library with python scripts/build_prep_library.py; existing plans are retained.')
        return
    st.query_params['prep_session']=name
    def action(text,intent=None,request=None):
        class Parser:
            def parse(self,*args):return PrepIntentParser(root).parse(*args)
        try:
            with st.spinner('Updating meals, preparation groups and storage…'):
                outcome=execute_prep_turn(text,st.session_state['prep_state'],Parser(),root,prep_session_path(root,name),direct_intent=intent,form_request=request)
            st.session_state['prep_state']=outcome['state']
            st.session_state['prep_notice']=('success' if outcome['status'] in ['planned','replaced','shown','cancelled'] else 'warning',outcome['message'])
            st.session_state.pop('prep_form_loaded_for',None)
        except IntentResponseError as exc:st.session_state['prep_notice']=('warning',str(exc))
        except (OSError,ValueError,KeyError,TypeError) as exc:st.session_state['prep_notice']=('error',str(exc)+' The saved prep plan is retained.')
        except Exception as exc:st.session_state['prep_notice']=('error',f'The model or local operation is unavailable ({type(exc).__name__}). Your saved prep plan is retained.')
    title,new=st.columns([4,1],vertical_alignment='bottom')
    title.subheader('Five-day meal prep')
    title.caption('Cook once or twice, then eat Monday to Friday. One person; chilled or frozen lunches reheated at work.')
    if new.button('New prep plan',key='p4_new',width='stretch'):
        st.query_params['prep_session']='prep-'+uuid.uuid4().hex[:12]
        for key in ['active_prep_session','prep_state','prep_form_loaded_for','prep_notice']:st.session_state.pop(key,None)
        st.rerun()
    if st.session_state.get('prep_notice'):
        kind,message=st.session_state['prep_notice'];getattr(st,kind)(message)
    if state['questions']:
        st.warning('To confirm: '+' '.join(state['questions']))
        a,b=st.columns(2)
        if any(i.get('identity_question') for i in state['items']) and a.button('Recheck ingredient names',key='p4_recheck_identity'):
            action('Recheck the existing ingredient names; keep my amounts and prep conditions.',empty_prep_intent());st.rerun()
        if b.button('Cancel pending prep edits',key='p4_cancel'):action('Cancel pending changes; keep my saved five-day menu.',empty_prep_intent('cancel'));st.rerun()
    plan=state.get('plan')
    _hydrate(state,catalog,name)
    with st.expander('Edit conditions' if plan else 'Plan conditions',expanded=not plan):
        _render_form(catalog,library,action,bool(plan))
    with st.container(key='p4_chat_box'):
        # Inside a container the chat box stays inline; pinned to the page bottom, Streamlit keeps scrolling to it.
        prompt=st.chat_input('Change by chat, e.g. change Thursday’s main to a fish dish',key='p4_chat',max_chars=4000)
        if state['messages']:
            with st.expander(f"Conversation ({len(state['messages'])})"):
                for message in state['messages'][-12:]:
                    with st.chat_message(message['role']):st.write(message['text'])
    if prompt:action(prompt);st.rerun()
    if plan:
        _render_results(plan,catalog,library,state,action)
    with st.expander('Prep recipe screening'):
        rows=library['reviews']
        counts={role:sum(r['eligible_for_m4'] and r['role']==role for r in rows) for role in ['protein_dish','vegetable_side','staple_component']}
        st.write(f"{counts['protein_dish']} main candidates · {counts['vegetable_side']} cooked vegetable sides · {counts['staple_component']} staple components can be used for prep. "
                 f"Ordinary planning keeps all {len(catalog['recipes'])} recipes.")
        st.dataframe([{'Dish':r['title'],'Use':'Project candidate' if r['eligible_for_m4'] else 'Pending review','Equipment':', '.join(r['required_equipment']),'Reason':r['reason']} for r in rows],hide_index=True,width='stretch')
        st.download_button('Download screening table',review_markdown(library),'mealplan-prep-screening.md',mime='text/markdown',on_click='ignore')
    st.caption('Recipes are project-adapted and screened from documents only; freezer texture and cooking durations are untested. Nutrition is estimated from ingredient data.')
