"""English controls for the 40-dish Western catalog, using the shared planner."""
import html
import json
import streamlit as st

from .quantified import parse_inventory_lines, plan_quantified, replace_quantified, render_quantified
from .quantified_storage import load_quantified
from .view_model import food_name, meal_card, shopping_items, week_summary


def render_western_workspace(root, catalog):
    from .quantified_ui import _activate, _transfer_to_chat
    st.subheader("Western lunch planner")
    st.caption("Plan one person's lunches for 1–3 days using measured edible ingredient inputs.")
    st.info(f"{len(catalog['recipes'])} project-adapted English recipes; main dishes and vegetable sides. Ingredient nutrition is estimated; recipes are pending kitchen review.")
    with st.expander(f"Browse all {len(catalog['recipes'])} recipes and supported ingredients"):
        groups = {g: sum(r.get("group") == g for r in catalog["recipes"]) for g in ["chicken", "pork", "beef", "lamb", "duck", "fish", "shrimp", "vegetable"]}
        st.write(" · ".join(f"{g.title()}: {count}" for g, count in groups.items()))
        for recipe in catalog["recipes"]:
            st.write(recipe["title"] + (" — vegetable side" if recipe["role"] == "vegetable_side" else " — main dish"))
        st.dataframe([{"Input name": f["aliases"][0], "Exact food reference": f["label"], "Weighing form": f["state"]} for f in catalog["foods"].values()], hide_index=True, width="stretch")
    identifier = st.query_params.get("qplan")
    if identifier and st.session_state.get("q_plan_id") != identifier:
        try:
            restored = load_quantified(root, identifier, catalog)
            request = restored["request"]
            st.session_state.update(q_plan=restored, q_plan_id=identifier,
                                    w_inventory="\n".join(f"{catalog['foods'][i['ingredient']]['aliases'][0]} {i['quantity']} g" for i in request["inventory"]),
                                    w_days=request["days"], w_meat=request["require_meat"], w_excluded=request["excluded"],
                                    w_adjust=request["allow_portion_adjustment"], w_groups=request.get("protein_groups", []), w_side=request.get("side_recipe_id"), w_required=request.get("required_ingredients",[]), w_complete=request.get("complete_lunch",False), w_staple=request.get("staple_component_id"))
            for widget, macro, bound in [("w_energy_min", "energy_kcal", "min"), ("w_energy_max", "energy_kcal", "max"), ("w_protein_min", "protein_g", "min")]:
                value = request["targets"].get(macro, {}).get(bound)
                st.session_state[widget] = float(value) if value is not None else None
        except (OSError, ValueError, KeyError, TypeError):
            st.warning("This plan could not be restored with its original data. Existing saved files are retained.")
    if st.button("Fill example inventory", key="w_example"):
        st.session_state["w_inventory"] = "chicken breast 500 g\npasta 300 g\nbroccoli 500 g\nolive oil 100 g\ngarlic 50 g"
    st.session_state.setdefault("w_days", 3)
    sides = [r for r in catalog["recipes"] if r["role"] == "vegetable_side"]
    side_titles = {r["id"]: r["title"] for r in sides}
    with st.form("western_request_form"):
        st.text_area("Available inventory — one food per line; leave blank to buy everything", key="w_inventory", placeholder="pork tenderloin 500 g\nolive oil 100 g")
        st.caption("Use g or kg in the exact listed form: raw edible meat/fish/produce, dry pasta/barley, and as-sold oil/dairy. No cup, piece, cooked-weight or bone-yield conversion is guessed.")
        complete=False
        staple=None
        if 'lunch_composition' in catalog:
            st.session_state.setdefault('w_complete',True)
            complete=st.checkbox('Compose each lunch with a main, staple and vegetables',key='w_complete')
            staple_titles={c['id']:c['title'] for c in catalog['lunch_composition']['staples']}
            staple=st.selectbox('Staple to add when the main lacks one',options=[None,*staple_titles],format_func=lambda x:staple_titles.get(x,'Choose automatically'),key='w_staple',disabled=not complete)
            st.caption('Existing staple ingredients in a main are retained. Added staples and sides use their declared base portions; only the main portion can scale.')
        days = st.number_input("Lunch days", min_value=1, max_value=3, step=1, key="w_days")
        groups = st.multiselect("Main-dish protein groups — empty means any", options=["chicken", "pork", "beef", "lamb", "duck", "fish", "shrimp"], key="w_groups")
        side = st.selectbox("Optional vegetable side — same side with each main", options=[None, *side_titles], format_func=lambda x: side_titles.get(x, "Automatic if needed" if complete else "No added side"), key="w_side")
        meat = st.checkbox("Animal protein in each lunch (including fish and shrimp)", key="w_meat")
        excluded = st.multiselect("Exclude exact ingredients", options=list(catalog["foods"]), format_func=lambda x: catalog["foods"][x]["aliases"][0], key="w_excluded")
        required = st.multiselect('Must appear in at least one lunch', options=list(catalog['foods']), format_func=lambda x: catalog['foods'][x]['aliases'][0],key='w_required')
        st.caption("Exact ingredient exclusions do not certify allergy safety. Commercial product labels and cross-contact need separate checks.")
        st.write("Optional confirmed targets for the combined main and side; leave blank to display estimates only.")
        a, b, c = st.columns(3)
        minimum = a.number_input("Minimum energy (kcal)", min_value=0.0, value=None, step=1.0, key="w_energy_min")
        maximum = b.number_input("Maximum energy (kcal)", min_value=0.0, value=None, step=1.0, key="w_energy_max")
        protein = c.number_input("Minimum protein (g)", min_value=0.0, value=None, step=1.0, key="w_protein_min")
        adjust = st.checkbox("Allow 0.75, 1, 1.25 or 1.5 base portions", key="w_adjust")
        st.caption('Previously confirmed fat/carbohydrate bounds and protein maximum are retained when editing this saved plan; change them in chat.')
        st.caption("Whole-lunch estimates include all listed oils, sauces and added components. Component presence is a project rule, not certification of nutritional adequacy. No personal weight-loss target is inferred.")
        submitted = st.form_submit_button("Generate Western plan", type="primary")
    if submitted:
        try:
            previous=st.session_state.get('q_plan')
            prior_targets=previous['request']['targets'] if previous and previous['catalog_sha256']==catalog['catalog_sha256'] else {}
            targets = {k:dict(v) for k,v in prior_targets.items() if k not in ['energy_kcal','protein_g']}
            if 'max' in prior_targets.get('protein_g',{}): targets['protein_g']={'max':prior_targets['protein_g']['max']}
            bounds = {k: str(v) for k, v in [("min", minimum), ("max", maximum)] if v is not None}
            if bounds:
                targets["energy_kcal"] = bounds
            if protein is not None:
                targets.setdefault("protein_g",{})["min"] = str(protein)
            request = {"days": int(days), "inventory": parse_inventory_lines(st.session_state["w_inventory"], catalog),
                       "targets": targets, "require_meat": meat, "excluded": excluded,
                       "allow_portion_adjustment": adjust, "protein_groups": groups, "side_recipe_id": side,"required_ingredients":required}
            if 'lunch_composition' in catalog:
                request['complete_lunch']=complete
                if complete: request['staple_component_id']=staple
            with st.spinner("Checking portions, whole-lunch nutrition and shopping quantities…"):
                plan = plan_quantified(catalog, request)
            if plan["status"] == "estimated":
                _activate(root, catalog, plan)
                st.session_state["w_notice"] = ("success", "Plan saved. Original stock was reserved once and shopping quantities were recalculated.")
                st.session_state.pop("q_change", None)
            else:
                st.session_state["w_notice"] = ("warning", plan["message"] + " The previous plan is retained.")
        except (OSError, ValueError, KeyError, TypeError) as exc:
            st.session_state["w_notice"] = ("error", str(exc) + " The previous plan is retained.")
    notice = st.session_state.get("w_notice")
    if notice:
        getattr(st, notice[0])(notice[1])
    plan = st.session_state.get("q_plan")
    if not plan:
        return
    if plan["catalog_sha256"] != catalog["catalog_sha256"]:
        st.warning("This displayed plan uses an older catalog. Generate a new Western plan to use the new recipes; the saved original is retained.")
        return
    change = st.session_state.get("q_change")
    if change:
        st.success(f"Day {change['day']}: {change['old_title']} → {change['new_title']}. Other main dishes and the selected side are retained; stock and purchases were recalculated.")
    st.button("Continue editing in chat", key="q_to_chat", on_click=_transfer_to_chat, args=(root, catalog, plan))
    render_western_result(root, catalog, plan)


def pills_html(items):
    """Small rounded tags. Each item is (text, kind) with kind in stock/buy/neutral."""
    spans = "".join(f'<span class="mp-pill mp-{kind}">{html.escape(text)}</span>' for text, kind in items)
    return f'<div class="mp-pills">{spans}</div>'


def render_western_result(root, catalog, plan, on_replace=None, key_prefix="q", replacement_paused=False, on_component=None):
    lunch,shopping=st.tabs(['Lunches','Shopping list · '+str(len(plan['shopping_list']))])
    with lunch:
        render_western_meals(root,catalog,plan,on_replace,key_prefix,replacement_paused,on_component)
    with shopping:
        render_western_shopping(catalog,plan)


def render_western_meals(root, catalog, plan, on_replace=None, key_prefix="q", replacement_paused=False, on_component=None):
    from .quantified_ui import _activate
    summary = week_summary(plan)
    st.markdown(f'<div class="mp-week"><h3>This week</h3><span>{summary["lunches"]} lunches · avg {summary["avg_energy_kcal"]} kcal · '
                f'{summary["avg_protein_g"]} g protein</span></div>', unsafe_allow_html=True)
    for meal in plan["meals"]:
        card = meal_card(meal, catalog)
        with st.container(key=f"{key_prefix}_meal_card_{meal['day']}"):
            head, action = st.columns([4, 1], vertical_alignment="top")
            head.markdown(f'<div class="mp-day">Day {card["day"]}</div><div class="mp-title">{html.escape(card["title"])}</div>'
                          f'<div class="mp-meta">{card["energy_kcal"]} kcal · P {card["protein_g"]} · C {card["carbohydrate_g"]} · '
                          f'F {card["fat_g"]} g · portion × {html.escape(str(card["portion_factor"]))}</div>', unsafe_allow_html=True)
            head.markdown(pills_html([(i["name"], i["kind"]) for i in card["ingredients"]]), unsafe_allow_html=True)
            if action.button("Swap main", key=f"{key_prefix}_replace_{meal['day']}", disabled=replacement_paused, width="stretch",
                             help="Replace this day's main dish and recalculate stock and shopping."):
                try:
                    if on_replace:
                        on_replace(meal["day"])
                        st.rerun()
                    outcome = replace_quantified(catalog, plan, meal["day"])
                    if outcome["status"] == "replaced":
                        _activate(root, catalog, outcome["plan"])
                        st.session_state["q_change"] = outcome["change"]
                        st.session_state["w_notice"] = ("success", "Main dish replaced; quantities saved.")
                    else:
                        st.session_state["w_notice"] = ("warning", outcome["message"])
                    st.rerun()
                except (OSError, ValueError, KeyError, TypeError) as exc:
                    st.error(str(exc))
            attempt = st.session_state.get("last_action_feedback") if key_prefix == "chatq" else None
            if attempt and attempt["day"] == meal["day"]:
                getattr(st, attempt["kind"])(attempt["message"])
            if plan['request'].get('complete_lunch'):
                with st.expander("Swap the staple or vegetable side"):
                    render_component_swaps(root, catalog, plan, meal, key_prefix, replacement_paused, on_component)
            with st.expander("Method, recipe references and adaptations"):
                st.caption(f"Base dish portion × {meal['portion_factor']}. Input weights, not cooked portion weights.")
                st.write(" · ".join(f"{food_name(catalog, key)} {value} g" for key, value in meal["ingredients_g"].items()))
                if meal.get('component_presence'):
                    traits=meal['component_presence']
                    st.caption('Project component check: protein main · staple ('+', '.join(traits['staple_food_ids'])+') · vegetables '+traits['vegetable_input_g']+' g input. Not a dietary adequacy certification.')
                    for component in meal['components']:
                        st.write(component['role'].replace('_',' ').title()+': '+component['title'])
                        st.caption(' · '.join(food_name(catalog, k)+' '+v+' g' for k,v in component['ingredients_g'].items()))
                st.caption("Declared ingredient allergens: " + (", ".join(x.replace("_", " ") for x in meal.get("declared_allergens", [])) or "none listed; not an allergy certification"))
                for i, step in enumerate(meal["steps"], 1):
                    st.write(f"{i}. {step}")
                for component in meal.get("components", []):
                    from .provenance import component_sources
                    for line in component_sources(component):st.markdown(line)
                    if component['role']=='staple_component':st.caption('Project-authored formulation; nutrient references are linked below.')
                st.markdown(f"[Cooking safety reference]({catalog['safety_source']})")
    if plan.get('inventory_feedback'):
        from .western_conversation import usage_reason
        with st.expander('Which stock ingredients were used?'):
            st.dataframe([{'Food':catalog['foods'][r['ingredient']]['aliases'][0],
                'Days':', '.join(map(str,r['scheduled_days'])) or 'none',
                'Eligible mains':r['eligible_main_count'],'Required':r['required_by_user'],
                'Explanation':usage_reason(r)} for r in plan['inventory_feedback']],hide_index=True,width='stretch')


def render_component_swaps(root, catalog, plan, meal, key_prefix, replacement_paused, on_component):
    from .quantified_ui import _activate
    for role,key,label in [('staple','staple_id','staple'),('vegetable_side','side_id','vegetable side')]:
        current=meal['component_selection'][key]
        if not current:
            st.caption('The '+label+' is contained in the main recipe; change the main to replace it.')
            continue
        components=(catalog['lunch_composition']['staples'] if role=='staple' else [r for r in catalog['recipes'] if r['role']=='vegetable_side'])
        titles={c['id']:c['title'] for c in components if c['id']!=current}
        choice=st.selectbox('Replace '+label+' on day '+str(meal['day']),options=[None,*titles],format_func=lambda x,t=titles:t.get(x,'Choose an alternative automatically'),key=f"{key_prefix}_{role}_choice_{meal['day']}",disabled=replacement_paused)
        if st.button('Swap '+label+' and recalculate',key=f"{key_prefix}_{role}_swap_{meal['day']}",disabled=replacement_paused):
            try:
                if on_component:
                    on_component(meal['day'],role,choice)
                    st.rerun()
                from .complete_lunch import replace_component
                outcome=replace_component(catalog,plan,meal['day'],role,choice)
                if outcome['status']=='replaced':
                    _activate(root,catalog,outcome['plan'])
                    st.session_state['q_change']=outcome['change']
                    st.session_state['w_notice']=('success','Component replaced; whole-lunch estimates and purchases recalculated.')
                else: st.session_state['w_notice']=('warning',outcome['message'])
                st.rerun()
            except (OSError,ValueError,KeyError,TypeError) as exc:
                st.error(str(exc))


def render_western_shopping(catalog,plan):
    st.markdown('<div class="mp-week"><h3>Shopping list</h3></div>', unsafe_allow_html=True)
    items = shopping_items(plan, catalog)
    if items:
        st.markdown(pills_html([(f"{i['name']} {i['grams']} g", "buy") for i in items]), unsafe_allow_html=True)
    else:
        st.caption("Nothing to buy: your stock covers every listed ingredient.")
    st.caption("Edible input grams; original stock is reserved once. Package sizes and bone/skin losses are not inferred.")
    with st.expander("Full inventory balance"):
        st.dataframe([{"Food": r["label"], "Required g": r["required_g"], "Available g": r["available_g"], "Reserved g": r["from_stock_g"], "Buy g": r["purchase_g"], "Remaining g": r["remaining_g"]} for r in plan["ingredient_balance"]], hide_index=True, width="stretch")
    with st.expander("Food reference data and confirmed targets"):
        st.write("Per-lunch targets:", plan["request"]["targets"] or "None; estimates only")
        for key in sorted({k for m in plan["meals"] for k in m["ingredients_g"]}):
            f = catalog["foods"][key]
            st.markdown(f"[{f['label']} · FDC {f['fdc_id']}]({f['source_url']})")
        st.caption(catalog["calculation_basis"])
    left, right = st.columns(2)
    left.download_button("Download plan and shopping quantities", render_quantified(plan, catalog), "mealplan-western.md", mime="text/markdown", on_click="ignore")
    right.download_button("Download plan JSON", json.dumps(plan, ensure_ascii=False, indent=2), "mealplan-western.json", mime="application/json", on_click="ignore")
