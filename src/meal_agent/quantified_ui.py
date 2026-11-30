"""Explicit quantity inputs for the first computational milestone; no LLM."""
import json
import copy
import uuid
from pathlib import Path

import streamlit as st

from .quantified import (load_active_catalog, number, parse_inventory_lines, plan_quantified,
                         render_quantified, replace_quantified)
from .quantified_storage import load_quantified, save_quantified


def _transfer_to_chat(root,catalog,plan):
    from .conversation import new_state
    from .storage import save_session,session_path
    state=new_state()
    state.update(active_mode="quantified",quantity_plan=copy.deepcopy(plan),
                 quantity_plan_path=str(Path(root)/"data/processed/quantified-plans"/st.session_state["q_plan_id"]/"plan.json"),
                 quantity_plan_id=st.session_state["q_plan_id"])
    message = ("Your saved Western plan is loaded with its original stock, targets, protein filters and side. You can change quantities or days, or ask to swap a main dish."
               if catalog.get("language") == "en" else "已载入这份数量计划，原始库存与每餐目标已保留。可以说“鸡胸肉改成300克”“改成两天”或“第二天换一道菜”。")
    state["messages"]=[{"role":"assistant","text":message}]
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
    st.subheader("份量与营养 · 计算原型")
    st.caption("本区不调用模型。库存按指定生/干可食重量填写，与原对话区独立；不猜测个数、熟重或缺失单位。")
    if (root / "data/verified/western_catalog.json").exists():
        if st.button("Start a new Western recipe plan", key="q_start_western"):
            st.query_params.pop("qplan", None)
            for key in ["q_plan", "q_plan_id", "q_change", "q_notice"]:
                st.session_state.pop(key, None)
            st.rerun()
    st.info(f"当前 {len(catalog['recipes'])} 道项目自编原型食谱、{len(catalog['foods'])} 种来源关联食材。已检查数量格式与来源营养字段；未经过厨房实测或营养师审核。")
    with st.expander("支持的食材与重量口径", expanded=False):
        st.write("全部数量均为目录指定状态的可食部分克数。白米、糙米、意面、小扁豆填干重；鸡肉去皮去骨，土豆去皮。熟饭不能当作干米。")
        st.dataframe([{"可输入名称": food["aliases"][0], "具体类型": food["label"], "来源": f"FDC {food['fdc_id']}"}
                      for food in catalog["foods"].values()], hide_index=True, width="stretch")
    restored_id = st.query_params.get("qplan")
    if restored_id and st.session_state.get("q_plan_id") != restored_id:
        try:
            st.session_state["q_plan"] = load_quantified(root, restored_id, catalog)
            st.session_state["q_plan_id"] = restored_id
            request = st.session_state["q_plan"]["request"]
            st.session_state["q_inventory"] = "\n".join(f"{catalog['foods'][item['ingredient']]['aliases'][0]} {item['quantity']} g" for item in request["inventory"])
            st.session_state["q_days"] = request["days"]
            st.session_state["q_require_meat"] = request["require_meat"]
            st.session_state["q_excluded"] = request["excluded"]
            st.session_state["q_adjust"] = request["allow_portion_adjustment"]
            for widget, macro, bound in [("q_energy_min","energy_kcal","min"),("q_energy_max","energy_kcal","max"),("q_protein_min","protein_g","min")]:
                value = request["targets"].get(macro, {}).get(bound)
                st.session_state[widget] = float(value) if value is not None else None
        except (OSError, ValueError, KeyError, TypeError):
            st.warning("无法恢复这个数量计划，或营养数据版本已变化。请重新提交条件生成。")
    if st.button("填入演示库存", key="q_example"):
        st.session_state["q_inventory"] = "鸡胸肉 500 g\n糙米 300 g\n西兰花 500 g\n胡萝卜 300 g"
        st.session_state["q_notice"] = ("info", "已填入演示数据，请按实际库存修改；没有替你设定营养目标。")
    st.session_state.setdefault("q_days", 3)
    with st.form("q_request_form"):
        st.text_area("已有库存（每行一种，可留空表示全部需采购）", key="q_inventory",
                     placeholder="鸡胸肉 500 g\n糙米 0.3 kg\n西兰花 500 g")
        days = st.number_input("午餐天数", min_value=1, max_value=3, step=1, key="q_days")
        meat = st.checkbox("每餐都要有肉", key="q_require_meat")
        excluded = st.multiselect("排除具体食材（不等于完成过敏原安全核验）", options=list(catalog["foods"]),
                                  format_func=lambda key: catalog["foods"][key]["label"], key="q_excluded")
        st.write("可选：填写你已确认的每餐目标。全部留空时只显示营养估算，不检查目标。")
        a, b, c = st.columns(3)
        energy_min = a.number_input("能量下限 kcal", min_value=0.0, value=None, step=1.0, key="q_energy_min")
        energy_max = b.number_input("能量上限 kcal", min_value=0.0, value=None, step=1.0, key="q_energy_max")
        protein_min = c.number_input("蛋白质下限 g", min_value=0.0, value=None, step=1.0, key="q_protein_min")
        adjust = st.checkbox("允许基础份量在 0.75、1、1.25、1.5 倍中选择", key="q_adjust")
        st.caption("不自动为你设定减脂目标。营养为原料投入估算；没有加入油、额外酱料或调味料。若另加食材，本估算不包含它们。")
        submitted = st.form_submit_button("计算午餐与采购数量", type="primary")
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
            with st.spinner("正在计算候选份量、营养和采购缺口…"):
                plan = plan_quantified(catalog, request)
                if plan["status"] == "estimated":
                    _activate(root, catalog, plan)
                    message = "计划已保存；每餐均通过已填写目标检查。" if targets else "计划已保存；未设置营养目标，本次只显示营养估算。"
                    st.session_state["q_notice"] = ("success", message + "原料克数、库存和采购数量已汇总。")
                    st.session_state.pop("q_change", None)
                else:
                    st.session_state["q_notice"] = ("warning", plan["message"] + " 原有数量计划未改变。")
        except (ValueError, OSError, KeyError, TypeError) as exc:
            st.session_state["q_notice"] = ("error", str(exc) + " 原有数量计划未改变。")
    notice = st.session_state.get("q_notice")
    if notice:
        getattr(st, notice[0])(notice[1])
    plan = st.session_state.get("q_plan")
    if not plan:
        return
    if plan["catalog_sha256"] != catalog["catalog_sha256"]:
        st.warning("当前计划引用旧版营养数据，请重新计算后再换菜。")
        return
    change = st.session_state.get("q_change")
    if change:
        st.success(f"第 {change['day']} 天：{change['old_title']} → {change['new_title']}。其他天菜品与份量保持不变，营养汇总、库存分配和采购数量已重算。")
    st.button("用对话继续修改", key="q_to_chat", on_click=_transfer_to_chat, args=(root,catalog,plan))
    render_quantified_result(root,catalog,plan)


def render_quantified_result(root, catalog, plan, on_replace=None, key_prefix="q", replacement_paused=False, on_component=None):
    if catalog.get("language") == "en":
        from .western_ui import render_western_result
        render_western_result(root, catalog, plan, on_replace, key_prefix, replacement_paused, on_component)
        return
    st.subheader("每日份量与营养估算")
    for meal in plan["meals"]:
        with st.container(border=True):
            st.markdown(f"### 第 {meal['day']} 天 · {meal['title']}")
            st.caption(f"基础份量 × {meal['portion_factor']}；一人这一餐的原料需求。不是熟食重量。")
            metrics = st.columns(4)
            for column, key, label, suffix in zip(metrics, ["energy_kcal", "protein_g", "fat_g", "carbohydrate_g"],
                                                  ["能量估算", "蛋白质", "脂肪", "碳水"], ["kcal", "g", "g", "g"]):
                column.metric(label, f"{float(meal['nutrition'][key]):.1f} {suffix}")
            st.write("、".join(f"{catalog['foods'][key]['label']} {value} g" for key, value in meal["ingredients_g"].items()))
            if st.button("换这一天并重算数量", key=f"{key_prefix}_replace_{meal['day']}",disabled=replacement_paused,
                         help="请先在对话里补齐或更正待确认条件，再换菜。" if replacement_paused else "保留其他餐次与所有已确认条件，重新计算数量。"):
                try:
                    if on_replace is not None:
                        on_replace(meal["day"])
                        st.rerun()
                    result = replace_quantified(catalog, plan, meal["day"])
                    if result["status"] == "replaced":
                        _activate(root, catalog, result["plan"])
                        st.session_state["q_change"] = result["change"]
                        st.session_state["q_notice"] = ("success", "换菜完成，已保存新版本。")
                    else:
                        st.session_state["q_notice"] = ("warning", result["message"])
                    st.rerun()
                except (ValueError, OSError, KeyError, TypeError) as exc:
                    st.error(str(exc) + " 原计划保留。")
            attempt=st.session_state.get("last_action_feedback") if key_prefix=="chatq" else None
            if attempt and attempt["day"]==meal["day"]:
                getattr(st,attempt["kind"])(attempt["message"])
            with st.expander("做法与本餐库存分配"):
                for index, step in enumerate(meal["steps"], 1):
                    st.write(f"{index}. {step}")
                st.dataframe([{"食材": catalog["foods"][item["ingredient"]]["label"], "使用原库存g": item["from_stock_g"],
                               "本餐需补g": item["purchase_g"]} for item in meal["allocation"]], hide_index=True)
    st.subheader("整个计划：需求、采购与剩余")
    st.caption("先按日期分配原始库存，再计算缺口；这些是计划预留，不会真的修改你的库存。待补克数是可食部分，不含去皮去骨损耗或包装取整。")
    st.dataframe([{"食材": item["label"], "所需g": item["required_g"], "已有g": item["available_g"], "使用库存g": item["from_stock_g"],
                   "待补g": item["purchase_g"], "剩余g": item["remaining_g"]} for item in plan["ingredient_balance"]], hide_index=True, width="stretch")
    with st.expander("目标、原料营养汇总与数据来源"):
        st.write("每餐目标（由你输入）：", plan["request"]["targets"] or "未设置；显示估算，不表示营养均衡")
        st.write("所有午餐合计：", plan["total_nutrition"])
        st.caption("不是全天摄入目标；没有把早餐、晚餐或零食包含进来。能量优先用 USDA 2047（通用Atwater），旧条目回退1008；不混用2048。")
        used = sorted({key for meal in plan["meals"] for key in meal["ingredients_g"]})
        for key in used:
            food = catalog["foods"][key]
            st.markdown(f"[{food['label']} · FDC {food['fdc_id']}]({food['source_url']})")
            st.caption(food["source_description"] + "；每100g：" + str(food["per_100g"]))
        st.markdown(f"[USDA 数据说明]({catalog['source']['documentation']}) · [烹饪安全温度来源]({catalog['safety_source']})")
    left, right = st.columns(2)
    left.download_button("导出份量、营养与采购清单", render_quantified(plan, catalog), "mealplan-quantity.md",
                         mime="text/markdown", on_click="ignore")
    right.download_button("导出数量计划 JSON", json.dumps(plan, ensure_ascii=False, indent=2), "mealplan-quantity.json",
                          mime="application/json", on_click="ignore")
    st.caption("数量对话和表单使用同一计算工具；五天集中备餐、熟重/出成率与储存安排尚未实现。")
