#!/usr/bin/env python3
"""Terminal conversation: Gemini extracts intent; local code runs meal tools."""
import argparse
from pathlib import Path
import re
import sqlite3
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from meal_agent.conversation import new_state
from meal_agent.intent import GeminiIntentParser
from meal_agent.planning import render_plan
from meal_agent.retrieval import check_index, load_aliases, open_index
from meal_agent.service import execute_turn
from meal_agent.storage import load_session, save_session


def process_turn(text, state, parser, connection, aliases, session_path):
    outcome = execute_turn(text, state, parser, connection, aliases, ROOT, session_path)
    next_state = outcome["state"]
    print("\nAssistant: " + outcome["message"])
    if outcome["plan_changed"] or outcome.get("quantity_changed") or outcome["status"] == "shown":
        if next_state.get("active_mode")=="quantified" and next_state.get("quantity_plan"):
            from meal_agent.quantified import load_active_catalog,render_quantified
            print(render_quantified(next_state["quantity_plan"],load_active_catalog(ROOT,next_state["quantity_plan"])))
            print("计划文件："+next_state.get("quantity_plan_path",""))
        else:
            print(render_plan(next_state["plan"]))
            if next_state["plan_path"]:
                print("计划文件：" + next_state["plan_path"])
    if outcome["usage"]:
        print(f"本轮模型 token 用量：{outcome['usage']['total_tokens']}", file=sys.stderr)
    return next_state, outcome["status"]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--session", default="default", help="Local session name, e.g. my-test")
    parser.add_argument("--message", help="Send one message and exit; reuse session for follow-up")
    args = parser.parse_args()
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", args.session):
        parser.error("session 名称限 1–64 个英文字母、数字、下划线或短横线")
    session_path = ROOT / "data/processed/sessions" / (args.session + ".json")
    connection = None
    try:
        aliases = load_aliases(ROOT / "config/ingredient_aliases.json", ROOT / "config/retrieval_aliases.json")
        state = load_session(session_path, aliases)
        western=(ROOT/'data/verified/western_catalog.json').exists() and (not state.get('plan') or state.get('conversation_family')=='western_en_v2' or state.get('active_mode')=='quantified')
        if western:
            state.update(active_mode='quantified',conversation_family='western_en_v2',language='en')
        else:
            connection = open_index(ROOT / "indexes/recipes.sqlite")
            check_index(connection, ROOT / "data/processed/foodcom/recipes_lunch.parquet", aliases)
        # Construct lazily: /show and /reset do not require credentials or a model call.
        class LazyParser:
            def parse(self, text, state):
                return GeminiIntentParser(ROOT).parse(text, state)
        model = LazyParser()
        print("MealPlan Western chat: one person, 1–3 lunches, stock edits and day swaps." if western else "MealPlan legacy chat: ingredient types only.")
        print("Text uses Google. Each message makes at most one model request; conditions and plans are saved locally.")
        print("/show: view plan without a model call; /reset: new conversation; /quit: exit.")
        print(f"Conversation: {args.session}; reuse this name to resume.")
        while True:
            if args.message is not None:
                text = args.message
            else:
                try:
                    text = input("\nYou: ").strip()
                except EOFError:
                    break
            if text == "/quit":
                break
            try:
                if text == "/reset":
                    reset = new_state()
                    if western: reset.update(active_mode='quantified',conversation_family='western_en_v2',language='en')
                    save_session(session_path, reset)
                    state = reset
                    print("当前会话已清空，已保存的计划文件仍保留。")
                    status = "reset"
                else:
                    state, status = process_turn(text, state, model, connection, aliases, session_path)
            except (OSError, ValueError, sqlite3.Error) as exc:
                print("本轮未更新会话：" + str(exc), file=sys.stderr)
                if args.message is not None:
                    return 2
            except Exception as exc:
                # SDK exceptions can contain request internals; do not print them.
                print(f"本轮未更新会话：模型连接或处理失败（{type(exc).__name__}）。请检查 Google 登录与配置后重试。", file=sys.stderr)
                if args.message is not None:
                    return 2
            else:
                if args.message is not None:
                    return 3 if status == "no_alternative" else 0
    except ImportError:
        print("请先安装：python -m pip install -r requirements-chat.txt", file=sys.stderr)
        return 2
    except (OSError, ValueError, sqlite3.Error) as exc:
        print("无法开始对话：" + str(exc), file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        print("\n已退出，已保存的会话会保留。")
    finally:
        if connection is not None:
            connection.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
