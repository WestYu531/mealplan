"""Explicit review before any goal-guided lunch limits change a saved menu."""
import copy
import streamlit as st

from .health_guidance import applied_to_menu, comparison_proposal
from .intent import empty_intent,empty_quantity


def _advanced_goal_controls(state,action,save_guidance):
    goal=state.get('health_goal') or {}
    if goal.get('purpose') not in ['fat_loss','maintenance','muscle_gain']:return
    plan=state.get('quantity_plan')
    with st.expander('Advanced nutrient settings',expanded=False):
        mode=st.radio('How would you like to set lunch targets?',
            ['I have my own targets','Help me choose a direction'],index=None,key='health_goal_mode')
        proposal=comparison_proposal(goal)
        if mode=='Help me choose a direction':
            if not proposal:
                st.write('Create an initial lunch plan first, or enter your own targets. A comparison needs an existing menu; no personal calorie target will be guessed.')
            else:
                st.write('Start by comparing with your current menu: lower the maximum energy below its previous average lunch. You can also keep at least its average protein.')
                st.caption('This is a menu comparison, not a personalized fat-loss intake recommendation. Review or change the numbers before applying.')
        if mode=='I have my own targets' or mode=='Help me choose a direction' and proposal:
            compare=mode=='Help me choose a direction'
            keep=st.checkbox('Keep at least the previous average protein',key='health_goal_keep_protein') if compare else False
            key='compare' if compare else 'own'
            with st.form('health_goal_targets_'+key):
                energy=st.number_input('Maximum energy per lunch (kcal)',min_value=0.0,value=float(proposal['energy_max']) if compare else None,
                    step=10.0,key='health_energy_'+key)
                protein=st.number_input('Minimum protein per lunch (g)',min_value=0.0,value=float(proposal['protein_min']) if compare and keep else None,
                    step=1.0,key='health_protein_'+key+('_keep' if keep else ''))
                adjust=st.checkbox('Allow main-dish portion adjustments',value=bool((plan or {}).get('request',{}).get('allow_portion_adjustment')),key='health_adjust_'+key)
                st.caption('Only the entered bounds change. Other confirmed targets, stock and required foods stay in place.')
                submitted=st.form_submit_button('Confirm targets and replan',type='primary')
            if submitted:
                if energy is None and protein is None:
                    st.warning('Enter at least one lunch target before confirming. Your menu is unchanged.')
                elif energy is not None and energy<=0:
                    st.warning('Enter a positive energy limit. Your menu is unchanged.')
                else:
                    updates=[]
                    if energy is not None:updates.append({'nutrient':'energy_kcal','bound':'max','value':str(energy),'unit':'kcal'})
                    if protein is not None:updates.append({'nutrient':'protein_g','bound':'min','value':str(protein),'unit':'g'})
                    q={**empty_quantity(),'target_updates':updates,'target_scope':'per_meal','allow_portion_adjustment':adjust}
                    action('Apply the lunch targets I reviewed and confirmed.',{**empty_intent('plan'),'planning_mode':'quantified','quantity':q})
                    st.rerun()
        if st.button('Clear goal guidance',key='health_goal_clear'):
            updated=copy.deepcopy(state)
            updated['health_goal']={'purpose':None,'status':'dismissed'}
            save_guidance(updated)
            st.rerun()


def render_health_goal(state,action,save_guidance):
    from .nutrition_profile import GOALS,profile_edit,policy
    goal=state.get('health_goal') or {}
    st.subheader('Your goal')
    options=list(GOALS)
    purpose=goal.get('purpose')
    selected=st.radio('What would you like help with?',options,index=options.index(purpose) if purpose in options else None,
        format_func=GOALS.get,horizontal=True,key='health_selected_goal')
    if selected is None:
        st.caption('Choose a goal, or start with your ingredients below.')
        return
    applied=purpose==selected and applied_to_menu(state)
    if applied:
        st.success('Your confirmed lunch targets are applied to this menu.' if selected!='eat_well' else 'Eat well: no weight-change goal is applied.')
    elif state.get('quantity_plan'):
        st.info('Your menu has not been updated for this goal yet. Select Recommend lunches to continue.')
    else:
        st.caption('Start with your goal; pantry amounts and lunch days can be confirmed below.')
    if selected=='eat_well':
        st.caption('Plan from your ingredients and preferences. No personal details required; manual nutrient limits are kept.')
        if st.button('Recommend lunches',key='health_eat_well',type='primary'):
            try:
                updated,parsed=profile_edit(state,None,selected)
                save_guidance(updated)
                action('Use food-first lunch planning without a weight-change goal.',parsed)
                st.rerun()
            except (ValueError,OSError) as exc:st.warning(str(exc))
        return
    profile=state.get('nutrition_profile') or {}
    st.caption('Four details for initial adult estimates. Calories and protein are calculated for you.')
    with st.form('health_profile_form'):
        a,b,c,d=st.columns(4)
        sex=a.selectbox('Sex (for calculation)',['female','male'],index=['female','male'].index(profile['sex']) if profile.get('sex') in ['female','male'] else None,
            format_func=str.title,placeholder='Choose',key='health_profile_sex')
        age=b.number_input('Age (years)',min_value=18,max_value=78,value=profile.get('age'),step=1,key='health_profile_age')
        height=c.number_input('Height (cm)',min_value=100.0,max_value=230.0,value=float(profile['height_cm']) if profile.get('height_cm') else None,step=1.0,key='health_profile_height')
        weight=d.number_input('Current weight (kg)',min_value=30.0,max_value=250.0,value=float(profile['weight_kg']) if profile.get('weight_kg') else None,step=0.5,key='health_profile_weight')
        submitted=st.form_submit_button('Recommend lunches',type='primary')
    if submitted:
        try:
            updated,parsed=profile_edit(state,{'sex':sex,'age':age,'height_cm':height,'weight_kg':weight},selected)
            save_guidance(updated)
            action('Use my profile-based lunch suggestions with automatic portion adjustments.',parsed)
            st.rerun()
        except (ValueError,OSError) as exc:st.warning(str(exc))
    suggestion=goal.get('estimate') if purpose==selected else None
    if suggestion:
        t=suggestion['lunch_targets']
        st.caption(f"Initial lunch suggestion: {t['energy_kcal']['min']}–{t['energy_kcal']['max']} kcal · at least {t['protein_g']['min']} g protein. Estimates, not guaranteed outcomes.")
        if not applied and state.get('quantity_pending'):
            st.caption('Suggestions are saved. Answer the ingredient/day questions below to finish your menu.')
    with st.expander('Estimate assumptions and sources'):
        st.write('A fixed low-activity assumption (1.4) and one-third of estimated daily needs are used because activity and meal pattern are not requested. Goal adjustments and the lunch range are project defaults. Portions may adjust; existing manual limits stay enforced.')
        st.caption('Initial estimates for generally healthy, non-pregnant, non-breastfeeding adults; muscle gain and fat loss are not predicted. The four details are stored locally with this conversation and are not sent to the model by this form.')
        for source in policy()['sources']:st.markdown('['+source['title']+']('+source['url']+')')
        st.caption('Existing nutrient limits can be reviewed in Advanced nutrient settings.')
    _advanced_goal_controls(state,action,save_guidance)
