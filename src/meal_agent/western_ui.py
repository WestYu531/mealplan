"""English controls for the 40-dish Western catalog, using the shared planner."""
import json
import streamlit as st

from .quantified import parse_inventory_lines, plan_quantified, replace_quantified, render_quantified
from .quantified_storage import load_quantified


def render_western_workspace(root, catalog):
    from .quantified_ui import _activate, _transfer_to_chat
    st.header("Plan your portions")
    st.write("Enter what you have to work out how much to cook and buy.")
    identifier = st.query_params.get("qplan")
    if identifier and st.session_state.get("q_plan_id") != identifier:
        try:
            restored = load_quantified(root, identifier, catalog)
            request = restored["request"]
            st.session_state.update(q_plan=restored, q_plan_id=identifier,
                                    w_inventory="\n".join(f"{catalog['foods'][i['ingredient']]['aliases'][0]} {i['quantity']} g" for i in request["inventory"]),
                                    w_days=request["days"], w_meat=request["require_meat"], w_excluded=request["excluded"],
                                    w_adjust=request["allow_portion_adjustment"], w_groups=request.get("protein_groups", []), w_side=request.get("side_recipe_id"), w_required=request.get("required_ingredients",[]))
            for widget, macro, bound in [("w_energy_min", "energy_kcal", "min"), ("w_energy_max", "energy_kcal", "max"), ("w_protein_min", "protein_g", "min")]:
                value = request["targets"].get(macro, {}).get(bound)
                st.session_state[widget] = float(value) if value is not None else None
        except (OSError, ValueError, KeyError, TypeError):
            st.warning("This plan could not be restored with its original data. Existing saved files are retained.")
    if st.button("Use example ingredients", key="w_example"):
        st.session_state["w_inventory"] = "chicken breast 500 g\npasta 300 g\nbroccoli 500 g\nolive oil 100 g\ngarlic 50 g"
    st.session_state.setdefault("w_days", 3)
    sides = [r for r in catalog["recipes"] if r["role"] == "vegetable_side"]
    side_titles = {r["id"]: r["title"] for r in sides}
    with st.form("western_request_form"):
        st.text_area("Ingredients on hand", key="w_inventory", placeholder="pork tenderloin 500 g\nolive oil 100 g")
        st.caption("One ingredient per line, in g or kg. Use raw edible weights and dry pasta or barley. Leave blank to buy everything.")
        days = st.number_input("How many lunches?", min_value=1, max_value=3, step=1, key="w_days")
        with st.expander("Preferences & nutrition targets"):
            groups = st.multiselect("Main-dish protein groups — empty means any", options=["chicken", "pork", "beef", "lamb", "duck", "fish", "shrimp"], key="w_groups")
            side = st.selectbox("Optional vegetable side — same side with each main", options=[None, *side_titles], format_func=lambda x: side_titles.get(x, "No added side"), key="w_side")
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
            st.caption("Listed oils, butter and sauces are included. A main and side are not automatically a complete lunch; add an appropriate staple where needed. No personal weight-loss target is inferred.")
        submitted = st.form_submit_button("Plan my lunches", type="primary")
    with st.expander("Ingredient guide & recipe sources"):
        st.write("40 project-adapted English recipes: 34 main dishes and 6 optional vegetable sides. Nutrition is estimated from ingredients; recipes are pending kitchen review.")
        recipe_groups = {g: sum(r.get("group") == g for r in catalog["recipes"]) for g in ["chicken", "pork", "beef", "lamb", "duck", "fish", "shrimp", "vegetable"]}
        st.write(" · ".join(f"{g.title()}: {count}" for g, count in recipe_groups.items()))
        for recipe in catalog["recipes"]:
            st.write(recipe["title"] + (" — vegetable side" if recipe["role"] == "vegetable_side" else " — main dish"))
        st.dataframe([{"Input name": f["aliases"][0], "Exact food reference": f["label"], "Weighing form": f["state"]} for f in catalog["foods"].values()], hide_index=True, width="stretch")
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
            with st.spinner("Checking portions, main/side nutrition and shopping quantities…"):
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


def render_western_result(root, catalog, plan, on_replace=None, key_prefix="q", replacement_paused=False):
    from .quantified_ui import _activate
    lunch_tab, shopping_tab = st.tabs(["Lunch plan", f"Shopping list ({len(plan['shopping_list'])})"])
    with lunch_tab:
        st.write(f"{len(plan['meals'])} lunches · 1 person")
        for meal in plan["meals"]:
            with st.container(border=True):
                details, action = st.columns([3, 1])
                details.write(f"Day {meal['day']} · Lunch")
                details.subheader(meal["title"])
                st.caption(f"Base dish portion × {meal['portion_factor']}. Input weights, not cooked portion weights.")
                for column, key, label, unit in zip(st.columns(4), ["energy_kcal", "protein_g", "fat_g", "carbohydrate_g"], ["Energy estimate", "Protein", "Fat", "Carbohydrate"], ["kcal", "g", "g", "g"]):
                    column.metric(label, f"{float(meal['nutrition'][key]):.1f} {unit}")
                st.write(" · ".join(f"{catalog['foods'][key]['aliases'][0]} {value} g" for key, value in meal["ingredients_g"].items()))
                st.caption("Declared ingredient allergens: " + (", ".join(x.replace("_", " ") for x in meal.get("declared_allergens", [])) or "none listed; not an allergy certification"))
                if action.button("Swap meal", key=f"{key_prefix}_replace_{meal['day']}", disabled=replacement_paused):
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
                with st.expander("Method, recipe references and adaptations"):
                    for i, step in enumerate(meal["steps"], 1):
                        st.write(f"{i}. {step}")
                    for component in meal.get("components", []):
                        ref = component["reference"]
                        st.markdown(f"[{ref.get('title', ref['key'])}]({ref['url']}) · [CC BY-SA 4.0]({ref['license_url']})")
                        st.markdown(f"Wikibooks contributors; snapshot collected by Gosse Minnema. [Contributor history]({ref['history_url']}).")
                        st.markdown("Project formulation: [English recipe specifications](https://github.com/WestYu531/mealplan/blob/main/config/western_recipes_en_v1/recipes.json), recipe ID " + component["recipe_id"].split(":")[-1] + ".")
                        for note in component["adaptation_notes"]:
                            st.caption(note)
                    st.markdown(f"[Cooking safety reference]({catalog['safety_source']})")
    with shopping_tab:
        if plan.get('inventory_feedback'):
            from .western_conversation import usage_reason
            with st.expander('Which stock ingredients were used?'):
                st.dataframe([{'Food':catalog['foods'][r['ingredient']]['aliases'][0],
                    'Days':', '.join(map(str,r['scheduled_days'])) or 'none',
                    'Eligible mains':r['eligible_main_count'],'Required':r['required_by_user'],
                    'Explanation':usage_reason(r)} for r in plan['inventory_feedback']],hide_index=True,width='stretch')
        st.subheader("Inventory and shopping quantities")
        st.caption("Edible input grams; original stock is reserved once. Package sizes and bone/skin losses are not inferred.")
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
