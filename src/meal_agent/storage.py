"""Shared local persistence for the terminal and web interfaces."""
import json
import os
from pathlib import Path
import re
import tempfile

from .conversation import new_state
from .planning import render_plan
from .replacement import validate_saved_plan


def session_path(root, name):
    if not isinstance(name, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", name):
        raise ValueError("会话名称限 1–64 个英文字母、数字、下划线或短横线。")
    return Path(root) / "data/processed/sessions" / (name + ".json")


def save_session(path, state):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary = tempfile.mkstemp(prefix=".session-", dir=path.parent)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as stream:
            json.dump(state, stream, ensure_ascii=False, indent=2, allow_nan=False)
        os.replace(temporary, path)
    finally:
        Path(temporary).unlink(missing_ok=True)


def load_session(path, aliases):
    path = Path(path)
    if not path.exists():
        return new_state()
    state = json.loads(path.read_text(encoding="utf-8"))
    if (not isinstance(state, dict) or state.get("schema_version") != "1.0"
            or not all(key in state for key in ["plan", "pending", "messages", "plan_path"])
            or not isinstance(state["messages"], list)
            or any(not isinstance(item, dict) or item.get("role") not in ["user", "assistant"]
                   or not isinstance(item.get("text"), str) for item in state["messages"])
            or state["pending"] is not None and not isinstance(state["pending"], dict)):
        raise ValueError("会话文件格式不正确，请使用新的会话名称。")
    if state["plan"] is not None:
        validate_saved_plan(state["plan"], aliases)
    if state.get("active_mode","types") not in ["types","quantified"] or state.get("quantity_pending") is not None and not isinstance(state["quantity_pending"],dict):
        raise ValueError("数量会话状态不正确，请使用新会话名称。")
    if state.get("quantity_plan") is not None:
        from .quantified import load_catalog,validate_plan
        catalog=load_catalog(path.parents[3]/"data/verified/quantified_catalog.json")
        validate_plan(state["quantity_plan"],catalog)
    return state


def save_plan(plan, destination):
    """Publish both files together; never overwrite a previous plan directory."""
    destination = Path(destination)
    if destination.exists():
        raise FileExistsError(f"Output directory already exists: {destination}; choose a new directory")
    destination.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".meal-plan-", dir=destination.parent) as staging:
        stage = Path(staging)
        (stage / "meal-plan.json").write_text(json.dumps(plan, ensure_ascii=False, indent=2), encoding="utf-8")
        (stage / "meal-plan.md").write_text(render_plan(plan), encoding="utf-8")
        os.rename(stage, destination)
