"""English chat workspace backed by the same Western catalog as the form."""
import copy
import uuid
import streamlit as st

from .conversation import new_state
from .intent import GeminiIntentParser, IntentResponseError, empty_intent, empty_quantity
from .quantified import load_active_catalog
from .quantified_ui import render_quantified_result
from .service import execute_turn
from .storage import load_session, save_session, session_path
from .retrieval import load_aliases


def fresh_state():
    state=new_state()
    state.update(active_mode='quantified',conversation_family='western_en_v2',language='en')
    return state


def start(name=None):
    st.query_params['session']=name or 'web-'+uuid.uuid4().hex[:12]
    st.query_params.pop('qplan',None)
    for key in list(st.session_state):
        if key.startswith(('q_','w_')):st.session_state.pop(key,None)
    for key in ['active_session','meal_state','western_notice','last_action_feedback']:
        st.session_state.pop(key,None)


def render_western_chat(root):
    aliases=load_aliases(root/"config/ingredient_aliases.json",root/"config/retrieval_aliases.json")
    name=st.query_params.get('session') or st.session_state.get('active_session') or 'web-'+uuid.uuid4().hex[:12]
    try:
        path=session_path(root,name)
    except ValueError:
        st.error('Invalid conversation name. Start a new conversation.')
        if st.button('Start new conversation',key='western_recover'): start();st.rerun()
        return True
    st.query_params['session']=name
    if st.session_state.get('active_session')!=name:
        try:
            state=load_session(path,aliases)
            if not path.exists(): state=fresh_state()
            if state.get('quantity_plan'):
                if load_active_catalog(root,state['quantity_plan']).get('language')=='en':
                    state.update(conversation_family='western_en_v2',language='en',active_mode='quantified')
        except (OSError,ValueError,KeyError,TypeError):
            st.error('This saved conversation could not be restored with its original catalog. Its files are retained.')
            if st.button('Start new conversation',key='western_recover'): start();st.rerun()
            return True
        st.session_state.update(active_session=name,meal_state=state)
    state=st.session_state['meal_state']
    if state.get('quantity_plan_id'):
        st.query_params['qplan']=state['quantity_plan_id']
    elif not state.get('quantity_plan'):
        st.query_params.pop('qplan',None)
    if state.get('conversation_family')!='western_en_v2':
        st.info('This is a saved legacy conversation. Its original workflow is retained. You can start a Western conversation using these ingredient names and conditions; exact food forms and weights will need confirmation.')
        if st.button('Continue in Western planner',key='migrate_western'):
            migrated=copy.deepcopy(state)
            migrated.update(active_mode='quantified',conversation_family='western_en_v2',language='en')
            migrated.pop('legacy_requested',None)
            from .quantity_conversation import _slots
            slots=_slots(migrated,load_active_catalog(root))
            prior=state.get('pending') or {}
            if 'ingredients' in prior:
                slots['items']=[{'ingredient':n,'quantity':None,'unit':None,'state':None,'basis_confirmed':False}
                    for n in [*prior['ingredients'],*prior.get('ingredient_categories',[])]]
                slots['inventory_confirmed']=prior.get('ingredient_context')=='inventory'
            for k in ['days','max_minutes','unsupported_constraints']:
                if k in prior: slots[k]=copy.deepcopy(prior[k])
            migrated['quantity_pending']=slots
            migrated['messages']=[{'role':'assistant','text':'Ingredient names and conditions were copied from the legacy conversation. Confirm exact food versions and gram amounts before calculation. The original session is retained.'}]
            new_name='web-'+uuid.uuid4().hex[:12]
            save_session(session_path(root,new_name),migrated)
            start(new_name);st.rerun()
        return False
    with st.sidebar:
        st.markdown('### MealPlan')
        if st.button('New conversation',key='new_western_session',width='stretch'): start();st.rerun()
        with st.expander('Open saved conversation'):
            with st.form('western_open_session'):
                entered=st.text_input('Conversation name')
                if st.form_submit_button('Open conversation'):
                    try:
                        saved=session_path(root,entered)
                        if not saved.is_file(): raise ValueError()
                        load_session(saved,aliases)
                        start(entered);st.rerun()
                    except (OSError,ValueError,KeyError,TypeError): st.error('Could not open this saved conversation.')
        st.caption('Current conversation');st.code(name,language=None)
        st.write('One person · 1–3 lunches · Western main dishes and optional vegetable side')
        st.caption('Text uses the Google model. Example, swap buttons and downloads do not. Nutrition estimates use ingredient inputs; preparation times and five-day meal prep are not supported yet.')
    def action(text,parsed=None):
        class Parser:
            def parse(self,text,state): return GeminiIntentParser(root).parse(text,state)
        try:
            with st.spinner('Updating your lunch plan…' if parsed else 'Understanding your request…'):
                outcome=execute_turn(text,st.session_state['meal_state'],Parser(),None,{},root,path,direct_intent=parsed)
            st.session_state['meal_state']=outcome['state']
            if outcome.get('quantity_changed'): st.query_params['qplan']=outcome['state']['quantity_plan_id']
            st.session_state['western_notice']=('success' if outcome['status'] in ['planned','replaced','shown','cancelled'] else 'warning',outcome['message'])
        except IntentResponseError:
            st.session_state['western_notice']=('warning','The model reply was incomplete or invalid. Your previous plan and conditions are retained. Please retry this message.')
        except (OSError,ValueError,KeyError,TypeError):
            st.session_state['western_notice']=('error','This edit could not be applied. Check food names, gram units and nutrient bounds. Your saved plan and conditions are retained.')
        except Exception as exc:
            st.session_state['western_notice']=('error',f'The model or local operation is unavailable ({type(exc).__name__}). Your saved plan is retained. Check Google sign-in/configuration and retry.')
    notice=st.session_state.get('western_notice')
    latest = state['messages'][-1] if state['messages'] else {}
    if notice and (notice[0] != 'success' or notice[1] != latest.get('text') or 'cancelled' in notice[1].lower()):
        getattr(st,notice[0])(notice[1])
    if state['messages'] or state.get('quantity_plan'):
        left, right = st.columns([1, 2], gap='large')
    else:
        left, right = st.container(), st.container()
    with left:
        if state['messages']:
            st.subheader('Planning chat')
        else:
            st.header('What’s in your kitchen?')
            st.write('Tell us what you have and how many lunches you need.')
        if state['messages']:
            with st.container(height=360, border=True, autoscroll=True):
                for message in state['messages']:
                    with st.chat_message(message['role']):
                        st.write(message['text'])
        prompt=st.chat_input('I have chicken and broccoli. Plan three lunches.',key='western_chat',max_chars=4000)
        if prompt: action(prompt);st.rerun()
        if st.button('Try a 3-day plan',key='western_chat_example',width='stretch'):
            q=empty_quantity()
            q.update(inventory_mode='set',items=[{'ingredient':n,'quantity':v,'unit':'g','state':form,'basis_confirmed':True,'operation':'set','replaces':None}
                for n,v,form in [('chicken breast','500','raw'),('dry pasta','300','dry'),('broccoli','500','raw'),('olive oil','100','as_sold')]])
            intent={**empty_intent('plan'),'days':3,'ingredient_context':'inventory','planning_mode':'quantified','quantity':q}
            action('Demo: confirmed edible input stock for three lunches.',intent);st.rerun()

    if not state['messages'] and not state.get('quantity_plan'):
        return True
    with right:
        pending=state.get('quantity_pending')
        if pending and st.button('Cancel pending changes',key='western_cancel_pending'):
            cancel={**empty_intent('plan'),'quantity':{**empty_quantity(),'cancel_pending':True}}
            action('Cancel the pending edits; keep my saved menu and confirmed conditions.',cancel)
            st.rerun()
        if pending and pending.get('questions'):
            st.warning('To confirm: '+' '.join(pending['questions']))
        with st.expander('Plan details'):
            plan=state.get('quantity_plan')
            catalog=load_active_catalog(root,plan)
            request=plan['request'] if plan else {}
            st.write('Lunch days:',pending.get('days') if pending else request.get('days','not confirmed'))
            st.write('Required ingredients:',', '.join(catalog['foods'][k]['aliases'][0] for k in request.get('required_ingredients',[])) or 'none')
            st.write('Allowed main proteins:',', '.join((pending or {}).get('catalog_options',{}).get('protein_groups',request.get('protein_groups',[]))) or 'any')
            labels={'energy_kcal':('Energy','kcal'),'protein_g':('Protein','g'),'fat_g':('Fat','g'),'carbohydrate_g':('Carbohydrate','g')}
            def target_lines(targets):
                return [labels[k][0]+': '+', '.join(bound+' '+str(value)+' '+labels[k][1] for bound,value in bounds.items()) for k,bounds in targets.items()]
            st.write('Confirmed targets per lunch:')
            for line in target_lines(request.get('targets',{})) or ['None']: st.write(line)
            if pending:
                if pending.get('targets')!=request.get('targets',{}):
                    st.write('Pending targets — '+('per lunch' if pending.get('target_scope')=='per_meal' else 'scope needs confirmation')+':')
                    for line in target_lines(pending.get('targets',{})) or ['None']: st.write(line)
                if pending.get('required_mentions'):
                    st.write('Pending required foods:',', '.join(catalog['foods'][k]['aliases'][0] if k in catalog['foods'] else k for k in pending['required_mentions']))
                queued=pending.get('queued_swap')
                if queued:
                    st.write('Pending day swap:',queued.get('day') or 'day not confirmed', ' · ', ', '.join([*queued.get('groups',[]),*queued.get('ingredients',[])]) or 'any eligible main')
            items=pending['items'] if pending else request.get('inventory',[])
            st.dataframe([{'Food':catalog['foods'][i['ingredient']]['aliases'][0] if i['ingredient'] in catalog['foods'] and not i.get('identity_question') else i['ingredient'],
                'Amount':i.get('quantity'),'Unit':i.get('unit'),'Form':i.get('state','confirmed by saved plan')} for i in items],hide_index=True,width='stretch')
        if state.get('quantity_plan'):
            catalog=load_active_catalog(root,state['quantity_plan'])
            def swap(day):
                action(f'Replace lunch day {day}; keep all confirmed conditions.',{**empty_intent('replace'),'replace_day':day,'planning_mode':'quantified'})
            render_quantified_result(root,catalog,state['quantity_plan'],on_replace=swap,key_prefix='chatq',
                replacement_paused=bool(pending and pending.get('action')!='replace'))
        else:
            st.info('Your daily dishes, cooking methods, source links and shopping quantities will appear here after the pending questions are answered.')
    return True
