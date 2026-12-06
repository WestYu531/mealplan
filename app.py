"""Local MealPlan interface. Run: python -m streamlit run app.py"""
import re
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
from meal_agent.intent import empty_intent, IntentResponseError
from meal_agent.model_provider import intent_parser
from meal_agent.conversation import unsupported_labels
from meal_agent.planning import render_plan
from meal_agent.retrieval import check_index, load_aliases, open_index
from meal_agent.service import execute_turn
from meal_agent.storage import load_session, save_session, session_path
from meal_agent.quantified import display_number, load_active_catalog

# The optional override lets UI tests use an isolated tiny dataset.
ROOT = Path(os.environ.get("MEALPLAN_PROJECT_ROOT", SOURCE_ROOT))

# Colours, radii and fonts come from .streamlit/config.toml; this only adds layout
# and the small card/tag classes used by the plan views.
CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&family=Plus+Jakarta+Sans:wght@700;800&family=Fraunces:opsz,wght@9..144,500;9..144,600&display=swap');
.block-container {max-width: 1360px; padding: 3.75rem 2rem 3rem;}
h1 {font-size: 1.6rem !important; font-weight: 800 !important; letter-spacing: -0.02em; padding-bottom: 0.25rem !important;}
h2 {font-size: 1.35rem !important; letter-spacing: -0.01em;}
h3 {font-size: 1.15rem !important; letter-spacing: -0.01em;}
[data-testid="stCaptionContainer"] p {color: #66706A; font-size: 0.875rem;}

/* Mode switch as a pill track */
[data-testid="stRadio"] [role="radiogroup"] {background: #DCE2DA; border-radius: 999px; padding: 4px; gap: 4px; width: fit-content;}
[data-testid="stRadioOption"] {padding: 6px 16px; border-radius: 999px; margin: 0;}
[data-testid="stRadioOption"] > div > div:not([data-testid="stMarkdownContainer"]) {display: none;}
[data-testid="stRadioOption"][data-selected="true"] {background: #F4F6F2;}
[data-testid="stRadioOption"][data-selected="true"] p {font-weight: 600;}
[data-testid="stChatMessageAvatarUser"] {background-color: #8BA392 !important; color: #FFFFFF;}
[data-testid="stChatMessageAvatarAssistant"] {background-color: #557060 !important; color: #FFFFFF;}

/* Chat panel and lunch cards share one surface style */
.st-key-health_selected_goal [data-testid="stWidgetLabel"] p {font-size: 1.15rem; font-weight: 700;}
/* Welcome card on the empty planner (western_chat_ui.WELCOME_CARD). */
.mp-welcome {background: #F4F6F2; border: 1px solid #D3DBD1; border-radius: 20px; padding: 24px 28px; margin-bottom: 14px;}
.mp-welcome-title {font-family: "Plus Jakarta Sans", Inter, sans-serif; font-size: 1.5rem; font-weight: 800; margin-bottom: 6px;}
.mp-welcome-lead {color: #4B5D4E; margin: 0 0 18px;}
.mp-steps {display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 12px;}
@media (max-width: 1000px) {.mp-steps {grid-template-columns: minmax(0, 1fr);}}
.mp-step {background: #FFFFFF; border: 1px solid #E1E6DF; border-radius: 16px; padding: 14px 16px;}
/* Steps deepen from light to dark green, 1 -> 3. */
.mp-step-1 {background: #F1F6EF; border-color: #DDE7D9;}
.mp-step-2 {background: #DCE8D6; border-color: #C9DAC2;}
.mp-step-3 {background: #C3D7BA; border-color: #ADC6A3;}
.mp-step-3 .mp-step-num {color: #2E4434;}
.mp-step-3 .mp-step-text {color: #3F4F43;}
.mp-step-num {font-size: 0.72rem; font-weight: 700; letter-spacing: 0.08em; color: #557060;}
.mp-step-title {font-weight: 700; margin: 4px 0 4px; font-size: 0.97rem; white-space: nowrap; overflow: hidden; text-overflow: ellipsis;}
.mp-step-text {font-size: 0.875rem; color: #5B665E; line-height: 1.45;}
.mp-facts {display: flex; flex-wrap: wrap; gap: 8px; margin-top: 16px;}
.mp-fact {font-size: 0.8125rem; padding: 3px 12px; border-radius: 999px; background: #DCE6D6; color: #3F5A45; font-weight: 600;}
.mp-welcome-hint {margin: 14px 0 0; font-size: 0.875rem; font-style: italic; color: #66706A;}
/* Page header banner (app.render_top_nav): food photo, title top left, mode buttons top right. */
.st-key-mp_header {background: #2A5232 url('app/static/header-banner.jpg?v=10') center / cover no-repeat; border-radius: 22px; padding: 24px 32px; margin-bottom: 8px; aspect-ratio: 6 / 1; min-height: 160px; box-sizing: border-box;}
@media (max-width: 900px) {.st-key-mp_header {aspect-ratio: auto; padding: 24px;}}
.st-key-mp_header h1 {color: #FFFFFF !important; font-family: 'Fraunces', Georgia, serif !important; font-weight: 600 !important; letter-spacing: 0 !important; font-size: 2.6rem !important; padding: 0 !important; margin: 0 !important; line-height: 1.1; text-shadow: 0 2px 14px rgba(0,0,0,0.25);}
.st-key-top_nav div:has(> button[data-variant="segmented_control"]) {background: rgba(28,52,34,0.62); border: 1px solid rgba(255,255,255,0.18); border-radius: 999px; padding: 6px 8px; backdrop-filter: blur(8px); width: fit-content; margin-left: auto;}
.st-key-top_nav button {background: transparent !important; border: 0 !important; border-radius: 999px !important; color: #FFFFFF !important; padding: 0 13px !important; min-height: 40px;}
.st-key-top_nav button + button {border-left: 1px solid rgba(255,255,255,0.4) !important; border-radius: 0 !important;}
.st-key-top_nav button p {color: inherit !important; white-space: nowrap; font-weight: 600;}
.st-key-top_nav button:hover {background: rgba(255,255,255,0.12) !important;}
.st-key-top_nav button[aria-checked="true"] {background: rgba(255,255,255,0.92) !important; color: #24412C !important; border-radius: 999px !important;}
/* Success notices read as a quiet italic line under the header, not a big green box. */
[data-testid="stAlert"]:has([data-testid="stAlertContentSuccess"]) > div {background: transparent !important; border: 0 !important; padding: 0 0 0 4px !important;}
[data-testid="stAlertContentSuccess"] p {font-style: italic; color: #4B5D4E; font-size: 0.95rem;}
[data-testid="stAlertContentSuccess"] p::before {content: "✅ "; font-style: normal;}
div[class*="st-key-western_chat_panel"], div[class*="_meal_card_"], div[class*="st-key-w_card_"], div[class*="st-key-p4_card_"] {background: #F4F6F2; border-radius: 20px; padding: 16px 20px;}
[data-testid="stChatMessage"] {background: transparent; padding: 0.5rem 0;}
[data-testid="stChatMessage"]:has([data-testid="stChatMessageAvatarUser"]) {background: #DCE6D6; border-radius: 16px; padding: 0.6rem 0.9rem;}
[data-testid="stExpander"] details {border-color: #D3DBD1; background: transparent;}

.mp-colhead {font-size: 0.8125rem; font-weight: 600; color: #66706A; margin-bottom: 2px;}
.mp-badge {display: inline-block; margin-left: 6px; font-size: 0.75rem; font-weight: 600; padding: 1px 9px; border-radius: 999px; vertical-align: 1px;}
.mp-chilled {background: #DCE6D6; color: #3F5A45;}
.mp-frozen {background: #DCE2E7; color: #46596A;}
.mp-section {font-family: 'Plus Jakarta Sans', Inter, sans-serif; font-size: 1.05rem; font-weight: 700; margin: 0 0 4px;}
.mp-week {display: flex; flex-wrap: wrap; align-items: baseline; justify-content: space-between; gap: 4px 12px; margin: 0.25rem 0 0.25rem;}
.mp-week h3 {margin: 0; padding: 0;}
.mp-week span {color: #66706A; font-size: 0.875rem;}
.mp-day {font-size: 0.8125rem; font-weight: 600; color: #66706A;}
.mp-title {font-family: 'Plus Jakarta Sans', Inter, sans-serif; font-size: 1.125rem; font-weight: 700; line-height: 1.3; margin: 2px 0 4px;}
.mp-meta {font-size: 0.8125rem; color: #66706A;}
.mp-pills {display: flex; flex-wrap: wrap; gap: 6px; margin: 6px 0 2px;}
.mp-pill {font-size: 0.8125rem; padding: 1px 10px; border-radius: 999px;}
.mp-stock {background: #DCE2DA; color: #44584A;}
.mp-buy {background: #EBDCD8; color: #7D4E48;}
.mp-more summary {list-style: none; display: inline-block; cursor: pointer; font-size: 0.8125rem; padding: 1px 10px; border-radius: 999px; border: 1px dashed #A9B5A8; color: #44584A; margin: 2px 0;}
.mp-more summary::-webkit-details-marker {display: none;}
.mp-more .mp-more-close, .mp-more[open] .mp-more-open {display: none;}
.mp-more[open] .mp-more-close {display: inline;}
.st-key-western_chat_panel [data-testid="stChatMessage"] p {font-size: 0.92rem;}
.mp-neutral {background: #E6EAE3; color: #66706A;}
@media (max-width: 760px) {.block-container {padding: 1rem;}}
</style>
"""


class LazyParser:
    def parse(self, text, state):
        return intent_parser(ROOT).parse(text, state)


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
                   f"Local model request failed ({type(exc).__name__}). Start the local model service and retry. Your plan is saved.")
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
        st.caption("Draft recipes use unverified portions and nutrition. Chat uses the self-hosted local model. Swaps, checklists and exports run locally.")


CHAT_COPY = {
    "不吃蘑菇": "no mushrooms",
    "这次没有完整理解你的消息，之前的条件和菜单已保留。请重发。": "I could not fully understand that message. Your previous plan and preferences are saved. Please retry.",
    "这是当前菜单和购物清单。": "Here is your lunch plan and shopping list.",
    "还没有菜单。你有哪些食材，想安排几天午餐？": "What ingredients do you have, and how many lunches would you like?",
    "请说明要规划午餐、替换哪一天，还是查看购物清单。": "Would you like to plan lunches, swap a day, or see your shopping list?",
    "还没有可替换的菜单。请先告诉我已有食材和要安排的天数。": "First, tell me your ingredients and the number of lunches to plan.",
    "换菜会保留原食材、天数和时间上限。若要修改这些条件，请说“重新规划”并说明新条件。": "Swaps use your current ingredients, days and time limit. To change those, ask for a new plan.",
    "当前还不能可靠满足这些要求：": "These requirements are currently unsupported: ",
    "。原菜单保持不变；如愿意暂时不考虑这些条件，请明确说明。": ". Please tell me which requirements you want to adjust.",
    "。尚未生成或修改菜单；如先只做一人午餐的食材种类规划，请明确说明。": ". Would you like to plan lunches for one using ingredient names?",
    "想替换第几天的午餐？": "Which day would you like to swap?",
    "这一天没有已安排的午餐，请指定菜单中已有的天数。": "Choose a day with a planned lunch.",
    "多人份量规划": "portions for multiple people",
    "午餐以外的餐次": "meals other than lunch",
    "每餐都要有肉": "meat in every lunch",
    "你想吃哪些食材": "Which ingredients would you like to eat?",
    "你目前有哪些食材": "What ingredients do you have?",
    "你想选哪些": "Which specific ingredients would you like for: ",
    "（例如西兰花、番茄、菠菜；也可以让我搭配）": " (for example broccoli, tomatoes or spinach; you can also ask me to choose).",
    "（例如西兰花、番茄、菠菜）": " (for example broccoli, tomatoes or spinach).",
    "想安排几天午餐（1–7 天）": "How many lunches would you like (1–7)?",
    "当前支持 1–7 天，请选择天数": "Choose between 1 and 7 lunches.",
    "请给出大于 0 的时间上限，或说明不限时间": "Enter a time limit above zero, or choose no limit.",
    "已记下你想吃的食材：": "Your preferred ingredients: ",
    "？当前按一人午餐草案处理。": " Planning for one person.",
    "目前只有调料或基础烹饪用品。请补充至少一种主要食材，例如鸡蛋、豆腐或蔬菜，再安排午餐。": "Add a main ingredient such as eggs, tofu or vegetables to your seasonings.",
    "以下食材名称暂时没有精确匹配：": "I could not match: ",
    "。请换一种具体名称，或明确说从库存列表中移除这些项；我不会自动忽略。": ". Please give a more specific name or tell me to remove it from your inventory.",
    "这是当前数量计划、每餐营养估算与采购克数。": "Here are your portions, nutrition estimates and grocery weights.",
    "还没有数量计划，请先提供库存数量、单位和午餐天数。": "Enter your inventory, units and number of lunches to start a portion plan.",
    "请补充库存克数或说明要修改哪一天。": "Enter your inventory weights or tell me which day to change.",
    "还没有完成数量计划。请先补齐库存、单位和重量口径，再换菜。": "Confirm your inventory, units and raw or dry weights before swapping.",
    "还有待确认的新条件，或这次同时修改了条件。请先完成重新计算，再单独指定换菜日期；原数量计划保留。": "Confirm the new settings first, then tell me which day to swap.",
    "暂不能换菜：": "Swap paused: ",
    "。原数量计划保留。": ". Your plan is saved.",
    "想替换数量计划中的第几天午餐？请指定已有的日期。": "Which planned lunch would you like to swap?",
    "数量规划暂不能满足：": "This portion plan does not support: ",
    "。原计划保留，请明确调整这些要求。": ". Tell me how you would like to adjust your request.",
    "想安排几天一人午餐？数量版当前支持1–3天": "How many lunches for one person (1–3)?",
    "这些数量是你已经有的库存吗？如果没有库存，可以说“没有库存，都需要购买”": "Are these ingredients on hand? If you need to buy everything, say so.",
    "请确认这些数量都按对应口径称量：": "Please confirm the raw or dry edible weights for: ",
    "；肉去皮去骨，蔬菜用可食部分，米面豆用干重。对吗": ". Use boneless, skinless meat, edible vegetables and dry grains, pasta or lentils.",
    "这些能量/营养目标是每餐还是全天？当前只计算午餐，不能把全天目标直接套到一餐": "Are your targets per lunch or per day? This planner uses per-lunch targets.",
    "能量目标请明确用kcal/千卡": "Specify energy in kcal",
    "营养目标请明确用g/克": "Specify macronutrients in grams",
    "，当前不猜测或自动换算目标单位": " so the target can be checked.",
    "已保留其他条件。": "Your other preferences are saved. ",
    "当前只支持一人份": "portions for one person only",
    "当前只计算午餐": "lunch only",
    "数量版尚未核验烹饪时间；请明确撤回时间上限，不能默默忽略": "Cooking times are unverified for portion plans. Please confirm whether to remove the time limit.",
    "你给的是想吃的克数而非已有库存；目前不支持指定食用某食材总克数，请明确改为库存信息或撤回这个食用量要求": "Portion planning uses weights you have on hand. Confirm your inventory or withdraw the requested consumption weight.",
    "每餐都满足你填写的目标。": "Every lunch meets your targets.",
    "没有设置营养目标，本次只做估算。": "Estimates only; no targets were set.",
    "当前条件下没有未用过的替代食谱，原计划保留。": "No unused recipe matches your preferences. Your plan is saved.",
    "当前10道原型食谱及允许份量范围内，符合所有条件的不同食谱不足；没有放宽目标或排除条件。": "Too few different recipes meet all your targets and exclusions.",
    " 原数量计划保留，未自动放宽条件。": " Your current plan is saved.",
    " 原数量计划保留，请更正这一项。": " Please correct this entry.",
    "”还不能对应唯一的标准食材，请说明具体类型，例如去皮去骨鸡胸肉、干糙米；不把熟饭当干米": "” needs a specific ingredient type, such as boneless skinless chicken breast or dry brown rice.",
    "请明确": "Please confirm the total weight of ",
    "现在总共多少、什么单位，暂不猜测新增量与原库存的关系": " and its unit.",
    "有多少？请给出数量和单位，如500克或0.5千克": ": enter the quantity and unit, e.g. 500 g or 0.5 kg.",
    "需要目录指定的生/干可食重量，不能把你给出的熟重直接换算；请提供对应重量或从库存中移除": ": enter a raw or dry edible weight, or remove it from inventory.",
    "鸡胸肉（生、去皮去骨）": "chicken breast raw",
    "鸡腿肉（生、去皮去骨）": "chicken thigh raw",
    "牛肉末（生，来源标称90%瘦肉）": "beef ground raw",
    "长粒糙米（干）": "brown rice dry",
    "长粒白米（干）": "white rice dry",
    "强化小麦意大利面（干）": "pasta dry",
    "西兰花（生）": "broccoli raw",
    "胡萝卜（生，可食部分）": "carrot raw",
    "葡萄型小番茄（生）": "tomato grape raw",
    "黄洋葱（生，可食部分）": "onion raw",
    "褐皮土豆（生、去皮）": "potato raw",
    "小扁豆（干）": "lentils dry",
    "蔬菜": "vegetables",
    "肉类": "meat",
    "海鲜": "seafood",
    "蛋白质食材": "protein foods",
    "鸡胸肉": "chicken breast",
    "鸡腿肉": "chicken thigh",
    "鸡肉": "chicken",
    "牛肉": "beef",
    "鸡蛋": "egg",
    "豆腐": "tofu",
    "西兰花": "broccoli",
    "番茄": "tomato",
    "菠菜": "spinach",
    "胡萝卜": "carrot",
    "土豆": "potato",
    "蘑菇": "mushroom"
}


def assistant_text(text):
    # Saved sessions store the original service reply. Localize it only for display.
    text = re.sub(r"已生成 (\d+)/(\d+) 天的一人午餐候选草案，购物清单已合并。",
                  r"Planned \1 of \2 lunches for one. Your shopping list is ready.", text)
    text = text.replace("这是按想吃的食材推荐；库存尚未确认，清单列出全部所需种类供你核对。",
                        " Check the ingredients against your inventory before shopping.")
    text = text.replace("这是按想吃的食材推荐，并保留了之前确认的库存种类。",
                        " These meals use your preferences and saved inventory.")
    text = re.sub(r"已替换第 (\d+) 天，其他餐次和原条件保持不变。", r"Swapped day \1 and updated your shopping list.", text)
    text = text.replace("本次候选中没有符合原条件的新菜，原菜单和购物清单保持不变。",
                        "No new meal matches your current preferences. Your plan is saved.")
    text = re.sub(r"已计算(\d+)天一人午餐：每餐原料克数、营养估算、库存预留、采购与剩余量已更新。", r"Your \1-day portion plan is ready. Nutrition and groceries are updated. ", text)
    text = re.sub(r"已换第(\d+)天；其他天菜品与份量不变，营养、采购克数与原库存分配已重算。", r"Swapped day \1. Nutrition and groceries are updated.", text)
    for original, english in CHAT_COPY.items():
        text = text.replace(original, english)
    return text.replace("、", ", ").replace("；", " ").replace("。", ". ").replace("？", "?").strip()


def render_chat(connection, aliases, name):
    messages = st.session_state["meal_state"]["messages"]
    if messages:
        st.subheader("Planning chat")
        with st.container(height=360, border=True, autoscroll=True):
            for message in messages:
                with st.chat_message(message["role"]):
                    st.write(assistant_text(message["text"]) if message["role"] == "assistant" else message["text"])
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



def render_meals(plan, connection, aliases, name):
    pending = st.session_state["meal_state"].get("pending") or {}
    blockers = pending.get("unsupported_constraints", [])
    if blockers:
        st.warning("Swaps paused. These requirements need review: " + ", ".join(assistant_text(b) for b in unsupported_labels(blockers)) + ". Your current plan is saved.")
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
            st.write(f"Recipe time: {time_label}")
            if minutes is not None and meal.get("instruction_time_floor", 0) > minutes:
                st.warning("A step takes longer than the listed total. Check the instructions for timing.")
            preference_mode = plan.get("planning_mode") == "preference"
            unconfirmed = inventory_unconfirmed(plan)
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
                getattr(st, attempt["kind"])(assistant_text(attempt["message"]))
            with st.expander("Ingredients & instructions"):
                st.write(f"Source recipe serves {meal['servings'] or 'an unspecified number'}. Quantities are unscaled.")
                st.write(("**Matches your preferences** " + ", ".join(meal.get("matched_preferred_ingredients", []))) if preference_mode
                         else "**On hand** " + ", ".join(meal["matched_ingredients"]))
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


# One navigation row replaces the separate "Planning mode" and "What would you like to do?"
# choices. The existing session keys stay the source of truth, so routes that queue
# next_workspace / next_planner_task keep working unchanged.
TOP_NAV = {
    "home": ("🏠 Home", "Plan my lunches"),
    "plan": ("🍱 Plan lunches", "Plan my lunches"),
    "ideas": ("🔍 Explore recipes", "Explore recipe ideas"),
    "quantified": ("⚖️ Portions & nutrition", "Portions & nutrition"),
    "prep": ("📅 Five-day prep", "Five-day meal prep"),
}
NAV_WORKSPACE = {"quantified": "份量与营养（试用）", "prep": "五天备餐"}


def _apply_top_nav():
    choice = st.session_state.get("top_nav")
    st.session_state.pop("nav_home", None)
    if choice == "home":
        # Home = the welcome screen: a fresh, empty planner conversation. The previous
        # conversation stays saved and can be reopened from the sidebar.
        from meal_agent.western_chat_ui import start
        st.session_state["planning_workspace"] = "对话规划"
        start()
        st.session_state["nav_home"] = True
    elif choice in ("plan", "ideas"):
        st.session_state["planning_workspace"] = "对话规划"
        st.session_state["planner_task"] = choice
    elif choice in NAV_WORKSPACE:
        st.session_state["planning_workspace"] = NAV_WORKSPACE[choice]


def render_top_nav(workspaces, initial):
    if st.session_state.get("planning_workspace") not in workspaces:
        st.session_state["planning_workspace"] = initial
    requested_task = st.session_state.pop("next_planner_task", None)
    if requested_task in ("plan", "ideas"):
        st.session_state["planner_task"] = requested_task
    if "planner_task" not in st.session_state:
        st.session_state["planner_task"] = "ideas" if st.query_params.get("view") == "ideas" else "plan"
    if "nav_started" not in st.session_state:
        # A fresh visit (no conversation in the URL) opens on the welcome screen, i.e. Home.
        st.session_state["nav_started"] = True
        if not st.query_params.get("session") and not st.query_params.get("mode"):
            st.session_state["nav_home"] = True
    workspace = st.session_state["planning_workspace"]
    current = next((k for k, v in NAV_WORKSPACE.items() if v == workspace), st.session_state["planner_task"])
    if current == "plan" and st.session_state.get("nav_home"):
        current = "home"  # stays highlighted until the first message, the example or another mode
    st.session_state["top_nav"] = current
    # Page header: a coloured banner with the page title and the mode buttons on one line.
    with st.container(key="mp_header"):
        heading, nav = st.columns([1, 2], vertical_alignment="top")
        heading.title(TOP_NAV[current][1], anchor=False)
        nav.segmented_control("Mode", list(TOP_NAV), format_func=lambda k: TOP_NAV[k][0], key="top_nav",
                             required=True, on_change=_apply_top_nav, label_visibility="collapsed", width="stretch")
    return workspace


def main():
    western_available =(ROOT / "data/verified/western_catalog.json").exists()
    st.set_page_config(page_title="MealPlan · Lunch planner" if western_available else "MealPlan · 午餐规划", page_icon="🥬", layout="wide", initial_sidebar_state="collapsed")
    st.markdown(CSS, unsafe_allow_html=True)  # Constant styling only; no user HTML.
    workspaces =["对话规划", "份量与营养（试用）"] + (["五天备餐"] if western_available else []) + ([] if western_available else ["查找食谱"])
    requested_workspace = st.session_state.pop('next_workspace', None)
    # Old recipe-search links and queued routes enter the same Meal planner.
    if western_available and (requested_workspace == '查找食谱' or st.query_params.get('mode') == 'recipes'):
        requested_workspace = '对话规划'
        st.session_state['next_planner_task'] = 'ideas'
    if requested_workspace in workspaces:
        st.session_state['planning_workspace'] = requested_workspace
    requested_mode = st.query_params.get('mode')
    initial = '查找食谱' if requested_mode == 'recipes' and not western_available else '五天备餐' if requested_mode == 'prep' and western_available else '份量与营养（试用）' if requested_mode == 'quantified' else '对话规划'
    if western_available:
        workspace = render_top_nav(workspaces, initial)
    else:
        st.title("MealPlan")
        workspace = st.radio("Planning mode", workspaces, index=None if "planning_workspace" in st.session_state else workspaces.index(initial),
            format_func=lambda value: {"对话规划": "Meal planner", "份量与营养（试用）": "Portions & nutrition (beta)", "五天备餐": "Five-day meal prep", "查找食谱": "Find recipes"}[value],
            horizontal=True, key="planning_workspace", label_visibility="collapsed")
    if workspace == "查找食谱":
        st.query_params['mode'] = 'recipes'
        from meal_agent.recipe_finder_ui import render_recipe_finder
        render_recipe_finder(ROOT)
        return
    if workspace == "五天备餐":
        st.query_params["mode"]="prep"
        from meal_agent.meal_prep_ui import render_meal_prep
        render_meal_prep(ROOT)
        return
    if workspace == "份量与营养（试用）":
        st.query_params["mode"] = "quantified"
        from meal_agent.quantified_ui import render_quantified_workspace
        render_quantified_workspace(ROOT)
        return
    if "mode" in st.query_params:
        del st.query_params["mode"]
    if western_available:
        from meal_agent.western_chat_ui import render_western_chat
        if render_western_chat(ROOT):
            return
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
        latest = state["messages"][-1] if state["messages"] else {}
        if notice and (notice[0] != "success" or notice[1] != latest.get("text")):
            getattr(st, notice[0])(assistant_text(notice[1]))
        change = st.session_state.get("last_change")
        if change:
            with st.expander(f"Changes to day {change['day']}", expanded=True):
                st.write(change["old_title"] + " → " + change["new_title"])
                if "purchase_delta_g" in change:
                    catalog=load_active_catalog(ROOT,state.get("quantity_plan"))
                    st.caption("Purchase changes: "+(", ".join(catalog["foods"][key]["label"]+" "+display_number(value)+" g" for key,value in change["purchase_delta_g"].items()) or "No change"))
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
                    st.warning("Please confirm: "+" ".join(assistant_text(q) for q in pending["questions"]))
                if state.get("quantity_plan"):
                    from meal_agent.quantified_ui import render_quantified_result
                    catalog=load_active_catalog(ROOT,state.get("quantity_plan"))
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

