"""One explicit UI action, one optional model request, one persisted result."""
from datetime import datetime
from pathlib import Path
import copy

from .conversation import handle_intent
from .intent import empty_intent
from .storage import save_plan, save_session
from .quantified import load_catalog
from .quantified_storage import save_quantified
from .quantity_conversation import handle_quantity_intent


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
    quantity_mode = (intent["planning_mode"]=="quantified" or intent["quantity"] is not None
                     or state.get("active_mode")=="quantified" or state.get("quantity_pending") is not None)
    if intent["planning_mode"]=="types":
        quantity_mode=False
    if quantity_mode:
        catalog=load_catalog(Path(root)/"data/verified/quantified_catalog.json")
        outcome=handle_quantity_intent(state,intent,catalog)
    else:
        working=copy.deepcopy(state)
        if intent["planning_mode"]=="types":
            working["quantity_pending"]=None
        outcome = handle_intent(connection, working, intent, aliases)
        outcome["state"]["active_mode"]="types"
    next_state = outcome["state"]
    if outcome["plan_changed"]:
        if "shopping_checked" in next_state:
            remaining = {item["ingredient"] for item in next_state["plan"]["shopping_list"]}
            next_state["shopping_checked"] = [name for name in next_state["shopping_checked"] if name in remaining]
        destination = Path(root) / "data/processed/plans" / (datetime.now().strftime("%Y%m%d-%H%M%S-%f") + "-chat")
        save_plan(next_state["plan"], destination)
        next_state["plan_path"] = str(destination / "meal-plan.json")
    if outcome.get("quantity_changed"):
        identifier,destination=save_quantified(root,next_state["quantity_plan"],catalog)
        next_state["quantity_plan_id"]=identifier
        next_state["quantity_plan_path"]=str(destination/"plan.json")
    next_state["messages"] = (state["messages"] + [
        {"role": "user", "text": text[:1500]},
        {"role": "assistant", "text": outcome["message"][:1500]},
    ])[-8:]
    save_session(session_file, next_state)
    outcome["usage"] = usage
    return outcome
