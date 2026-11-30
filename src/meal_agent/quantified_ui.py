"""Explicit quantity inputs for the first computational milestone; no LLM."""
import json
import copy
import uuid
from pathlib import Path

import streamlit as st

from .quantified import (load_catalog, number, parse_inventory_lines, plan_quantified,
                         render_quantified, replace_quantified)
from .quantified_storage import load_quantified, save_quantified


def _transfer_to_chat(root,catalog,plan):
    from .conversation import new_state
    from .storage import save_session,session_path
    state=new_state()
    state.update(active_mode="quantified",quantity_plan=copy.deepcopy(plan),
                 quantity_plan_path=str(Path(root)/"data/processed/quantified-plans"/st.session_state["q_plan_id"]/"plan.json"),
                 quantity_plan_id=st.session_state["q_plan_id"])
    state["messages"]=[{"role":"assistant","text":"Your portion plan is ready to edit. Try changing the chicken to 300 g, planning two days, or swapping day two."}]
    name="web-"+uuid.uuid4().hex[:12]
    save_session(session_path(root,name),state)
    st.query_params["session"]=name
    st.query_params.pop("mode",None)
    st.session_state["planning_workspace"]="Meal planner"
    for key in ["active_session","meal_state","notice","last_change","last_action_feedback"]:
        st.session_state.pop(key,None)


def _activate(root, catalog, plan):
    name, _ = save_quantified(root, plan, catalog)
    st.session_state["q_plan"] = plan
    st.session_state["q_plan_id"] = name
    st.query_params["qplan"] = name


def render_quantified_workspace(root):
    root = Path(root)
    st.subheader("Portions & nutrition")
    st.caption("Enter raw or dry edible weights using the guide below. This form runs locally.")
    try:
        catalog = load_catalog(root / "data/verified/quantified_catalog.json")
    except (OSError, ValueError, KeyError, TypeError):
        st.error("Build the portion-planning catalog first: python scripts/build_quantified_catalog.py")
        return
    st.info(f"{len(catalog['recipes'])} prototype recipes and {len(catalog['foods'])} ingredients. Quantities and source fields are checked. Recipes have not been kitchen-tested or reviewed by a dietitian.")
    with st.expander("Supported ingredients and weight guide", expanded=False):
        st.write("Use edible weights. Weigh rice, pasta and lentils dry, chicken without skin or bones, and potatoes peeled.")
        st.dataframe([{"Accepted name": key, "Ingredient type": food["source_description"], "Source": f"FDC {food['fdc_id']}"}
                      for key, food in catalog["foods"].items()], hide_index=True, width="stretch")
    restored_id = st.query_params.get("qplan")
    if restored_id and st.session_state.get("q_plan_id") != restored_id:
        try:
            st.session_state["q_plan"] = load_quantified(root, restored_id, catalog)
            st.session_state["q_plan_id"] = restored_id
            request = st.session_state["q_plan"]["request"]
            st.session_state["q_inventory"] = "\n".join(f"{item['ingredient']} {item['quantity']} g" for item in request["inventory"])
            st.session_state["q_days"] = request["days"]
            st.session_state["q_require_meat"] = request["require_meat"]
            st.session_state["q_excluded"] = request["excluded"]
            st.session_state["q_adjust"] = request["allow_portion_adjustment"]
            for widget, macro, bound in [("q_energy_min","energy_kcal","min"),("q_energy_max","energy_kcal","max"),("q_protein_min","protein_g","min")]:
                value = request["targets"].get(macro, {}).get(bound)
                st.session_state[widget] = float(value) if value is not None else None
        except (OSError, ValueError, KeyError, TypeError):
            st.warning("Could not restore this plan. The nutrition data may have changed. Submit the form to recalculate.")
    if st.button("Use example inventory", key="q_example"):
        st.session_state["q_inventory"] = "chicken_breast_raw 500 g\nbrown_rice_dry 300 g\nbroccoli_raw 500 g\ncarrot_raw 300 g"
        st.session_state["q_notice"] = ("info", "Example inventory loaded. Adjust the weights to match your kitchen and enter any targets yourself.")
    st.session_state.setdefault("q_days", 3)
    with st.form("q_request_form"):
        st.text_area("Inventory (one ingredient per line, or leave blank to buy everything)", key="q_inventory",
                     placeholder="chicken_breast_raw 500 g\nbrown_rice_dry 0.3 kg\nbroccoli_raw 500 g")
        days = st.number_input("Number of lunches", min_value=1, max_value=3, step=1, key="q_days")
        meat = st.checkbox("Include meat in every lunch", key="q_require_meat")
        excluded = st.multiselect("Exclude ingredients (allergens are not verified)", options=list(catalog["foods"]),
                                  format_func=lambda key: catalog["foods"][key]["label"], key="q_excluded")
        st.write("Optional targets per lunch. Leave blank for estimates only.")
        a, b, c = st.columns(3)
        energy_min = a.number_input("Minimum energy (kcal)", min_value=0.0, value=None, step=1.0, key="q_energy_min")
        energy_max = b.number_input("Maximum energy (kcal)", min_value=0.0, value=None, step=1.0, key="q_energy_max")
        protein_min = c.number_input("Minimum protein (g)", min_value=0.0, value=None, step=1.0, key="q_protein_min")
        adjust = st.checkbox("Allow portions of 0.75×, 1×, 1.25× or 1.5×", key="q_adjust")
        st.caption("Estimates cover listed ingredients only. Additions such as oils, sauces and seasonings are excluded.")
        submitted = st.form_submit_button("Calculate lunches and groceries", type="primary")
    if submitted:
        try:
            targets = {}
            if any(value is not None for value in [energy_min, energy_max, protein_min]):
                bounds = {key: str(value) for key, value in [("min", energy_min), ("max", energy_max)] if value is not None}
                if bounds:
                    targets["energy_kcal"] = bounds
                if protein_min is not None:
                    targets["protein_g"] = {"min": str(protein_min)}
            request = {"days": int(days), "inventory": parse_inventory_lines(st.session_state["q_inventory"], catalog),
                       "targets": targets, "require_meat": meat, "excluded": excluded, "allow_portion_adjustment": adjust}
            with st.spinner("Calculating portions, nutrition and groceries…"):
                plan = plan_quantified(catalog, request)
                if plan["status"] == "estimated":
                    _activate(root, catalog, plan)
                    message = "Saved. Each lunch meets your specified targets." if targets else "Saved. Showing estimates without targets."
                    st.session_state["q_notice"] = ("success", message + " Ingredient weights and purchases are listed below.")
                    st.session_state.pop("q_change", None)
                else:
                    st.session_state["q_notice"] = ("warning", plan["message"] + " Your previous portion plan is saved.")
        except (ValueError, OSError, KeyError, TypeError) as exc:
            st.session_state["q_notice"] = ("error", str(exc) + " Your previous portion plan is saved.")
    notice = st.session_state.get("q_notice")
    if notice:
        getattr(st, notice[0])(notice[1])
    plan = st.session_state.get("q_plan")
    if not plan:
        return
    if plan["catalog_sha256"] != catalog["catalog_sha256"]:
        st.warning("Recalculate using the current nutrition data before swapping meals.")
        return
    change = st.session_state.get("q_change")
    if change:
        st.success(f"Day {change['day']}: {change['old_title']} → {change['new_title']}. Nutrition, inventory allocations and purchases updated for this swap.")
    st.button("Continue in chat", key="q_to_chat", on_click=_transfer_to_chat, args=(root,catalog,plan))
    render_quantified_result(root,catalog,plan)


def render_quantified_result(root, catalog, plan, on_replace=None, key_prefix="q", replacement_paused=False):
    st.subheader("Daily portions and nutrition estimates")
    for meal in plan["meals"]:
        with st.container(border=True):
            st.markdown(f"### Day {meal['day']} · {meal['title']}")
            st.caption(f"Base portion × {meal['portion_factor']} · Raw ingredients for one lunch")
            metrics = st.columns(4)
            for column, key, label, suffix in zip(metrics, ["energy_kcal", "protein_g", "fat_g", "carbohydrate_g"],
                                                  ["Energy", "Protein", "Fat", "Carbs"], ["kcal", "g", "g", "g"]):
                column.metric(label, f"{float(meal['nutrition'][key]):.1f} {suffix}")
            st.write(", ".join(f"{catalog['foods'][key]['label']} {value} g" for key, value in meal["ingredients_g"].items()))
            if st.button("Swap meal and recalculate", key=f"{key_prefix}_replace_{meal['day']}",disabled=replacement_paused,
                         help="Confirm outstanding details in chat before swapping." if replacement_paused else "Recalculate this meal using your saved requirements."):
                try:
                    if on_replace is not None:
                        on_replace(meal["day"])
                        st.rerun()
                    result = replace_quantified(catalog, plan, meal["day"])
                    if result["status"] == "replaced":
                        _activate(root, catalog, result["plan"])
                        st.session_state["q_change"] = result["change"]
                        st.session_state["q_notice"] = ("success", "Meal swapped and new version saved.")
                    else:
                        st.session_state["q_notice"] = ("warning", result["message"])
                    st.rerun()
                except (ValueError, OSError, KeyError, TypeError) as exc:
                    st.error(str(exc) + " Your previous plan is saved.")
            attempt=st.session_state.get("last_action_feedback") if key_prefix=="chatq" else None
            if attempt and attempt["day"]==meal["day"]:
                getattr(st,attempt["kind"])(attempt["message"])
            with st.expander("Instructions and inventory allocation"):
                for index, step in enumerate(meal["steps"], 1):
                    st.write(f"{index}. {step}")
                st.dataframe([{"Ingredient": catalog["foods"][item["ingredient"]]["label"], "From inventory (g)": item["from_stock_g"],
                               "To buy for this meal (g)": item["purchase_g"]} for item in meal["allocation"]], hide_index=True)
    st.subheader("Groceries and remaining inventory")
    st.caption("Stock is allocated in day order. Purchases use edible weights before package rounding or trimming losses. Allocations reserve stock for this plan.")
    st.dataframe([{"Ingredient": item["label"], "Required (g)": item["required_g"], "Available (g)": item["available_g"], "Allocated (g)": item["from_stock_g"],
                   "To buy (g)": item["purchase_g"], "Remaining (g)": item["remaining_g"]} for item in plan["ingredient_balance"]], hide_index=True, width="stretch")
    with st.expander("Targets, totals and data sources"):
        st.write("Your per-lunch targets:", plan["request"]["targets"] or "No targets set. Estimates alone do not assess dietary balance.")
        st.write("Totals for all lunches:", plan["total_nutrition"])
        st.caption("Lunch totals exclude other meals and snacks. Energy uses USDA 2047, or 1008 for older records.")
        used = sorted({key for meal in plan["meals"] for key in meal["ingredients_g"]})
        for key in used:
            food = catalog["foods"][key]
            st.markdown(f"[{food['label']} · FDC {food['fdc_id']}]({food['source_url']})")
            st.caption(food["source_description"] + " · Per 100 g: " + str(food["per_100g"]))
        st.markdown(f"[USDA documentation]({catalog['source']['documentation']}) · [Cooking temperature guidance]({catalog['safety_source']})")
    left, right = st.columns(2)
    left.download_button("Download portions and groceries", render_quantified(plan, catalog), "mealplan-quantity.md",
                         mime="text/markdown", on_click="ignore")
    right.download_button("Download plan as JSON", json.dumps(plan, ensure_ascii=False, indent=2), "mealplan-quantity.json",
                          mime="application/json", on_click="ignore")
    st.caption("Chat and form plans use the same calculations. Estimates cover raw ingredients for up to three lunches.")
