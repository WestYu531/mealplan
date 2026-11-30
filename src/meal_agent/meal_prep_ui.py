"""English five-day workspace, sharing one state across form, chat and buttons."""
import copy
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
from .quantified import parse_inventory_lines,validate_request


def _initial_dates():
    today=datetime.now(ZoneInfo('America/Los_Angeles')).date();monday=today+timedelta(days=(7-today.weekday())%7 or 7)
    return monday,monday-timedelta(days=1),monday+timedelta(days=2)


def _hydrate(state,catalog,name):
    if st.session_state.get('prep_form_loaded_for')==name:return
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
        'timezone':draft.get('timezone','America/Los_Angeles'),'prep_date':a.date(),'prep_time':a.time(),
        'prep_end_date':b.date(),'prep_end_time':b.time(),'second_date':c.date(),'second_time':c.time(),
        'second_end_date':d.date(),'second_end_time':d.time(),'strategy':draft.get('strategy','weekend_only'),
        'repetition':draft.get('repetition','moderate'),'equipment':draft.get('equipment',['hob','oven']),
        'freezer':draft.get('freezer',False),'cold_chain':draft.get('cold_chain',False),
        'microwave':draft.get('microwave',False),'thermometer':draft.get('thermometer',False),
        'future_supply':draft.get('future_supply_confirmed',False),'basis':bool(state['inventory_confirmed'] and not state['awaiting_basis']),
        'inventory':'\n'.join((catalog['foods'][i['ingredient']]['aliases'][0] if i['ingredient'] in catalog['foods'] else i['ingredient'])+
            (' '+str(i['quantity']) if i.get('quantity') is not None else '')+(' '+str(i['unit']) if i.get('unit') else '') for i in state['items']),
        'groups':lunch.get('protein_groups',[]),'excluded':lunch.get('excluded',[]),'required':lunch.get('required_ingredients',[]),
        'side':lunch.get('side_recipe_id'),'staple':lunch.get('staple_component_id'),'adjust':lunch.get('allow_portion_adjustment',False)}
    for macro in ['energy_kcal','protein_g','fat_g','carbohydrate_g']:
        for bound in ['min','max']:
            value=lunch.get('targets',{}).get(macro,{}).get(bound)
            try:parsed=float(value) if value is not None else None
            except (ValueError,TypeError):parsed=None
            values[macro+'_'+bound]=parsed if parsed is not None and math.isfinite(parsed) and parsed>=0 else None
    for key,value in values.items():st.session_state['p4_'+key]=value
    st.session_state['prep_form_loaded_for']=name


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
    st.subheader('Prepare five workday lunches')
    st.caption('One person · Monday–Friday · English recipes · measured ingredient inputs. Recipe screening is document-based; freezer texture and preparation duration are untested.')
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
    a,b=st.columns(2)
    if a.button('New prep conversation',key='p4_new'):
        st.query_params['prep_session']='prep-'+uuid.uuid4().hex[:12]
        for key in ['active_prep_session','prep_state','prep_form_loaded_for','prep_notice']:st.session_state.pop(key,None)
        st.rerun()
    b.caption('Conversation: '+name)
    if st.session_state.get('prep_notice'):
        kind,message=st.session_state['prep_notice'];getattr(st,kind)(message)
    with st.expander('Review the data available for preparation'):
        rows=library['reviews']
        counts={role:sum(r['eligible_for_m4'] and r['role']==role for r in rows) for role in ['protein_dish','vegetable_side','staple_component']}
        st.write(f"{counts['protein_dish']} main candidates · {counts['vegetable_side']} cooked vegetable sides · {counts['staple_component']} staple components. Ordinary planning retains all {len(catalog['recipes'])} dishes.")
        st.dataframe([{'Dish':r['title'],'Use':'Project candidate' if r['eligible_for_m4'] else 'Pending review','Equipment':', '.join(r['required_equipment']),'Reason':r['reason']} for r in rows],hide_index=True,width='stretch')
        st.download_button('Download screening table',review_markdown(library),'mealplan-prep-screening.md',mime='text/markdown',on_click='ignore')
    left,right=st.columns([1,2],gap='large')
    with left:
        _hydrate(state,catalog,name)
        with st.expander('Preparation conditions and inventory',expanded=not bool(state.get('plan'))):
            with st.form('prep_conditions_form'):
                st.date_input('First lunch date — Monday',key='p4_first')
                st.time_input('Lunch time',key='p4_lunch_time')
                st.text_input('Timezone — IANA name',key='p4_timezone')
                strategy=st.selectbox('Preparation strategy',['weekend_only','split_week'],format_func=lambda x:'One preparation session' if x=='weekend_only' else 'First session plus a later session',key='p4_strategy')
                st.date_input('First prep starts — date',key='p4_prep_date');st.time_input('First prep starts — time',key='p4_prep_time')
                st.date_input('First prep ends — date',key='p4_prep_end_date');st.time_input('First prep ends — time',key='p4_prep_end_time')
                st.date_input('Later prep starts — date (split-week only)',key='p4_second_date');st.time_input('Later prep starts — time',key='p4_second_time')
                st.date_input('Later prep ends — date',key='p4_second_end_date');st.time_input('Later prep ends — time',key='p4_second_end_time')
                st.caption('Windows are your supplied conditions, not verified cooking-time estimates. Storage ages use the start conservatively; chill every cooked portion promptly.')
                st.selectbox('Main-dish repetition',['variety','moderate','few_batches'],format_func=lambda x:{'variety':'Five different mains','moderate':'At most two lunches per main','few_batches':'At most three lunches per main'}[x],key='p4_repetition')
                st.multiselect('Available cooking equipment',['hob','oven','grill_pan'],key='p4_equipment')
                st.checkbox('I have freezer space at -18 C or below',key='p4_freezer')
                st.checkbox('I can keep food cold during transport and at work (4 C or below)',key='p4_cold_chain')
                st.checkbox('A microwave is available at lunch',key='p4_microwave')
                st.checkbox('A food thermometer is available for cooking and reheating checks',key='p4_thermometer')
                st.checkbox('Later-session ingredients will be usable on that cooking date; raw-food storage has been checked',key='p4_future_supply')
                st.text_area('Initial inventory — exact supported food, amount and g/kg per line',key='p4_inventory')
                st.checkbox('These are confirmed edible raw/dry/as-sold weights; a blank inventory means buy everything',key='p4_basis')
                st.multiselect('Allowed main protein groups — blank means any',['chicken','pork','beef','lamb','duck','fish','shrimp'],key='p4_groups')
                for label,key in [('Exclude exact foods','excluded'),('Must appear at least once','required')]:
                    st.multiselect(label,list(catalog['foods']),format_func=lambda x:catalog['foods'][x]['aliases'][0],key='p4_'+key)
                sides={r['id']:r['title'] for r in catalog['recipes'] if r['role']=='vegetable_side'}
                staples={r['id']:r['title'] for r in catalog['lunch_composition']['staples']}
                st.selectbox('Whole-menu vegetable side',[None,*sides],format_func=lambda x:sides.get(x,'Automatic if needed'),key='p4_side')
                st.selectbox('Staple to add where missing',[None,*staples],format_func=lambda x:staples.get(x,'Automatic choice'),key='p4_staple')
                st.caption('Only screened candidates can be used for prep. A fixed component selection also constrains later swaps.')
                st.write('Optional per-lunch bounds — leave blank for estimates only')
                for macro,label in [('energy_kcal','Energy (kcal)'),('protein_g','Protein (g)'),('fat_g','Fat (g)'),('carbohydrate_g','Carbohydrate (g)')]:
                    a,b=st.columns(2)
                    a.number_input(label+' minimum',min_value=0.0,value=None,key='p4_'+macro+'_min')
                    b.number_input(label+' maximum',min_value=0.0,value=None,key='p4_'+macro+'_max')
                st.checkbox('Allow the main portion to scale 0.75/1/1.25/1.5; added components stay at base portions',key='p4_adjust')
                submitted=st.form_submit_button('Generate five-day prep plan',type='primary')
            if submitted:
                try:
                    if not st.session_state['p4_basis']:raise ValueError('Confirm the inventory weighing forms, or explicitly confirm an empty inventory.')
                    def dt(d,t):return datetime.combine(st.session_state['p4_'+d],st.session_state['p4_'+t]).isoformat(timespec='minutes')
                    targets={}
                    for macro in ['energy_kcal','protein_g','fat_g','carbohydrate_g']:
                        bounds={bound:str(st.session_state['p4_'+macro+'_'+bound]) for bound in ['min','max'] if st.session_state['p4_'+macro+'_'+bound] is not None}
                        if bounds:targets[macro]=bounds
                    lunch=validate_request({'days':1,'complete_lunch':True,'inventory':parse_inventory_lines(st.session_state['p4_inventory'],catalog),
                        'targets':targets,'protein_groups':st.session_state['p4_groups'],'excluded':st.session_state['p4_excluded'],
                        'required_ingredients':st.session_state['p4_required'],'side_recipe_id':st.session_state['p4_side'],
                        'staple_component_id':st.session_state['p4_staple'],'allow_portion_adjustment':st.session_state['p4_adjust']},catalog)
                    request={'first_lunch_date':st.session_state['p4_first'].isoformat(),'lunch_time':st.session_state['p4_lunch_time'].strftime('%H:%M'),
                        'timezone':st.session_state['p4_timezone'],'prep_start':dt('prep_date','prep_time'),'prep_end':dt('prep_end_date','prep_end_time'),
                        'second_prep_start':dt('second_date','second_time') if strategy=='split_week' else None,
                        'second_prep_end':dt('second_end_date','second_end_time') if strategy=='split_week' else None,
                        'strategy':strategy,'repetition':st.session_state['p4_repetition'],'equipment':st.session_state['p4_equipment'],
                        'freezer':st.session_state['p4_freezer'],'cold_chain':st.session_state['p4_cold_chain'],
                        'microwave':st.session_state['p4_microwave'],'thermometer':st.session_state['p4_thermometer'],
                        'future_supply_confirmed':st.session_state['p4_future_supply'],'lunch':lunch}
                    action('Generate the five-day menu from my confirmed form conditions.',empty_prep_intent(),request);st.rerun()
                except (ValueError,TypeError,KeyError) as exc:st.error(str(exc)+' The saved plan is retained.')
        st.subheader('Edit the preparation plan')
        with st.container(height=320):
            for message in state['messages'][-12:]:
                with st.chat_message(message['role']):st.write(message['text'])
        prompt=st.chat_input('For example: change Thursday’s main to a fish dish',key='p4_chat',max_chars=4000)
        if prompt:action(prompt);st.rerun()
        if state['questions'] and any(i.get('identity_question') for i in state['items']) and st.button('Recheck ingredient names',key='p4_recheck_identity'):
            action('Recheck the existing ingredient names; keep my amounts and prep conditions.',empty_prep_intent())
            st.rerun()
        if state['questions']:
            st.warning('To confirm: '+' '.join(state['questions']))
            if st.button('Cancel pending prep edits',key='p4_cancel'):action('Cancel pending changes; keep my saved five-day menu.',empty_prep_intent('cancel'));st.rerun()
    with right:
        plan=state.get('plan')
        if not plan:
            st.info('Confirm the preparation conditions on the left. The five lunches, cooking groups, daily storage labels and shopping quantities will appear here.')
            return
        st.subheader('Your five lunches')
        for warning in plan['warnings']:st.caption(warning)
        sources={s['id']:s for s in library['guidance']['sources']}
        paused=bool(state['questions'] or state['pending_swap'])
        for meal,handling in zip(plan['meals'],plan['daily_handling']):
            with st.container(border=True):
                st.markdown(f"### Day {meal['day']} · {handling['eat_at'][:10]} · {meal['title']}")
                st.write(' · '.join(k.replace('_',' ')+': '+str(round(float(v),1)) for k,v in meal['nutrition'].items()))
                st.write('Store '+handling['storage']+' at '+str(handling['cold_storage_c'])+' C or below · '+handling['prep_session_id'])
                st.caption('Conservative storage age: '+handling['conservative_age_hours']+' h from the start of the preparation window.')
                st.write(handling['take_from_storage']);st.caption(handling['reheat'])
                if handling.get('rice_handling'):
                    st.info(handling['rice_handling'])
                    st.markdown(f"[Rice-specific handling]({sources['USU_RICE']['url']}) · [One-hour rice chilling guidance]({sources['UCCE_RICE']['url']})")
                st.markdown(f"[Storage and reheating guidance]({sources['FS_LEFTOVERS']['url']}) · [Freezing quality limitations]({sources['NCHFP_QUALITY']['url']})")
                eligible_ids={r['id'] for r in library['reviews'] if r['eligible_for_m4']}
                mains={r['id']:r['title'] for r in catalog['recipes'] if r['role']=='protein_dish' and r['id'] in eligible_ids and r['id']!=meal['recipe_id']}
                chosen=st.selectbox('Alternative main for day '+str(meal['day']),[None,*mains],format_func=lambda x,t=mains:t.get(x,'Choose an alternative automatically'),key=f"p4_main_choice_{meal['day']}",disabled=paused)
                if st.button('Swap main and rebuild prep',key=f"p4_swap_{meal['day']}",disabled=paused):
                    intent=empty_prep_intent('replace');intent.update(swap_day=meal['day'],swap_recipe_id=chosen)
                    action(f"Replace lunch day {meal['day']}; keep all confirmed prep conditions.",intent);st.rerun()
                with st.expander('Components, methods and references'):
                    for component in meal['components']:
                        st.write(component['role'].replace('_',' ').title()+': '+component['title'])
                        st.write(', '.join(catalog['foods'][k]['aliases'][0]+' '+v+' g' for k,v in component['ingredients_g'].items()))
                        for step in component['steps']:st.caption(step)
                        from .provenance import component_sources
                        for line in component_sources(component):st.markdown(line)
        st.subheader('Preparation groups and per-session purchases')
        for session in plan['prep_sessions']:
            with st.expander(session['id']+' · '+session['window_start']+' → '+session['window_end'],expanded=True):
                st.caption('Sequential tasks; no exact time estimate or larger-batch capacity claim.')
                for i,task in enumerate(session['ordered_tasks'],1):st.write(str(i)+'. '+task)
                st.info(session['cooling'])
                for batch in [b for b in plan['batches'] if b['session_id']==session['id']]:
                    st.write(batch['id']+' · '+batch['title']+' · '+str(batch['portion_runs'])+' individual cooking run(s)')
                    st.caption(batch['execution'])
                    if batch.get('rice_handling'):st.caption(batch['rice_handling'])
                st.dataframe([{'Food':catalog['foods'][r['ingredient']]['aliases'][0],'Required g':r['required_g'],'Reserved g':r['from_stock_g'],'Buy g':r['purchase_g']} for r in session['ingredient_requirements']],hide_index=True,width='stretch')
        st.subheader('Combined shopping and stock reservation')
        st.dataframe(plan['ingredient_balance'],hide_index=True,width='stretch')
        with st.expander('Nutrient and preparation guidance sources'):
            for source in library['guidance']['sources']:st.markdown(f"[{source['title']}]({source['url']}) — {source['notes']}")
            for key in sorted({k for m in plan['meals'] for k in m['ingredients_g']}):
                food=catalog['foods'][key];st.markdown(f"[{food['label']} · FDC {food['fdc_id']}]({food['source_url']})")
        st.download_button('Download five-day preparation plan',render_prep_plan(plan,catalog),'mealplan-five-day-prep.md',mime='text/markdown',key='p4_download',on_click='ignore')
        st.download_button('Download five-day plan JSON',json.dumps(plan,ensure_ascii=False,indent=2),'mealplan-five-day-prep.json',mime='application/json',key='p4_json',on_click='ignore')
