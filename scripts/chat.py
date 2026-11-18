#!/usr/bin/env python3
"""Terminal conversation: Gemini extracts intent; local code runs meal tools."""
import argparse
from datetime import datetime
import json
import os
from pathlib import Path
import re
import sqlite3
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from meal_agent.conversation import handle_intent, new_state
from meal_agent.intent import GeminiIntentParser, empty_intent
from meal_agent.planning import render_plan
from meal_agent.replacement import validate_saved_plan
from meal_agent.retrieval import check_index, load_aliases, open_index
from plan_meals import save_plan


def save_session(path, state):
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary = tempfile.mkstemp(prefix=".session-", dir=path.parent)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as stream:
            json.dump(state, stream, ensure_ascii=False, indent=2, allow_nan=False)
        os.replace(temporary, path)
    finally:
        Path(temporary).unlink(missing_ok=True)


def load_session(path, aliases):
    if not path.exists():
        return new_state()
    state = json.loads(path.read_text(encoding="utf-8"))
    if (not isinstance(state, dict) or state.get("schema_version") != "1.0"
            or not all(key in state for key in ["plan", "pending", "messages", "plan_path"])
            or not isinstance(state["messages"], list)
            or state["pending"] is not None and not isinstance(state["pending"], dict)):
        raise ValueError("会话文件格式不正确，请使用新的 --session 名称。")
    if state["plan"] is not None:
        validate_saved_plan(state["plan"], aliases)
    return state


def process_turn(text, state, parser, connection, aliases, session_path):
    if not text.strip() or len(text) > 4000:
        raise ValueError("请输入 1–4000 个字符的需求。")
    if text.strip() == "/show":
        intent, usage = empty_intent("show"), None
    else:
        intent, usage = parser.parse(text, state)
    outcome = handle_intent(connection, state, intent, aliases)
    next_state = outcome["state"]
    if outcome["plan_changed"]:
        destination = ROOT / "data/processed/plans" / (datetime.now().strftime("%Y%m%d-%H%M%S-%f") + "-chat")
        save_plan(next_state["plan"], destination)
        next_state["plan_path"] = str(destination / "meal-plan.json")
    next_state["messages"] = (state["messages"] + [
        {"role": "user", "text": text[:1500]},
        {"role": "assistant", "text": outcome["message"][:1500]},
    ])[-8:]
    save_session(session_path, next_state)
    print("\n助手：" + outcome["message"])
    if outcome["plan_changed"] or outcome["status"] == "shown":
        print(render_plan(next_state["plan"]))
        if next_state["plan_path"]:
            print("计划文件：" + next_state["plan_path"])
    if usage:
        print(f"本轮模型 token 用量：{usage['total_tokens']}", file=sys.stderr)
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
        connection = open_index(ROOT / "indexes/recipes.sqlite")
        check_index(connection, ROOT / "data/processed/foodcom/recipes_lunch.parquet", aliases)
        # Construct lazily: /show and /reset do not require credentials or a model call.
        class LazyParser:
            def parse(self, text, state):
                return GeminiIntentParser(ROOT).parse(text, state)
        model = LazyParser()
        print("MealPlan 对话测试：支持一人午餐草案、查询菜单和单日换菜。")
        print("普通文字会发送给 Google 模型理解；本地保留最近对话和菜单。每条文字最多调用一次模型。")
        print("/show 查看菜单（不调用模型）；/reset 清空当前会话；/quit 退出。")
        print(f"当前会话：{args.session}（再次使用同名会话会继续原进度）")
        while True:
            if args.message is not None:
                text = args.message
            else:
                try:
                    text = input("\n你：").strip()
                except EOFError:
                    break
            if text == "/quit":
                break
            try:
                if text == "/reset":
                    reset = new_state()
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
