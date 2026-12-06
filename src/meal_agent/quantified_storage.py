"""Versioned quantity-plan files, separate from legacy type-only sessions."""
from datetime import datetime
import json
import os
from pathlib import Path
import re
import tempfile

from .quantified import render_quantified, validate_plan


def save_quantified(root, plan, catalog):
    validate_plan(plan, catalog)
    from .planning_repository import archive_catalog
    archive_catalog(root,catalog)
    name = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    parent = Path(root) / "data/processed/quantified-plans"
    parent.mkdir(parents=True, exist_ok=True)
    destination = parent / name
    with tempfile.TemporaryDirectory(prefix=".quantity-plan-", dir=parent) as temporary:
        stage = Path(temporary)
        (stage / "plan.json").write_text(json.dumps(plan, ensure_ascii=False, indent=2, allow_nan=False), encoding="utf-8")
        (stage / "menu.md").write_text(render_quantified(plan, catalog), encoding="utf-8")
        os.rename(stage, destination)
    return name, destination


def load_quantified(root, name, catalog=None):
    if not re.fullmatch(r"\d{8}-\d{6}-\d{6}", str(name)):
        raise ValueError("数量计划编号无效。")
    plan = json.loads((Path(root) / "data/processed/quantified-plans" / name / "plan.json").read_text(encoding="utf-8"))
    if catalog is None:
        from .quantified import load_active_catalog
        catalog = load_active_catalog(root, plan)
    return validate_plan(plan, catalog)
