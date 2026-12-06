"""Explicit quantity inputs for the first computational milestone; no LLM."""
import json
import copy
import uuid
from pathlib import Path

import streamlit as st

from .quantified import (display_amounts, display_number, display_row, load_active_catalog, number, parse_inventory_lines, plan_quantified,
                         render_quantified, replace_quantified)
from .quantified_storage import load_quantified, save_quantified


FOOD_NAMES = {
    "chicken_breast_raw": "Chicken breast",
    "chicken_thigh_raw": "Chicken thigh",
    "beef_ground_raw": "Ground beef",
    "brown_rice_dry": "Brown rice",
    "white_rice_dry": "White rice",
    "pasta_dry": "Pasta",
    "broccoli_raw": "Broccoli",
    "carrot_raw": "Carrot",
    "tomato_grape_raw": "Grape tomatoes",
    "onion_raw": "Yellow onion",
    "potato_raw": "Potato",
    "lentils_dry": "Lentils",
}

RECIPE_TEXT = {
    "鸡胸肉西兰花糙米碗": "Chicken and broccoli brown rice bowl",
    "按显示克数称量生的可食食材和干米；禽肉与蔬菜分别处理。": "Weigh the raw edible ingredients and dry rice. Prepare poultry separately from vegetables.",
    "糙米按包装说明加饮用水煮熟；水量不用于推断熟饭克数。": "Cook brown rice in water according to the package. Use its dry weight for this plan.",
    "鸡胸肉切块，与洋葱加饮用水焖煮，西兰花蒸熟；用食物温度计确认鸡肉中心至少74°C。": "Dice the chicken and simmer with onion and water. Steam the broccoli. Check that the chicken reaches 74°C in the center.",
    "将本配方全部食材作为显示份量食用；本配方未加入油或调味料。": "Serve all the ingredients together in the indicated portion, without added oil or seasoning.",
    "鸡胸肉胡萝卜小番茄白米碗": "Chicken, carrot and tomato rice bowl",
    "称量生可食食材和干米，分别处理生禽肉与蔬菜。": "Weigh raw ingredients and dry rice. Handle poultry separately from vegetables.",
    "白米按包装说明加饮用水煮熟；胡萝卜切片蒸熟，小番茄洗净。": "Cook the white rice according to the package. Slice and steam the carrots. Wash the tomatoes.",
    "鸡胸肉加饮用水煮熟，用温度计确认中心至少74°C。": "Cook the chicken breast in water until the center reaches 74°C on a thermometer.",
    "组合米饭、鸡肉和蔬菜；未加入油或调味料。": "Combine rice, chicken and vegetables without added oil or seasoning.",
    "鸡腿肉西兰花土豆焖盘": "Chicken thighs with broccoli and potatoes",
    "按克数称量去皮去骨生鸡腿肉、去皮生土豆及其他生可食食材。": "Weigh raw boneless skinless chicken thighs, peeled potatoes and the other edible ingredients.",
    "土豆切块加饮用水煮熟；鸡腿肉和洋葱另锅加水焖煮，确保鸡肉中心至少74°C。": "Dice and boil the potatoes. In a separate pan simmer chicken and onion in water until the chicken reaches 74°C.",
    "西兰花蒸熟，与熟土豆和鸡腿肉组合；不额外加入油或调味料。": "Steam the broccoli and serve with the chicken and potatoes, without added oil or seasoning.",
    "牛肉末西兰花胡萝卜米饭": "Beef and broccoli rice bowl",
    "按克数称量生牛肉末、生蔬菜和干白米；分别处理生肉与蔬菜。": "Weigh raw ground beef, raw vegetables and dry rice. Handle meat separately from vegetables.",
    "白米按包装说明煮熟，胡萝卜和西兰花蒸熟。": "Cook rice according to the package and steam the carrots and broccoli.",
    "牛肉末放入不粘锅，加饮用水并翻散焖熟，用温度计确认中心至少71°C。": "Break up the beef in a nonstick pan with water. Cook until its center reaches 71°C on a thermometer.",
    "保留肉汁组合各食材；不额外加油或调味料。": "Combine the ingredients with their cooking juices, without added oil or seasoning.",
    "小番茄洋葱牛肉末意面": "Beef pasta with grape tomatoes and onion",
    "称量生牛肉末、生可食蔬菜和干意面。": "Weigh raw ground beef, edible vegetables and dry pasta.",
    "意面按包装说明加饮用水煮熟；未用包装杯数或熟面重量替代干重。": "Cook pasta according to the package. Use its dry weight for planning.",
    "牛肉末、切碎小番茄和洋葱加水焖煮，翻散肉末，确认肉末中心至少71°C。": "Simmer beef, chopped tomatoes and onion in water. Break up the beef and check it reaches 71°C.",
    "将肉和蔬菜连汁与意面组合；不额外加入油或酱料。": "Combine pasta with the meat, vegetables and juices, without added oil or sauce.",
    "鸡胸肉西兰花小番茄意面": "Chicken pasta with broccoli and tomatoes",
    "称量生的可食食材和干意面，生禽肉与蔬菜分开处理。": "Weigh the raw ingredients and dry pasta. Handle poultry separately from vegetables.",
    "意面按包装说明煮熟；西兰花蒸熟。": "Cook the pasta according to the package and steam the broccoli.",
    "鸡胸肉和小番茄加水焖熟，温度计确认鸡肉中心至少74°C。": "Simmer chicken and tomatoes in water. Check that the chicken reaches 74°C on a thermometer.",
    "将全部食材连肉汁组合；不额外加入油或调味料。": "Combine the ingredients with the cooking juices, without added oil or seasoning.",
    "小扁豆胡萝卜糙米碗": "Lentil and carrot brown rice bowl",
    "称量干小扁豆、干糙米及生可食蔬菜。": "Weigh dry lentils, dry brown rice and raw vegetables.",
    "小扁豆和糙米分别按包装要求清洗、加饮用水并煮至熟软；不把吸水后的重量当成新的食材需求。": "Rinse and cook the lentils and rice separately according to their packages until tender. Use dry weights for planning.",
    "胡萝卜和洋葱切块加水煮熟。": "Dice and cook carrots and onion in water.",
    "组合食材；不额外加入油或调味料。": "Combine all ingredients without added oil or seasoning.",
    "小扁豆小番茄土豆炖盘": "Lentil, tomato and potato stew",
    "称量干小扁豆、去皮生土豆及其余生可食食材。": "Weigh dry lentils, raw peeled potatoes and the other vegetables.",
    "小扁豆按包装要求加饮用水煮至熟软；土豆、洋葱和小番茄切块另煮至熟。": "Cook lentils in water according to the package until tender. Separately dice and cook potatoes, onion and tomatoes.",
    "将全部食材连可食汤汁组合；不额外加入油或调味料。": "Combine the ingredients and broth without added oil or seasoning.",
    "鸡胸肉小扁豆胡萝卜米饭": "Chicken and lentil rice bowl",
    "按克数称量生鸡胸肉、生胡萝卜、干小扁豆与干白米。": "Weigh raw chicken, raw carrots, dry lentils and dry white rice.",
    "小扁豆和白米分别按包装说明加饮用水煮熟；胡萝卜蒸熟。": "Cook lentils and rice separately according to their packages. Steam the carrots.",
    "鸡肉另锅加水煮熟，温度计确认中心至少74°C；分别处理生肉器具与熟食。": "Cook the chicken separately in water until it reaches 74°C on a thermometer. Keep raw-meat utensils away from cooked food.",
    "组合本配方全部食材；不额外加入油或调味料。": "Combine the ingredients without added oil or seasoning.",
    "牛肉末小扁豆西兰花土豆盘": "Beef and lentils with broccoli and potatoes",
    "称量生牛肉末、干小扁豆、去皮生土豆和生西兰花。": "Weigh raw beef, dry lentils, peeled raw potatoes and raw broccoli.",
    "小扁豆按包装要求煮熟；土豆与西兰花分别蒸煮至熟。": "Cook lentils according to the package. Cook potatoes and broccoli separately until tender.",
    "牛肉末加饮用水翻散焖熟，温度计确认中心至少71°C。": "Break up and simmer the beef in water until it reaches 71°C on a thermometer.",
    "保留肉汁组合所有食材；不额外加入油或调味料。": "Combine the ingredients and cooking juices without added oil or seasoning.",
}

def food_name(key):
    return FOOD_NAMES.get(key, key.replace("_", " ").title())


def read_inventory(text, catalog):
    # Add display aliases only for parsing. The verified catalog and digest stay intact.
    foods = {key: {**food, "aliases": [*food["aliases"], food_name(key)]}
             for key, food in catalog["foods"].items()}
    return parse_inventory_lines(text, {**catalog, "foods": foods})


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
    st.session_state["planning_workspace"]="对话规划"
    for key in ["active_session","meal_state","notice","last_change","last_action_feedback"]:
        st.session_state.pop(key,None)


def _activate(root, catalog, plan):
    name, _ = save_quantified(root, plan, catalog)
    st.session_state["q_plan"] = plan
    st.session_state["q_plan_id"] = name
    st.query_params["qplan"] = name


def render_quantified_workspace(root):
    root = Path(root)
    try:
        catalog = load_active_catalog(root)
        if st.query_params.get("qplan"):
            try:
                saved = load_quantified(root, st.query_params["qplan"])
                catalog = load_active_catalog(root, saved)
            except (OSError, ValueError, KeyError, TypeError):
                pass  # The selected workspace shows a restore error below.
    except (OSError, ValueError, KeyError, TypeError):
        st.error("还没有有效的可计算食谱库。请先运行：python scripts/activate_western_catalog.py")
        return
    if catalog.get("language") == "en":
        from .western_ui import render_western_workspace
        render_western_workspace(root, catalog)
        return
    if (root / "data/verified/western_catalog.json").exists():
        if st.button("Start a new Western recipe plan", key="q_start_western"):
            st.query_params.pop("qplan", None)
            for key in ["q_plan", "q_plan_id", "q_change", "q_notice"]:
                st.session_state.pop(key, None)
            st.rerun()
    st.header("Plan your portions")
    st.write("Enter what you have to work out how much to cook and buy.")
    restored_id = st.query_params.get("qplan")
    if restored_id and st.session_state.get("q_plan_id") != restored_id:
        try:
            st.session_state["q_plan"] = load_quantified(root, restored_id, catalog)
            st.session_state["q_plan_id"] = restored_id
            request = st.session_state["q_plan"]["request"]
            st.session_state["q_inventory"] = "\n".join(f"{food_name(item['ingredient'])} {item['quantity']} g" for item in request["inventory"])
            st.session_state["q_days"] = request["days"]
            st.session_state["q_require_meat"] = request["require_meat"]
            st.session_state["q_excluded"] = request["excluded"]
            st.session_state["q_adjust"] = request["allow_portion_adjustment"]
            for widget, macro, bound in [("q_energy_min","energy_kcal","min"),("q_energy_max","energy_kcal","max"),("q_protein_min","protein_g","min")]:
                value = request["targets"].get(macro, {}).get(bound)
                st.session_state[widget] = float(value) if value is not None else None
        except (OSError, ValueError, KeyError, TypeError):
            st.warning("Could not restore this plan. The nutrition data may have changed. Submit the form to recalculate.")
    if st.button("Use example ingredients", key="q_example"):
        st.session_state["q_inventory"] = "Chicken breast 500 g\nBrown rice 300 g\nBroccoli 500 g\nCarrot 300 g"
        st.session_state.pop("q_notice", None)
    st.session_state.setdefault("q_days", 3)
    with st.form("q_request_form"):
        st.text_area("Ingredients on hand", key="q_inventory",
                     placeholder="Chicken breast 500 g\nBrown rice 0.3 kg\nBroccoli 500 g")
        st.write("One ingredient per line, in g or kg. Use raw or dry weights. Leave blank to buy everything.")
        days = st.number_input("How many lunches?", min_value=1, max_value=3, step=1, key="q_days")
        with st.expander("Preferences & nutrition targets"):
            meat = st.checkbox("Include meat in every lunch", key="q_require_meat")
            excluded = st.multiselect("Exclude ingredients (allergens are not verified)", options=list(catalog["foods"]),
                                      format_func=food_name, key="q_excluded")
            st.write("Optional targets per lunch. Leave blank for estimates only.")
            a, b, c = st.columns(3)
            energy_min = a.number_input("Minimum energy (kcal)", min_value=0.0, value=None, step=1.0, key="q_energy_min")
            energy_max = b.number_input("Maximum energy (kcal)", min_value=0.0, value=None, step=1.0, key="q_energy_max")
            protein_min = c.number_input("Minimum protein (g)", min_value=0.0, value=None, step=1.0, key="q_protein_min")
            adjust = st.checkbox("Allow portions of 0.75×, 1×, 1.25× or 1.5×", key="q_adjust")
            st.caption("Estimates cover listed ingredients only. Additions such as oils, sauces and seasonings are excluded.")
        submitted = st.form_submit_button("Plan my lunches", type="primary")
    with st.expander("Ingredient guide & data sources", expanded=False):
        st.write(f"{len(catalog['recipes'])} prototype recipes and {len(catalog['foods'])} ingredients. Quantities and source fields are checked. Recipes have not been kitchen-tested or reviewed by a dietitian.")
        st.write("Use edible weights. Weigh rice, pasta and lentils dry, chicken without skin or bones, and potatoes peeled.")
        st.dataframe([{"Ingredient": food_name(key), "Ingredient type": food["source_description"], "Source": f"FDC {food['fdc_id']}"}
                      for key, food in catalog["foods"].items()], hide_index=True, width="stretch")
    if submitted:
        try:
            targets = {}
            if any(value is not None for value in [energy_min, energy_max, protein_min]):
                bounds = {key: str(value) for key, value in [("min", energy_min), ("max", energy_max)] if value is not None}
                if bounds:
                    targets["energy_kcal"] = bounds
                if protein_min is not None:
                    targets["protein_g"] = {"min": str(protein_min)}
            request = {"days": int(days), "inventory": read_inventory(st.session_state["q_inventory"], catalog),
                       "targets": targets, "require_meat": meat, "excluded": excluded, "allow_portion_adjustment": adjust}
            with st.spinner("Calculating portions, nutrition and groceries…"):
                plan = plan_quantified(catalog, request)
                if plan["status"] == "estimated":
                    _activate(root, catalog, plan)
                    message = "Saved. Each lunch meets your specified targets." if targets else "Saved. Showing estimates without targets."
                    st.session_state["q_notice"] = ("success", message + " Ingredient weights and purchases are listed below.")
                    st.session_state.pop("q_change", None)
                else:
                    st.session_state["q_notice"] = ("warning", "Too few different lunches meet your preferences. Adjust your targets, exclusions or number of lunches.")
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
        st.success(f"Day {change['day']}: {RECIPE_TEXT.get(change['old_title'], change['old_title'])} → {RECIPE_TEXT.get(change['new_title'], change['new_title'])}. Nutrition, inventory allocations and purchases updated for this swap.")
    st.button("Continue in chat", key="q_to_chat", on_click=_transfer_to_chat, args=(root,catalog,plan))
    render_quantified_result(root,catalog,plan)


def render_quantified_result(root, catalog, plan, on_replace=None, key_prefix="q", replacement_paused=False, on_component=None):
    if catalog.get("language") == "en":
        from .western_ui import render_western_result
        render_western_result(root, catalog, plan, on_replace, key_prefix, replacement_paused, on_component)
        return
    st.subheader("Daily portions and nutrition estimates")
    for meal in plan["meals"]:
        with st.container(border=True):
            st.markdown(f"### Day {meal['day']} · {RECIPE_TEXT.get(meal['title'], meal['title'])}")
            st.caption(f"Base portion × {display_number(meal['portion_factor'])} · Raw ingredients for one lunch")
            metrics = st.columns(4)
            for column, key, label, suffix in zip(metrics, ["energy_kcal", "protein_g", "fat_g", "carbohydrate_g"],
                                                  ["Energy", "Protein", "Fat", "Carbs"], ["kcal", "g", "g", "g"]):
                column.metric(label, f"{display_number(meal['nutrition'][key])} {suffix}")
            st.write(", ".join(f"{food_name(key)} {display_number(value)} g" for key, value in meal["ingredients_g"].items()))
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
                        st.session_state["q_notice"] = ("warning", "No unused meal matches these settings. Your current plan is saved.")
                    st.rerun()
                except (ValueError, OSError, KeyError, TypeError) as exc:
                    st.error(str(exc) + " Your previous plan is saved.")
            attempt=st.session_state.get("last_action_feedback") if key_prefix=="chatq" else None
            if attempt and attempt["day"]==meal["day"]:
                getattr(st,attempt["kind"])(attempt["message"])
            with st.expander("Instructions and inventory allocation"):
                for index, step in enumerate(meal["steps"], 1):
                    st.write(f"{index}. {RECIPE_TEXT.get(step, step)}")
                st.dataframe([{"Ingredient": food_name(item["ingredient"]), "From inventory (g)": item["from_stock_g"],
                               "To buy for this meal (g)": item["purchase_g"]} for item in map(display_row, meal["allocation"])], hide_index=True)
    st.subheader("Groceries and remaining inventory")
    st.caption("Stock is allocated in day order. Purchases use edible weights before package rounding or trimming losses. Allocations reserve stock for this plan.")
    st.dataframe([{"Ingredient": food_name(item["ingredient"]), "Required (g)": item["required_g"], "Available (g)": item["available_g"], "Allocated (g)": item["from_stock_g"],
                   "To buy (g)": item["purchase_g"], "Remaining (g)": item["remaining_g"]} for item in map(display_row, plan["ingredient_balance"])], hide_index=True, width="stretch")
    with st.expander("Targets, totals and data sources"):
        st.write("Your per-lunch targets:", plan["request"]["targets"] or "No targets set. Estimates alone do not assess dietary balance.")
        st.write("Totals for all lunches:", display_amounts(plan["total_nutrition"]))
        st.caption("Lunch totals exclude other meals and snacks. Energy uses USDA 2047, or 1008 for older records.")
        used = sorted({key for meal in plan["meals"] for key in meal["ingredients_g"]})
        for key in used:
            food = catalog["foods"][key]
            st.markdown(f"[{food_name(key)} · FDC {food['fdc_id']}]({food['source_url']})")
            st.caption(food["source_description"] + " · Per 100 g: " + str(food["per_100g"]))
        st.markdown(f"[USDA documentation]({catalog['source']['documentation']}) · [Cooking temperature guidance]({catalog['safety_source']})")
    left, right = st.columns(2)
    left.download_button("Download portions and groceries", render_quantified(plan, catalog), "mealplan-quantity.md",
                         mime="text/markdown", on_click="ignore")
    right.download_button("Download plan as JSON", json.dumps(plan, ensure_ascii=False, indent=2), "mealplan-quantity.json",
                          mime="application/json", on_click="ignore")
    st.caption("Chat and form plans use the same calculations. Estimates cover raw ingredients for up to three lunches.")

