"""One explicit UI action, one optional model request, one persisted result."""
from datetime import datetime
from pathlib import Path

from .conversation import handle_intent
from .intent import empty_intent
from .storage import save_plan, save_session


def execute_turn(text, state, parser, connection, aliases, root, session_file, direct_intent=None):
    if not isinstance(text, str) or not text.strip() or len(text) > 4000:
        raise ValueError("请输入 1–4000 个字符的需求。")
    usage = None
    if direct_intent is not None:
        intent = direct_intent
    elif text.strip() == "/show":
        intent = empty_intent("show")
    else:
        intent, usage = parser.parse(text, state)
    outcome = handle_intent(connection, state, intent, aliases)
    next_state = outcome["state"]
    if outcome["plan_changed"]:
        if "shopping_checked" in next_state:
            remaining = {item["ingredient"] for item in next_state["plan"]["shopping_list"]}
            next_state["shopping_checked"] = [name for name in next_state["shopping_checked"] if name in remaining]
        destination = Path(root) / "data/processed/plans" / (datetime.now().strftime("%Y%m%d-%H%M%S-%f") + "-chat")
        save_plan(next_state["plan"], destination)
        next_state["plan_path"] = str(destination / "meal-plan.json")
    next_state["messages"] = (state["messages"] + [
        {"role": "user", "text": text[:1500]},
        {"role": "assistant", "text": outcome["message"][:1500]},
    ])[-8:]
    save_session(session_file, next_state)
    outcome["usage"] = usage
    return outcome
