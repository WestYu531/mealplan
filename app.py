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
from meal_agent.quantified import load_active_catalog

# The optional override lets UI tests use an isolated tiny dataset.
ROOT = Path(os.environ.get("MEALPLAN_PROJECT_ROOT", SOURCE_ROOT))

CSS = """
<style>
.block-container {max-width: 1600px; padding: 2rem 2.5rem 3rem;}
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
        with st.spinner("正在整理菜单与购物清单…" if direct_intent else "正在理解你的需求…"):
            outcome = execute_turn(text, before, LazyParser(), connection, aliases, ROOT,
                                   session_path(ROOT, name), direct_intent=direct_intent)
    except IntentResponseError as exc:
        feedback("warning", str(exc))
        return
    except (OSError, ValueError, sqlite3.Error) as exc:
        feedback("error", "本轮没有更新菜单：" + str(exc))
        return
    except Exception as exc:
        message = (f"本次本地操作未完成（{type(exc).__name__}），原菜单已保留。请重试。" if direct_intent else
                   f"模型暂时无法连接或处理失败（{type(exc).__name__}），原菜单已保留。请检查本机 Google 登录后重试。")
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
        message = f"第 {outcome['change']['day']} 天已换成：{outcome['change']['new_title']}。其他日期保持不变，清单已更新。"
    feedback(kind, message)
    st.session_state["last_change"] = outcome["change"]


def render_sidebar(name, aliases):
    with st.sidebar:
        st.markdown("### MealPlan")
        st.caption("从已有食材开始，安排接下来的午餐。")
        if st.button("新对话", width="stretch", key="new_session"):
            start_session("web-" + uuid.uuid4().hex[:12])
            st.rerun()
        with st.expander("继续已有对话"):
            with st.form("open_session"):
                entered = st.text_input("会话名称", placeholder="例如 web-123abc")
                if st.form_submit_button("打开会话"):
                    try:
                        path = session_path(ROOT, entered)
                        if not path.is_file():
                            raise ValueError("没有找到这个已保存的会话。")
                        load_session(path, aliases)
                        start_session(entered)
                        st.rerun()
                    except (OSError, ValueError) as exc:
                        st.error(str(exc))
        st.caption("当前会话")
        st.code(name, language=None)
        st.divider()
        st.markdown("**当前支持**")
        st.write("一人午餐\n\n种类规划 1–7 天 · 数量规划 1–3 天\n\n单日换菜 · 采购汇总 · 保存与导出")
        st.caption("菜单是候选草案，未核验营养与精确份量。普通文字会发送给 Google 模型并可能计费；换菜按钮、购物勾选和导出不调用模型。")


def render_chat(connection, aliases, name):
    st.subheader("一起安排午餐")
    st.caption("告诉我你有什么，或说说想怎么调整。")
    with st.container(height=430, border=True, autoscroll=True):
        messages = st.session_state["meal_state"]["messages"]
        if not messages:
            with st.chat_message("assistant"):
                st.write("你现在有哪些食材？想安排几天午餐？也可以先试用下面的示例。")
        for message in messages:
            with st.chat_message(message["role"]):
                st.write(message["text"])
    prompt = st.chat_input("例如：鸡胸肉、西兰花和鸡蛋，安排三天午餐", max_chars=4000, key="meal_chat")
    if prompt:
        run_action(prompt, connection, aliases, name)
        st.rerun()
    if st.button("试用三天午餐", key="try_example", width="stretch",
                 help="使用鸡胸肉、西兰花、鸡蛋，来源时间上限为 30 分钟；不调用模型。"):
        intent = empty_intent("plan")
        intent.update(ingredients=["chicken breast", "broccoli", "egg"], days=3, max_minutes=30,planning_mode="types")
        run_action("用鸡胸肉、西兰花、鸡蛋试做三天午餐，30分钟以内。", connection, aliases, name, intent)
        st.rerun()
    st.caption("示例按钮不调用模型。对话只显示最近几轮，菜单会随修改保留。")


def render_meals(plan, connection, aliases, name):
    st.subheader("每日菜单")
    st.caption("保留已有食材与时间条件，一次调整一天。")
    if plan is None:
        with st.container(border=True):
            st.markdown("### 你的午餐，从这里开始")
            st.write("在左侧说出已有食材和天数，菜单会出现在这里。")
            st.caption("比如：我有鸡胸肉、西兰花、鸡蛋，规划三天午餐，每天 30 分钟以内。")
        return
    pending = st.session_state["meal_state"].get("pending") or {}
    blockers = pending.get("unsupported_constraints", [])
    if blockers:
        st.warning("换菜已暂停：你之前提出“" + "、".join(unsupported_labels(blockers)) + "”，目前还不能可靠满足。原菜单没有变化。")
        st.caption("请在左侧对话里明确调整或撤回这些要求，再继续换菜；按钮不会自动忽略它们。")
    if plan["unfilled_days"]:
        st.warning("暂未安排：第 " + "、".join(map(str, plan["unfilled_days"])) + " 天。可增加食材或重新调整时间条件。")
    for meal in plan["meals"]:
        with st.container(border=True):
            st.caption(f"第 {meal['day']} 天 · 午餐")
            st.markdown("### " + meal["title"])
            minutes = meal["total_minutes"]
            st.caption(f"来源时间：{f'{minutes:g} 分钟' if minutes is not None else '未知'} · 来源份数：{meal['servings'] or '未知'}（尚未缩放）")
            if minutes is not None and meal.get("instruction_time_floor", 0) > minutes:
                st.warning("做法中标出的单个操作或等待时间超过来源总时间，请核对实际耗时。")
            preference_mode = plan.get("planning_mode") == "preference"
            unconfirmed = inventory_unconfirmed(plan)
            st.write(("**符合偏好的食材**　" + "、".join(meal.get("matched_preferred_ingredients", []))) if preference_mode
                     else "**已有食材**　" + "、".join(meal["matched_ingredients"]))
            st.caption(f"{meal['missing_type_count']} 类所需食材已列入右侧，库存待核对。" if unconfirmed
                       else f"还需补充 {meal['missing_type_count']} 类食材，已并入右侧清单。")
            if meal.get("possible_unlisted_ingredients"):
                st.warning("步骤中疑似另含：" + "、".join(meal["possible_unlisted_ingredients"])
                           + "。来源食材表未匹配到，尚未自动加入购物清单，请核对。")
            if st.button("换这一天", key=f"replace_{meal['day']}", width="stretch", disabled=bool(blockers),
                         help="请先在左侧处理菜单上方列出的未支持要求。" if blockers else "只替换这一天，并更新食材清单；不调用模型。"):
                intent = empty_intent("replace")
                intent["replace_day"] = meal["day"]
                run_action(f"替换第{meal['day']}天午餐，保留原来的条件。", connection, aliases, name, intent)
                st.rerun()
            attempt = st.session_state.get("last_action_feedback")
            if attempt and attempt["day"] == meal["day"]:
                getattr(st, attempt["kind"])(attempt["message"])
            with st.expander("查看食材与做法"):
                st.write("**全部食材**")
                st.write("、".join(meal["ingredient_names"]))
                st.write("**所需食材 · 库存待核对**" if unconfirmed else "**仍需补充**")
                st.write("、".join(meal["missing_ingredients"]) or "无（仅按食材名称）")
                st.write("**做法 · 来源原文**")
                for step, instruction in enumerate(meal["instructions"], 1):
                    st.write(f"{step}. {instruction}")
                url = urlparse(meal["source_url"])
                if url.scheme == "https" and url.hostname in ["food.com", "www.food.com"]:
                    st.link_button("查看原食谱", meal["source_url"])
                st.caption("来源地址按编号构造，未逐条核验；配料表可能漏项，来源时间可能漏算等待。")


def shopping_text(plan):
    heading = "所需食材核对清单（库存尚未确认，不代表全部都需购买）" if inventory_unconfirmed(plan) else "购物清单（仅食材种类，购买量待确认）"
    return heading + "\n\n" + "\n".join(
        f"- {item['ingredient']}（第 {'、'.join(map(str, item['needed_on_days']))} 天）"
        for item in plan["shopping_list"])


def render_shopping(plan, name):
    st.subheader("购物清单")
    st.caption("重复食材已合并，调料也会列在这里。")
    if plan is None:
        st.info("生成菜单后，这里会列出需要补充的食材。")
        return
    if inventory_unconfirmed(plan):
        st.info("库存尚未确认：以下列出全部所需种类，请核对哪些已经有，不代表全部都要购买。")
    if not plan["shopping_list"]:
        st.info("当前候选的食材表没有列出额外购买项；库存是否足量仍需确认。")
    state = st.session_state["meal_state"]
    prior = set(state.get("shopping_checked", []))
    checked = []
    with st.container(border=True, height=520):
        for item in plan["shopping_list"]:
            ingredient = item["ingredient"]
            key = checkbox_key(name, ingredient)
            if key not in st.session_state:
                st.session_state[key] = ingredient in prior
            label = ingredient + " · 第 " + "、".join(map(str, item["needed_on_days"])) + " 天"
            if st.checkbox(label, key=key):
                checked.append(ingredient)
    if set(checked) != prior:
        updated = copy.deepcopy(state)
        updated["shopping_checked"] = checked
        try:
            save_session(session_path(ROOT, name), updated)
            st.session_state["meal_state"] = updated
        except (OSError, ValueError):
            st.error("购物勾选暂未保存，请重试。菜单没有改变。")
    st.caption(f"已勾选 {len(checked)} / {len(plan['shopping_list'])} 类食材。购买量尚未计算。")
    st.download_button("导出购物清单", shopping_text(plan), "mealplan-shopping.txt",
                       mime="text/plain", key="download_shopping", width="stretch", on_click="ignore")
    st.download_button("导出完整菜单", render_plan(plan), "mealplan-menu.md",
                       mime="text/markdown", key="download_menu", width="stretch", on_click="ignore")


def main():
    western_available = (ROOT / "data/verified/western_catalog.json").exists()
    st.set_page_config(page_title="MealPlan · Lunch planner" if western_available else "MealPlan · 午餐规划", page_icon="🥬", layout="wide", initial_sidebar_state="collapsed")
    st.markdown(CSS, unsafe_allow_html=True)  # Constant styling only; no user HTML.
    st.markdown("**MEALPLAN / LUNCH PLANNER**" if western_available else "**MEALPLAN　/　午餐规划助手**")
    st.title("Plan your next few lunches." if western_available else "这几天的午餐，一起安排好。")
    st.caption("Use what you have, swap a main dish and keep your shopping quantities together." if western_available else "用好已有食材，随时换一道菜，把需要买的东西放进同一张清单。")
    workspace = st.radio("Planning workspace" if western_available else "规划方式", ["对话规划", "份量与营养（试用）", "五天备餐"] if western_available else ["对话规划", "份量与营养（试用）"],
                         index=2 if western_available and st.query_params.get("mode")=="prep" else 1 if st.query_params.get("mode") == "quantified" else 0,
                         format_func=(lambda x: {"对话规划":"Chat planner", "份量与营养（试用）":"Portions and nutrition", "五天备餐":"Five-day meal prep"}[x]) if western_available else (lambda x: x),
                         horizontal=True, key="planning_workspace")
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
        st.error("没有找到完整的食材配置，请从项目文件夹启动网页。")
        return
    name = st.query_params.get("session") or st.session_state.get("active_session") or "web-" + uuid.uuid4().hex[:12]
    try:
        path = session_path(ROOT, name)
    except ValueError as exc:
        st.error(str(exc))
        if st.button("开启新对话", key="recover_name"):
            start_session("web-" + uuid.uuid4().hex[:12])
            st.rerun()
        return
    st.query_params["session"] = name
    render_sidebar(name, aliases)
    if st.session_state.get("active_session") != name:
        try:
            state = load_session(path, aliases)
        except (OSError, ValueError) as exc:
            st.error("无法恢复这个会话：" + str(exc) + "。可在侧栏开启新对话。")
            return
        st.session_state["active_session"] = name
        st.session_state["meal_state"] = state
    try:
        connection = open_index(ROOT / "indexes/recipes.sqlite")
    except sqlite3.Error:
        if st.session_state["meal_state"].get("active_mode")=="quantified":
            connection=None
        else:
            st.error("还没有可用的食谱索引。请先按 README 完成数据下载、清洗和索引建立。")
            return
    try:
        try:
            if connection is not None:
                check_index(connection, ROOT / "data/processed/foodcom/recipes_lunch.parquet", aliases)
        except (OSError, ValueError, sqlite3.Error):
            st.error("食谱数据与索引不一致，请先重新建立索引，再回来规划。")
            return
        state = st.session_state["meal_state"]
        plan = state["plan"]
        notice = st.session_state.get("notice")
        if notice:
            getattr(st, notice[0])(notice[1])
        change = st.session_state.get("last_change")
        if change:
            with st.expander(f"本次修改：第 {change['day']} 天", expanded=True):
                st.write(change["old_title"] + " → " + change["new_title"])
                if "purchase_delta_g" in change:
                    catalog=load_active_catalog(ROOT,state.get("quantity_plan"))
                    st.caption("待补数量变化："+("、".join(catalog["foods"][key]["label"]+" "+value+" g" for key,value in change["purchase_delta_g"].items()) or "无变化"))
                else:
                    st.caption("购物新增：" + ("、".join(change["shopping_added"]) or "无") + "　|　购物移除：" + ("、".join(change["shopping_removed"]) or "无"))
        if state.get("active_mode")=="quantified":
            st.info("当前使用带数量的库存和每餐目标计算。修改只更新你明确提到的条件；生/干重量不清楚时先确认。")
            left,right=st.columns([1,2],gap="large")
            with left:
                render_chat(connection,aliases,name)
            with right:
                pending=state.get("quantity_pending")
                if pending and pending.get("questions"):
                    st.warning("待确认："+"；".join(pending["questions"]))
                if state.get("quantity_plan"):
                    from meal_agent.quantified_ui import render_quantified_result
                    catalog=load_active_catalog(ROOT,state.get("quantity_plan"))
                    def swap(day):
                        intent=empty_intent("replace")
                        intent.update(replace_day=day,planning_mode="quantified")
                        run_action(f"替换第{day}天午餐，保留原数量和目标。",connection,aliases,name,intent)
                    render_quantified_result(ROOT,catalog,state["quantity_plan"],on_replace=swap,key_prefix="chatq",
                                             replacement_paused=bool(pending and pending.get("action")!="replace"))
                else:
                    st.info("先补齐左侧问题，数量菜单、营养估算和采购克数会显示在这里。此前保存的菜单没有被覆盖。")
            return
        if plan:
            a, b, c, d = st.columns(4)
            a.metric("午餐安排", f"{plan['planned_days']} / {plan['requested_days']} 天")
            b.metric("规划对象", "1 人")
            preference_mode = plan.get("planning_mode") == "preference"
            c.metric("偏好食材" if preference_mode else "已有食材", f"{len(plan.get('preferred_ingredients', [])) if preference_mode else len(plan['inventory_ingredients'])} 类")
            d.metric("待核对" if inventory_unconfirmed(plan) else "还需补充", f"{len(plan['shopping_list'])} 类")
            st.caption("候选草案 · 食材与做法保留英文来源 · 原份数未缩放 · 未核验营养、忌口与实际用时")
            with st.expander("查看已确认的食材与时间条件"):
                st.write(("想吃的食材：" + "、".join(plan["preferred_ingredients"]) + ("；库存尚未确认" if inventory_unconfirmed(plan)
                           else "；已确认库存：" + "、".join(plan["inventory_ingredients"]))) if preference_mode
                         else "已有食材：" + "、".join(plan["inventory_ingredients"]))
                st.write(f"来源时间上限：{plan['max_minutes']:g} 分钟" if plan["max_minutes"] is not None else "未设置时间上限")
        st.divider()
        chat_column, menu_column, shopping_column = st.columns([1, 1.55, 1], gap="large")
        with chat_column:
            render_chat(connection, aliases, name)
        with menu_column:
            render_meals(plan, connection, aliases, name)
        with shopping_column:
            render_shopping(plan, name)
    finally:
        if connection is not None:
            connection.close()


if __name__ == "__main__":
    main()
