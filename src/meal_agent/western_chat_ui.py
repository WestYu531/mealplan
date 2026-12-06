"""English chat workspace backed by the same Western catalog as the form."""
import copy
import uuid
import streamlit as st

from .conversation import new_state
from .intent import IntentResponseError, empty_intent, empty_quantity
from .model_provider import intent_parser
from .quantified import load_active_catalog
from .quantified_ui import render_quantified_result
from .service import execute_turn
from .storage import load_session, save_session, session_path
from .inventory_confirmation import render_inventory_confirmation
from .retrieval import load_aliases
from .view_model import cooking_steps, protein_rows, food_name
from .workspace_routing import route_request, local_answer, inventory_form_needed


def fresh_state():
    state=new_state()
    state.update(active_mode='quantified',conversation_family='western_en_v2',language='en')
    return state


# Shown on the right before the first message; replaced by the confirm step, then the plan.
WELCOME_CARD = """
<div class="mp-welcome">
  <div class="mp-welcome-title">Welcome to MealPlan</div>
  <p class="mp-welcome-lead">Plan lunches from what is already in your kitchen. Tell me your ingredients and I will build
  1–3 lunches with portions, nutrition estimates and a shopping list.</p>
  <div class="mp-steps">
    <div class="mp-step mp-step-1"><div class="mp-step-num">STEP 1</div><div class="mp-step-title">🧺 Tell me what you have</div>
      <div class="mp-step-text">Type your ingredients and how many lunches you need in the chat on the left.</div></div>
    <div class="mp-step mp-step-2"><div class="mp-step-num">STEP 2</div><div class="mp-step-title">⚖️ Confirm the amounts</div>
      <div class="mp-step-text">Pick the exact food and its weight, so portions and nutrition are calculated correctly.</div></div>
    <div class="mp-step mp-step-3"><div class="mp-step-num">STEP 3</div><div class="mp-step-title">🍱 Get your lunches</div>
      <div class="mp-step-text">Day-by-day meals, nutrition and a shopping list. Swap any dish you do not like.</div></div>
  </div>
  <div class="mp-facts">
    <span class="mp-fact">📚 100,000 recipes</span><span class="mp-fact">🥗 USDA nutrition data</span>
    <span class="mp-fact">🤖 Runs on a local AI model</span>
  </div>
  <p class="mp-welcome-hint">Not sure where to start? Try the 🍱 three-lunch example on the left.</p>
</div>
"""


def render_plan_visuals(plan):
    """Collapsed chart and step sections under the chat; opened on click."""
    rows, target = protein_rows(plan)
    with st.expander("💪 Protein per lunch"):
        import altair as alt
        bars = alt.Chart(alt.Data(values=rows)).mark_bar(color="#557060", cornerRadiusEnd=6, size=18).encode(
            x=alt.X("protein:Q", title="Protein (g)"), y=alt.Y("day:N", title=None, sort=None),
            tooltip=[alt.Tooltip("day:N", title="Lunch"), alt.Tooltip("protein:Q", title="Protein (g)", format=".0f")])
        chart = bars
        if target is not None:
            rule = alt.Chart(alt.Data(values=[{"target": target}])).mark_rule(
                color="#333D36", strokeDash=[4, 3], strokeWidth=2).encode(x="target:Q")
            chart = bars + rule
        st.altair_chart(chart.properties(height=alt.Step(36)), width="stretch")
        st.caption(f"Dashed line: your {target:g} g per-lunch minimum." if target is not None
                   else "No protein target set; values are estimates only.")
    with st.expander("👩‍🍳 Cooking steps by day"):
        for day in cooking_steps(plan):
            st.markdown(f"**Day {day['day']} · {day['title']}**")
            st.markdown("\n".join(f"{i}. {step}" for i, step in enumerate(day["steps"], 1)) or "No steps listed.")


def start(name=None):
    st.query_params['session']=name or 'web-'+uuid.uuid4().hex[:12]
    st.query_params.pop('qplan',None)
    st.query_params.pop('view',None)
    st.session_state['next_planner_task'] = 'plan'
    for key in list(st.session_state):
        if key.startswith(('q_','w_')):st.session_state.pop(key,None)
    for key in ['active_session','meal_state','western_notice','last_action_feedback','western_local_messages']:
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
        st.session_state['reset_health_goal_widgets']=True
    state=st.session_state['meal_state']
    from .health_guidance import recover_goal
    recovered=recover_goal(state)
    if recovered is not None:
        try:
            save_session(path,recovered)
            state=recovered
            st.session_state['meal_state']=state
        except OSError:
            st.warning('The stated goal could not be saved. Your existing menu is unchanged; retry after checking local storage.')
    if st.session_state.pop('reset_health_goal_widgets',False):
        for key in list(st.session_state):
            if key.startswith('health_'):st.session_state.pop(key,None)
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
        st.markdown('### 🥗 MealPlan')
        if st.button('➕ New conversation',key='new_western_session',width='stretch'): start();st.rerun()
        with st.expander('📂 Open saved conversation'):
            st.caption('This conversation: `'+name+'`')
            with st.form('western_open_session'):
                entered=st.text_input('Conversation name')
                if st.form_submit_button('Open conversation'):
                    try:
                        saved=session_path(root,entered)
                        if not saved.is_file(): raise ValueError()
                        load_session(saved,aliases)
                        start(entered);st.rerun()
                    except (OSError,ValueError,KeyError,TypeError): st.error('Could not open this saved conversation.')
        st.caption('Lunches for one person. Plan up to three lunches, or use 📅 Five-day prep for your work week.')
    from .recipe_finder_ui import preserve_search_form, render_recipe_finder
    preserve_search_form()
    requested_task = st.session_state.pop('next_planner_task', None)
    if requested_task in ('plan', 'ideas'):
        st.session_state['planner_task'] = requested_task
    if 'planner_task' not in st.session_state:
        st.session_state['planner_task'] = 'ideas' if st.query_params.get('view') == 'ideas' else 'plan'
    # Chosen in the top navigation row (app.render_top_nav).
    task = st.session_state['planner_task']
    if task == 'ideas':
        st.query_params['view'] = 'ideas'
        if state.get('quantity_plan'):
            st.info(f"Your {len(state['quantity_plan']['meals'])}-lunch plan is kept. Explore ideas here, then return to continue editing it.")
        elif state.get('quantity_pending'):
            st.info('Your pending ingredients and planning conditions are kept while you explore.')
        render_recipe_finder(root, embedded=True)
        return True
    st.query_params.pop('view', None)
    def action(text,parsed=None):
        st.session_state.pop('nav_home', None)  # leaving the welcome screen: highlight Plan lunches
        if parsed is None:
            from .dialogue_policy import direct_edit
            current=st.session_state['meal_state']
            parsed=direct_edit(text,current,load_active_catalog(root,current.get('quantity_plan')))
        if parsed is None:
            route = route_request(text)
            if route == 'recipes':
                st.session_state['finder_pending_query'] = text
                st.session_state['next_planner_task'] = 'ideas'
                return
            if route in ['nutrition', 'prep_help', 'preference_help']:
                answer = local_answer(route, st.session_state['meal_state'], text)
                st.session_state.setdefault('western_local_messages', []).extend([{'role': 'user', 'text': text}, {'role': 'assistant', 'text': answer}])
                st.session_state['western_local_route'] = route
                st.session_state.pop('western_notice', None)
                return
        st.session_state.pop('western_local_messages', None)
        st.session_state.pop('western_local_route', None)
        class Parser:
            def parse(self,text,state): return intent_parser(root).parse(text,state)
        try:
            with st.spinner('Updating your lunch plan…' if parsed else 'Understanding your request…'):
                outcome=execute_turn(text,st.session_state['meal_state'],Parser(),None,{},root,path,direct_intent=parsed)
            st.session_state['meal_state']=outcome['state']
            from .health_guidance import mentioned_goal
            if mentioned_goal(text):st.session_state['reset_health_goal_widgets']=True
            if outcome.get('quantity_changed'): st.query_params['qplan']=outcome['state']['quantity_plan_id']
            st.session_state['western_notice']=('success' if outcome['status'] in ['planned','replaced','shown','cancelled','recorded'] else 'warning',outcome['message'])
        except IntentResponseError:
            st.session_state['western_notice']=('warning','The local model reply was incomplete or invalid, or the service is unavailable. Your previous plan and conditions are retained. Start the local model service and retry this message.')
        except (OSError,ValueError,KeyError,TypeError):
            st.session_state['western_notice']=('error','This edit could not be applied. Check food names, gram units and nutrient bounds. Your saved plan and conditions are retained.')
        except Exception as exc:
            st.session_state['western_notice']=('error',f'The local model or operation is unavailable ({type(exc).__name__}). Your saved plan is retained. Start the local model service and retry.')
    handoff = st.session_state.pop('finder_pending_plan_intent', None)
    if handoff is not None:
        action('Start a new measured plan from my explicitly listed pantry names; confirm all amounts and food forms.', handoff)
        st.rerun()
    notice=st.session_state.get('western_notice')
    if notice:
        from .meal_preferences import SIMPLE_NOTICE
        getattr(st,notice[0])(notice[1].replace(SIMPLE_NOTICE,'Simpler recipes preferred.'))
    def save_guidance(updated):
        save_session(path,updated)
        st.session_state['meal_state']=updated
        st.session_state.pop('western_notice',None)
    from .health_goal_ui import render_health_goal
    render_health_goal(state,action,save_guidance)
    # Chat on the left, ingredients and plan on the right from the first screen on, so the
    # layout never jumps when the first message is sent (same layout as PR #8).
    left,right=st.columns([1,2],gap='large')
    with left:
        st.header('💬 Planning chat' if state.get('quantity_plan') else '🧺 What’s in your kitchen?')
        messages=[*state['messages'], *st.session_state.get('western_local_messages', [])]
        # The panel grows with the conversation and only scrolls once it gets long.
        panel={'height':520,'autoscroll':True} if len(messages)>4 else {}
        with st.container(border=False,key='western_chat_panel',**panel):
            if not messages:
                with st.chat_message('assistant'):
                    st.write('👋 Hi, I’m your meal planning assistant! Tell me what you have and how many lunches you need, e.g. “I have 500 g raw chicken breast and 400 g broccoli. Plan 3 lunches.”')
            for message in messages:
                with st.chat_message(message['role']):
                    from .meal_preferences import SIMPLE_NOTICE
                    st.write(message['text'].replace(SIMPLE_NOTICE,'Simpler recipes preferred.') if message['role']=='assistant' else message['text'])
        if state.get('quantity_plan'):
            render_plan_visuals(state['quantity_plan'])
        # st.chat_input sends on Enter (Shift+Enter adds a new line), from the first message on.
        prompt=st.chat_input('Ask for a change…' if messages else 'Type what you have…',key='western_chat',max_chars=4000)
        if prompt:action(prompt);st.rerun()
        if st.session_state.get('western_local_route') == 'prep_help':
            if st.button('📅 Open five-day meal prep', key='western_open_prep'):
                st.session_state['next_workspace'] = '五天备餐'
                st.rerun()
        example_clicked=st.button('🍱 Try a three-lunch example',key='western_chat_example',width='stretch', help='Plan three lunches from confirmed test ingredients.')
        if st.button('🔍 Recipe ideas', key='western_open_finder', width='stretch', help='Find recipe ideas without weighing your food.'):
            st.session_state['next_planner_task'] = 'ideas'
            st.rerun()
        if example_clicked:
            q=empty_quantity()
            q.update(inventory_mode='set',items=[{'ingredient':n,'quantity':v,'unit':'g','state':form,'basis_confirmed':True,'operation':'set','replaces':None}
                for n,v,form in [('chicken breast','500','raw'),('dry pasta','300','dry'),('broccoli','500','raw'),('olive oil','100','as_sold')]])
            intent={**empty_intent('plan'),'days':3,'ingredient_context':'inventory','planning_mode':'quantified','quantity':q}
            action('Demo: confirmed edible input stock for three lunches.',intent);st.rerun()
        with st.expander('ℹ️ About these estimates'):
            st.caption('Tell me what you own, ask for recipe ideas, or change your lunch plan. Confirm food types and weights when you are ready to calculate portions.')
            st.caption('Text requests use the self-hosted local model. Examples, swaps and downloads run locally. Nutrition estimates use ingredient input weights; cooking times are not verified.')
            st.caption('Recipe search uses a larger source corpus; measured plans use the reviewed catalog.')
            st.caption('The example uses confirmed test inputs; your own amounts are never guessed.')
    with right:
        pending=state.get('quantity_pending')
        if not pending and not state.get('quantity_plan'):
            st.markdown(WELCOME_CARD, unsafe_allow_html=True)  # Constant HTML; no user text.
        conflict=state.get('dialogue_conflict')
        if conflict:
            st.warning(conflict['message'])
            st.caption('Allowing updates the named saved restriction; other conditions remain. A day swap keeps other dishes when still valid.')
            accept,decline=st.columns(2)
            if accept.button('Allow this change and retry',key='western_allow_conflict'):
                action('I approve changing the named conflicting restriction.',conflict['approved_intent']);st.rerun()
            if decline.button('Keep current conditions',key='western_keep_conditions'):
                kept=copy.deepcopy(state);kept.pop('dialogue_conflict',None)
                kept['messages']=[*kept['messages'],{'role':'assistant','text':'Kept your current conditions. Your menu and stock are unchanged.'}][-8:]
                save_guidance(kept);st.rerun()
        if pending and pending.get('defer_measurement'):
            st.info('Ingredients saved. No weighing is needed for recipe ideas.')
            if st.button('Plan with these ingredients',key='western_start_measuring'):
                action('Plan lunches with these ingredients.',empty_intent('plan'));st.rerun()
            if st.button('Show recipe ideas for my ingredients',key='western_draft_ideas'):
                names=[i['ingredient'] for i in pending['items']]
                st.session_state['finder_pending_query']='Find recipes with '+', '.join(names)
                st.session_state['next_planner_task']='ideas';st.rerun()
        if pending:
            from .food_lookup import verified_claims,bare_food_list
            catalog_for_check=load_active_catalog(root,state.get('quantity_plan'))
            known=verified_claims(pending.get('unsupported_constraints',[]),catalog_for_check)
            last_user=next((m['text'] for m in reversed(state.get('messages',[])) if m['role']=='user'),'')
            retry=bare_food_list(last_user,state,catalog_for_check) if known else None
            if retry:st.info('Matching food profiles are available in the full catalog. Recheck these ingredients to confirm their types and amounts.')
            if retry and st.button('Check foods against the full catalog',key='western_full_food_recheck'):
                action(last_user,retry)
                st.rerun()
        if state.get('quantity_plan') or pending:
            simple=(pending or {}).get('catalog_options',{}).get('prefer_simple',(state.get('quantity_plan') or {}).get('request',{}).get('prefer_simple',False))
            if st.button('✖️ Clear simplicity preference' if simple else '🥕 Prefer simpler recipes',key='western_simple_preference'):
                parsed={**empty_intent('plan'),'planning_mode':'quantified','quantity':{**empty_quantity(),'prefer_simple':not simple}}
                action('Clear simplicity preference' if simple else 'Prefer simpler recipes; keep stock and confirmed conditions.',parsed)
                st.rerun()
            if simple:
                st.caption('Simpler recipes preferred.')
                with st.expander('How simpler recipes are selected'):
                    from .meal_preferences import SIMPLE_NOTICE
                    st.write(SIMPLE_NOTICE)
        if pending and st.button('↩️ Cancel pending changes',key='western_cancel_pending'):
            cancel={**empty_intent('plan'),'quantity':{**empty_quantity(),'cancel_pending':True}}
            action('Cancel the pending edits; keep my saved menu and confirmed conditions.',cancel)
            st.rerun()
        if pending and any(i.get('identity_question') for i in pending.get('items',[])) and st.button('Recheck ingredient names',key='western_recheck_identity'):
            action('Recheck the existing ingredient names; keep all my amounts and conditions.',empty_intent('plan'))
            st.rerun()
        if inventory_form_needed(pending, load_active_catalog(root, state.get('quantity_plan'))):
            render_inventory_confirmation(pending,load_active_catalog(root,state.get('quantity_plan')),action,name)
        from .dialogue_policy import missing_day_choices
        days=missing_day_choices(pending,state.get('quantity_plan'),load_active_catalog(root,state.get('quantity_plan')))
        if days:
            choosing_swap=pending.get('action')=='replace' or bool(pending.get('queued_swap'))
            st.write('Which lunch should change?' if choosing_swap else 'How many lunches?')
            for day,column in zip(days,st.columns(len(days))):
                if column.button(f'Day {day}' if choosing_swap else f'{day} lunches',key=f'western_choose_day_{day}'):
                    parsed={**empty_intent('replace' if choosing_swap else 'plan'),'planning_mode':'quantified',
                            ('replace_day' if choosing_swap else 'days'):day}
                    action(f'Day {day}' if choosing_swap else f'{day} lunches',parsed);st.rerun()
        if pending and pending.get('questions'):
            with st.expander('Other pending questions'):
                st.warning(' '.join(pending['questions']))
        with st.expander('📋 Current conditions and pending inventory'):
            plan=state.get('quantity_plan')
            catalog=load_active_catalog(root,plan)
            request=plan['request'] if plan else {}
            st.write('Lunch days:',pending.get('days') if pending else request.get('days','not confirmed'))
            st.write('Required ingredients:',', '.join(food_name(catalog,k) for k in request.get('required_ingredients',[])) or 'none')
            st.write('Lunch composition:', 'main + staple + vegetables' if (pending or {}).get('catalog_options',{}).get('complete_lunch',request.get('complete_lunch',bool(catalog.get('lunch_composition')) and not plan)) else 'dish-only (saved mode)')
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
                    st.write('Pending required foods:',', '.join(food_name(catalog,k) if k in catalog['foods'] else k for k in pending['required_mentions']))
                queued=pending.get('queued_swap')
                if queued:
                    component=queued.get('component')
                    target=(component['role'].replace('_',' ')+': '+(component['id'] or 'any eligible alternative')) if component else ', '.join([*queued.get('groups',[]),*queued.get('ingredients',[])]) or 'any eligible main'
                    st.write('Pending day swap:',queued.get('day') or 'day not confirmed', ' · ', target)
            items=pending['items'] if pending else request.get('inventory',[])
            st.dataframe([{'Food':food_name(catalog,i['ingredient']) if i['ingredient'] in catalog['foods'] and not i.get('identity_question') else i['ingredient'],
                'Amount':i.get('quantity'),'Unit':i.get('unit'),'Form':i.get('state','confirmed by saved plan')} for i in items],hide_index=True,width='stretch')
        if state.get('quantity_plan'):
            st.caption('Swap a main below, or its staple or side. Your stock is a preference, not a restriction to one protein.')
            catalog=load_active_catalog(root,state['quantity_plan'])
            def swap(day):
                action(f'Replace lunch day {day}; keep all confirmed conditions.',{**empty_intent('replace'),'replace_day':day,'planning_mode':'quantified'})
            def swap_component(day,role,identifier):
                q={**empty_quantity(),'replacement_component':{'role':role,'id':identifier}}
                action(f'Replace the {role} on day {day}; keep the main and other components.',{**empty_intent('replace'),'replace_day':day,'planning_mode':'quantified','quantity':q})
            render_quantified_result(root,catalog,state['quantity_plan'],on_replace=swap,on_component=swap_component,key_prefix='chatq',
                replacement_paused=bool(pending and not pending.get('defer_measurement') and pending.get('action')!='replace'))
            from .grounded_answer_ui import render_grounded_answer
            render_grounded_answer(root, plan=state['quantity_plan'], key_prefix='planner_rag')
    return True
