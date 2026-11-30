"""Local MealPlan interface. Run: python -m streamlit run app.py"""
import copy
import os
from pathlib import Path
import sqlite3
import sys
from urllib.parse import urlparse
import uuid

import streamlit as st

SOURCE_ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(SOURCE_ROOT / "src"))
from meal_agent.intent import GeminiIntentParser, empty_intent, IntentResponseError
from meal_agent.conversation import unsupported_labels
from meal_agent.planning import render_plan
from meal_agent.retrieval import check_index, load_aliases, open_index
from meal_agent.service import execute_turn
from meal_agent.storage import load_session, save_session, session_path
from meal_agent.quantified import load_catalog

# The optional override lets UI tests use an isolated tiny dataset.
ROOT = Path(os.environ.get("MEALPLAN_PROJECT_ROOT", SOURCE_ROOT))

CSS = """
<style>
.block-container {max-width: 1220px; padding: 2rem 2.5rem 3rem;}
h1 {letter-spacing: -0.045em; font-weight: 700;}
h2, h3 {letter-spacing: -0.02em;}
[data-testid="stVerticalBlockBorderWrapper"] {background: white; border-radius: 16px;}
[data-testid="stMetric"] {background: white; border: 1px solid #dce7df;
    border-radius: 14px; padding: 1rem 1.15rem;}
[data-testid="stMetricValue"] {font-size: 1.65rem;}
[data-testid="stChatMessage"] {border-radius: 12px;}
[data-testid="stCaptionContainer"] {font-size: .9rem; color: #52685b;}
button {border-radius: 10px !important;}
@media (max-width: 760px) {.block-container {padding: 1.5rem 1rem;}}
</style>
"""


class LazyParser:
    def parse(self, text, state):
        return GeminiIntentParser(ROOT).parse(text, state)


def checkbox_key(name, ingredient):
    return f"shopping:{name}:{ingredient}"


def inventory_unconfirmed(plan):
    return plan.get("planning_mode") == "preference" and plan.get("inventory_status") == "unconfirmed"


def start_session(name):
    session_path(ROOT, name)  # Validate before using a URL-supplied value.
    st.query_params["session"] = name
    for key in ["active_session", "meal_state", "notice", "last_change", "last_action_feedback"]:
        st.session_state.pop(key, None)


def run_action(text, connection, aliases, name, direct_intent=None):
    before = st.session_state["meal_state"]
    target_day = direct_intent.get("replace_day") if direct_intent and direct_intent.get("intent") == "replace" else None
    st.session_state["last_change"] = None
    st.session_state.pop("last_action_feedback", None)

    def feedback(kind, message):
        st.session_state["notice"] = (kind, message)
        if target_day is not None:
            st.session_state["last_action_feedback"] = {"day": target_day, "kind": kind, "message": message}

    try:
        with st.spinner("Updating your plan…" if direct_intent else "Reading your request…"):
            outcome = execute_turn(text, before, LazyParser(), connection, aliases, ROOT,
                                   session_path(ROOT, name), direct_intent=direct_intent)
    except IntentResponseError as exc:
        feedback("warning", str(exc))
        return
    except (OSError, ValueError, sqlite3.Error) as exc:
        feedback("error", "Could not update your plan: " + str(exc))
        return
    except Exception as exc:
        message = (f"Could not complete the action ({type(exc).__name__}). Your plan is saved. Try again." if direct_intent else
                   f"Model request failed ({type(exc).__name__}). Check your Google sign-in and retry. Your plan is saved.")
        feedback("error", message)
        return
    after = outcome["state"]
    if outcome["plan_changed"]:
        old = {item["ingredient"] for item in before["plan"]["shopping_list"]} if before["plan"] else set()
        new = {item["ingredient"] for item in after["plan"]["shopping_list"]}
        for ingredient in old - new:
            st.session_state.pop(checkbox_key(name, ingredient), None)
    st.session_state["meal_state"] = after
    if outcome.get("quantity_changed"):
        st.query_params["qplan"]=after["quantity_plan_id"]
    kind = "success" if outcome["status"] in ["planned", "replaced", "shown"] else "warning"
    message = outcome["message"]
    if outcome["status"] == "replaced":
        message = f"Day {outcome['change']['day']} updated to {outcome['change']['new_title']}. Shopping list updated."
    feedback(kind, message)
    st.session_state["last_change"] = outcome["change"]


def render_sidebar(name, aliases):
    with st.sidebar:
        st.markdown("### MealPlan")
        st.caption("Plan lunches with the ingredients you have.")
        if st.button("New chat", width="stretch", key="new_session"):
            start_session("web-" + uuid.uuid4().hex[:12])
            st.rerun()
        with st.expander("Resume a chat"):
            with st.form("open_session"):
                entered = st.text_input("Session name", placeholder="e.g. web-123abc")
                if st.form_submit_button("Open session"):
                    try:
                        path = session_path(ROOT, entered)
                        if not path.is_file():
                            raise ValueError("Saved session not found.")
                        load_session(path, aliases)
                        start_session(entered)
                        st.rerun()
                    except (OSError, ValueError) as exc:
                        st.error(str(exc))
        st.caption("Current session")
        st.code(name, language=None)
        st.divider()
        st.markdown("**Planning options**")
        st.write("Lunches for one person\n\nMeal planner: 1–7 days. Portions: 1–3 days.\n\nSwap meals, check groceries and export your plan.")
        st.caption("Draft recipes use unverified portions and nutrition. Chat sends your text to Google and may incur charges. Swaps, checklists and exports run locally.")


def render_chat(connection, aliases, name):
    messages = st.session_state["meal_state"]["messages"]
    if messages:
        st.subheader("Planning chat")
        with st.container(height=360, border=True, autoscroll=True):
            for message in messages:
                with st.chat_message(message["role"]):
                    st.write(message["text"])
        prompt = st.chat_input("Ask for a change…", max_chars=4000, key="meal_chat")
    else:
        st.header("What’s in your kitchen?")
        st.write("Tell us what you have and how many lunches you need.")
        with st.form("start_plan", clear_on_submit=True):
            request = st.text_area("Your ingredients and preferences", max_chars=4000,
                                   placeholder="I have chicken, broccoli and eggs. Plan three lunches under 30 minutes each.")
            submitted = st.form_submit_button("Send", type="primary")
        prompt = request.strip() if submitted else None
    if prompt:
        run_action(prompt, connection, aliases, name)
        st.rerun()
    if st.button("Try a 3-day plan", key="try_example", width="stretch",
                 help="Try chicken, broccoli and eggs with a 30-minute time limit. Runs locally."):
        intent = empty_intent("plan")
        intent.update(ingredients=["chicken breast", "broccoli", "egg"], days=3, max_minutes=30,planning_mode="types")
        run_action("Plan three lunches with chicken breast, broccoli and eggs, up to 30 minutes each.", connection, aliases, name, intent)
        st.rerun()
    st.caption("The example runs locally. Your plan is saved as you make changes.")


def render_meals(plan, connection, aliases, name):
    pending = st.session_state["meal_state"].get("pending") or {}
    blockers = pending.get("unsupported_constraints", [])
    if blockers:
        st.warning("Swaps paused. These requirements need review: " + ", ".join(unsupported_labels(blockers)) + ". Your current plan is saved.")
        st.caption("Update or withdraw those requirements in chat to resume swapping.")
    if plan["unfilled_days"]:
        st.warning("Days still open: " + ", ".join(map(str, plan["unfilled_days"])) + ". Try adding ingredients or adjusting the time limit.")
    for meal in plan["meals"]:
        with st.container(border=True):
            details, action = st.columns([3, 1])
            details.caption(f"Day {meal['day']} · Lunch")
            details.subheader(meal["title"])
            minutes = meal["total_minutes"]
            time_label = f"{minutes:g} min" if minutes is not None else "unknown"
            st.caption(f"Recipe time: {time_label} · Original servings: {meal['servings'] or 'unknown'} (unscaled)")
            if minutes is not None and meal.get("instruction_time_floor", 0) > minutes:
                st.warning("A step takes longer than the listed total. Check the instructions for timing.")
            preference_mode = plan.get("planning_mode") == "preference"
            unconfirmed = inventory_unconfirmed(plan)
            st.write(("**Matches your preferences** " + ", ".join(meal.get("matched_preferred_ingredients", []))) if preference_mode
                     else "**On hand** " + ", ".join(meal["matched_ingredients"]))
            st.caption(f"{meal['missing_type_count']} ingredients to check against your inventory." if unconfirmed
                       else f"{meal['missing_type_count']} ingredients on your shopping list.")
            if meal.get("possible_unlisted_ingredients"):
                st.warning("The instructions may also use: " + ", ".join(meal["possible_unlisted_ingredients"])
                           + ". Check these separately; they are missing from the source ingredient list.")
            if action.button("Swap meal", key=f"replace_{meal['day']}", width="stretch", disabled=bool(blockers),
                         help="Resolve the outstanding requirements in chat first." if blockers else "Swap only this day and update groceries locally."):
                intent = empty_intent("replace")
                intent["replace_day"] = meal["day"]
                run_action(f"Swap lunch on day {meal['day']} with the same requirements.", connection, aliases, name, intent)
                st.rerun()
            attempt = st.session_state.get("last_action_feedback")
            if attempt and attempt["day"] == meal["day"]:
                getattr(st, attempt["kind"])(attempt["message"])
            with st.expander("Ingredients & instructions"):
                st.write("**All ingredients**")
                st.write(", ".join(meal["ingredient_names"]))
                st.write("**Check against your inventory**" if unconfirmed else "**To pick up**")
                st.write(", ".join(meal["missing_ingredients"]) or "None by ingredient name")
                st.write("**Original instructions**")
                for step, instruction in enumerate(meal["instructions"], 1):
                    st.write(f"{step}. {instruction}")
                url = urlparse(meal["source_url"])
                if url.scheme == "https" and url.hostname in ["food.com", "www.food.com"]:
                    st.link_button("View source recipe", meal["source_url"])
                st.caption("Links use the source recipe ID. Check ingredients and allow for waiting time.")


def shopping_text(plan):
    heading = "Ingredient checklist — verify what you have" if inventory_unconfirmed(plan) else "Shopping list — quantities to confirm"
    return heading + "\n\n" + "\n".join(
        f"- {item['ingredient']} (days {', '.join(map(str, item['needed_on_days']))})"
        for item in plan["shopping_list"])


def render_shopping(plan, name):
    st.subheader("Shopping list")
    st.caption("Ingredients are combined across days, including seasonings.")
    if plan is None:
        st.info("Generate a plan to see your shopping list.")
        return
    if inventory_unconfirmed(plan):
        st.info("Check what you already have before buying. This list includes every required ingredient.")
    if not plan["shopping_list"]:
        st.info("All listed ingredients are on hand. Check that you have enough.")
    state = st.session_state["meal_state"]
    prior = set(state.get("shopping_checked", []))
    checked = []
    with st.container(border=True, height=520):
        for item in plan["shopping_list"]:
            ingredient = item["ingredient"]
            key = checkbox_key(name, ingredient)
            if key not in st.session_state:
                st.session_state[key] = ingredient in prior
            label = ingredient + " · Days " + ", ".join(map(str, item["needed_on_days"])) + ""
            if st.checkbox(label, key=key):
                checked.append(ingredient)
    if set(checked) != prior:
        updated = copy.deepcopy(state)
        updated["shopping_checked"] = checked
        try:
            save_session(session_path(ROOT, name), updated)
            st.session_state["meal_state"] = updated
        except (OSError, ValueError):
            st.error("Could not save your checklist. Try again.")
    st.caption(f"{len(checked)} of {len(plan['shopping_list'])} checked · Confirm quantities before shopping.")
    st.download_button("Download shopping list", shopping_text(plan), "mealplan-shopping.txt",
                       mime="text/plain", key="download_shopping", width="stretch", on_click="ignore")
    st.download_button("Download lunch plan", render_plan(plan), "mealplan-menu.md",
                       mime="text/markdown", key="download_menu", width="stretch", on_click="ignore")


def main():
    st.set_page_config(page_title="MealPlan · Lunch planner", page_icon="🥬", layout="wide", initial_sidebar_state="collapsed")
    st.markdown(CSS, unsafe_allow_html=True)  # Constant styling only; no user HTML.
    st.title("MealPlan")
    workspace = st.radio("Planning mode", ["Meal planner", "Portions & nutrition (beta)"],
                         index=1 if st.query_params.get("mode") == "quantified" else 0,
                         horizontal=True, key="planning_workspace")
    if workspace == "Portions & nutrition (beta)":
        st.query_params["mode"] = "quantified"
        from meal_agent.quantified_ui import render_quantified_workspace
        render_quantified_workspace(ROOT)
        return
    if "mode" in st.query_params:
        del st.query_params["mode"]
    try:
        aliases = load_aliases(ROOT / "config/ingredient_aliases.json", ROOT / "config/retrieval_aliases.json")
    except (OSError, ValueError):
        st.error("Ingredient configuration is missing. Start the app from the project folder.")
        return
    name = st.query_params.get("session") or st.session_state.get("active_session") or "web-" + uuid.uuid4().hex[:12]
    try:
        path = session_path(ROOT, name)
    except ValueError as exc:
        st.error(str(exc))
        if st.button("Start a new chat", key="recover_name"):
            start_session("web-" + uuid.uuid4().hex[:12])
            st.rerun()
        return
    st.query_params["session"] = name
    render_sidebar(name, aliases)
    if st.session_state.get("active_session") != name:
        try:
            state = load_session(path, aliases)
        except (OSError, ValueError) as exc:
            st.error("Could not restore session: " + str(exc) + ". Start a new chat from the sidebar.")
            return
        st.session_state["active_session"] = name
        st.session_state["meal_state"] = state
    try:
        connection = open_index(ROOT / "indexes/recipes.sqlite")
    except sqlite3.Error:
        if st.session_state["meal_state"].get("active_mode")=="quantified":
            connection=None
        else:
            st.error("Recipe index unavailable. Follow the README to prepare the data and build the index.")
            return
    try:
        try:
            if connection is not None:
                check_index(connection, ROOT / "data/processed/foodcom/recipes_lunch.parquet", aliases)
        except (OSError, ValueError, sqlite3.Error):
            st.error("The recipe data and index do not match. Rebuild the index before planning.")
            return
        state = st.session_state["meal_state"]
        plan = state["plan"]
        notice = st.session_state.get("notice")
        if notice:
            getattr(st, notice[0])(notice[1])
        change = st.session_state.get("last_change")
        if change:
            with st.expander(f"Changes to day {change['day']}", expanded=True):
                st.write(change["old_title"] + " → " + change["new_title"])
                if "purchase_delta_g" in change:
                    catalog=load_catalog(ROOT/"data/verified/quantified_catalog.json")
                    st.caption("Purchase changes: "+(", ".join(catalog["foods"][key]["label"]+" "+value+" g" for key,value in change["purchase_delta_g"].items()) or "No change"))
                else:
                    st.caption("Added: " + (", ".join(change["shopping_added"]) or "none") + " · Removed: " + (", ".join(change["shopping_removed"]) or "none"))
        if state.get("active_mode")=="quantified":
            st.info("Using inventory weights and per-meal targets. Specify raw or dry weights when prompted.")
            left,right=st.columns([1,2],gap="large")
            with left:
                render_chat(connection,aliases,name)
            with right:
                pending=state.get("quantity_pending")
                if pending and pending.get("questions"):
                    st.warning("Please confirm: "+"; ".join(pending["questions"]))
                if state.get("quantity_plan"):
                    from meal_agent.quantified_ui import render_quantified_result
                    catalog=load_catalog(ROOT/"data/verified/quantified_catalog.json")
                    def swap(day):
                        intent=empty_intent("replace")
                        intent.update(replace_day=day,planning_mode="quantified")
                        run_action(f"Swap day {day} using the same quantities and targets.",connection,aliases,name,intent)
                    render_quantified_result(ROOT,catalog,state["quantity_plan"],on_replace=swap,key_prefix="chatq",
                                             replacement_paused=bool(pending and pending.get("action")!="replace"))
                else:
                    st.info("Answer the questions in chat to see portions, estimated nutrition and grocery weights. Your previous plan is saved.")
            return
        if plan is None:
            with st.container():
                render_chat(connection, aliases, name)
            return
        chat_column, results_column = st.columns([1, 2], gap="large")
        with chat_column:
            render_chat(connection, aliases, name)
        with results_column:
            lunch, shopping = st.tabs(["Lunch plan", f"Shopping list ({len(plan['shopping_list'])})"])
            with lunch:
                st.caption(f"{plan['planned_days']} of {plan['requested_days']} lunches · 1 person")
                with st.expander("Plan details"):
                    if plan.get("planning_mode") == "preference":
                        st.write("Preferred ingredients:", ", ".join(plan["preferred_ingredients"]))
                    if inventory_unconfirmed(plan):
                        st.write("Inventory still needs confirmation.")
                    else:
                        st.write("On hand:", ", ".join(plan["inventory_ingredients"]))
                    minutes = plan["max_minutes"]
                    st.write(f"Recipe time limit: {minutes:g} min" if minutes is not None else "No time limit")
                    st.caption("Draft recipes use original servings. Check dietary restrictions, nutrition and cooking times.")
                render_meals(plan, connection, aliases, name)
            with shopping:
                render_shopping(plan, name)
    finally:
        if connection is not None:
            connection.close()


if __name__ == "__main__":
    main()
