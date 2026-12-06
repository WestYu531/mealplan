"""English controls for the 40-dish Western catalog, using the shared planner."""
import html
import uuid
import json
import streamlit as st

from .quantified import display_number, display_row, parse_inventory_lines, plan_quantified, replace_quantified, render_quantified
from .quantified_storage import load_quantified
from .view_model import food_name, meal_card, shopping_items, week_summary
from .source_links import browsable_url


EXAMPLE_INVENTORY = "chicken breast 500 g\npasta 300 g\nbroccoli 500 g\nolive oil 100 g\ngarlic 50 g"
INVENTORY_COLUMNS = ("Ingredient", "Amount", "Unit")
AUTO = "auto"  # Explicit option: Streamlit shows a None selectbox value as "nothing selected".


def inventory_options(catalog):
    """Display name -> food id, one readable name per supported food."""
    options = {}
    for key, food in catalog["foods"].items():
        name = food_name(catalog, key)
        options[name if name not in options else food["label"]] = key
    return dict(sorted(options.items(), key=lambda item: item[0].casefold()))


def inventory_rows(entries, catalog):
    """Request inventory entries -> editable table rows (names, amounts, units)."""
    names = {key: name for name, key in inventory_options(catalog).items()}
    return [{"Ingredient": names[e["ingredient"]], "Amount": float(e["quantity"]), "Unit": e.get("unit", "g")} for e in entries]


def inventory_entries(rows, catalog):
    """Edited table rows -> request inventory entries. Fully blank rows are ignored."""
    options = inventory_options(catalog)
    entries = []
    for number, row in enumerate(rows, 1):
        name, amount, unit = (row.get(column) for column in INVENTORY_COLUMNS)
        blank = lambda value: value is None or value != value or str(value).strip() == ""  # value != value catches NaN
        if blank(name) and blank(amount):
            continue
        if blank(name) or name not in options:
            raise ValueError(f"Inventory row {number}: choose an ingredient from the list.")
        if blank(amount) or float(amount) <= 0:
            raise ValueError(f"Inventory row {number}: enter an amount above zero for {name}.")
        quantity = repr(float(amount))
        entries.append({"ingredient": options[name], "quantity": quantity[:-2] if quantity.endswith(".0") else quantity,
                        "unit": unit if unit in ("g", "kg") else "g"})
    return entries


def _blank_row():
    return {"Ingredient": None, "Amount": None, "Unit": "g"}


def set_inventory(rows, prefix="w"):
    """Replace an inventory list; new row ids give the inputs fresh widget keys."""
    st.session_state[f"{prefix}_inventory_rows"] = [{**row, "id": uuid.uuid4().hex[:8]} for row in (rows or [_blank_row()])]


def _add_inventory_row(prefix):
    st.session_state[f"{prefix}_inventory_rows"].append({**_blank_row(), "id": uuid.uuid4().hex[:8]})


def _remove_inventory_row(row_id, prefix):
    key = f"{prefix}_inventory_rows"
    st.session_state[key] = [r for r in st.session_state[key] if r["id"] != row_id]


def inventory_inputs(catalog, prefix="w"):
    """One line per ingredient: name, amount, unit and a delete button beside it. Returns the current rows."""
    if f"{prefix}_inventory_rows" not in st.session_state:
        set_inventory([], prefix)
    names = list(inventory_options(catalog))
    widths = [6, 2, 1.2, 0.6]
    header = st.columns(widths, vertical_alignment="bottom")
    for column, text in zip(header, ["Ingredient", "Amount", "Unit"]):
        column.markdown(f'<div class="mp-colhead">{text}</div>', unsafe_allow_html=True)
    rows = st.session_state[f"{prefix}_inventory_rows"]
    for row in rows:
        row.setdefault("id", uuid.uuid4().hex[:8])
        key = f"{prefix}_inv_" + row["id"]
        for suffix, field in [("name", "Ingredient"), ("amount", "Amount"), ("unit", "Unit")]:
            st.session_state.setdefault(f"{key}_{suffix}", row.get(field) if field != "Unit" else (row.get("Unit") or "g"))
        name, amount, unit, remove = st.columns(widths, vertical_alignment="center")
        row["Ingredient"] = name.selectbox("Ingredient", names, index=None, placeholder="Choose an ingredient", key=f"{key}_name",
                                           label_visibility="collapsed")
        row["Amount"] = amount.number_input("Amount", min_value=0.0, value=None, step=10.0, placeholder="e.g. 500", format="%g", key=f"{key}_amount",
                                            label_visibility="collapsed")
        row["Unit"] = unit.selectbox("Unit", ["g", "kg"], key=f"{key}_unit", label_visibility="collapsed")
        remove.button("", icon=":material/delete:", key=f"{key}_remove", help="Remove this ingredient",
                      on_click=_remove_inventory_row, args=(row["id"], prefix))
    if not rows:
        st.caption("No ingredients yet: everything will be bought.")
    st.button("Add ingredient", icon=":material/add:", key=f"{prefix}_inv_add", on_click=_add_inventory_row, args=(prefix,))
    return [{field: row[field] for field in INVENTORY_COLUMNS} for row in rows]


@st.dialog("Recipes and supported ingredients", width="large")
def _recipe_browser(catalog):
    if catalog.get("runtime_repository"):
        from .planning_repository import db_root
        from .planning_discovery import search
        query=st.text_input("Search the 100,000 indexed source recipes",key="w_source_browse_query")
        try:
            response=search(db_root(catalog),{"query":query,"lunch_only":False,"limit":20})
        except ValueError as exc:
            st.info(str(exc))
            return
        if response.get('result_status')=='limited_matches': st.info(response['message'])
        st.dataframe([{"Recipe":r["title"],"Group":r["category"],"Recipe basis":"Project adaptation" if r.get('quantity_basis')=='project_authored_formulation' else "Source recipe","Source":browsable_url(r["source_url"])} for r in response["results"]],hide_index=True,width="stretch",column_config={"Source":st.column_config.LinkColumn("Source",display_text="Open source")})
        st.caption("First 20 matches. Main eligibility and source estimates are separate from freezer or kitchen validation.")
        return
    groups = {g: sum(r.get("group") == g for r in catalog["recipes"]) for g in ["chicken", "pork", "beef", "lamb", "duck", "fish", "shrimp", "vegetable"]}
    st.caption(" · ".join(f"{g.title()}: {count}" for g, count in groups.items()))
    st.dataframe([{"Recipe": r["title"], "Type": "Vegetable side" if r["role"] == "vegetable_side" else "Main dish", "Protein": (r.get("group") or "").title()}
                  for r in catalog["recipes"]], hide_index=True, width="stretch")
    st.markdown("**Ingredients you can enter**")
    st.dataframe([{"Ingredient": f["aliases"][0], "Exact food reference": f["label"], "Weigh as": f["state"]} for f in catalog["foods"].values()],
                 hide_index=True, width="stretch")


def _section_label(column, text):
    column.markdown(f'<div class="mp-section">{html.escape(text)}</div>', unsafe_allow_html=True)


def render_western_workspace(root, catalog):
    from .quantified_ui import _activate, _transfer_to_chat
    title, browse = st.columns([4, 1], vertical_alignment="bottom")
    title.caption("Plan one person's lunches for 1–3 days from the ingredients you have weighed.")
    total=catalog.get("runtime_repository",{}).get("recipe_count",len(catalog["recipes"]))
    if catalog.get("runtime_repository"):st.caption(f"{total:,} indexed source recipes · project portions and input nutrition estimates · original citations retained")
    if browse.button(f"Browse recipes ({total})", key="w_browse", width="stretch"):
        _recipe_browser(catalog)
    identifier = st.query_params.get("qplan")
    if identifier and st.session_state.get("q_plan_id") != identifier:
        try:
            restored = load_quantified(root, identifier, catalog)
            request = restored["request"]
            st.session_state.update(q_plan=restored, q_plan_id=identifier,
                                    w_simple=request.get("prefer_simple",False), w_days=request["days"], w_meat=request["require_meat"], w_excluded=request["excluded"],
                                    w_adjust=request["allow_portion_adjustment"], w_groups=request.get("protein_groups", []), w_side=request.get("side_recipe_id") or AUTO, w_required=request.get("required_ingredients",[]), w_complete=request.get("complete_lunch",False), w_staple=request.get("staple_component_id") or AUTO)
            set_inventory(inventory_rows(request["inventory"], catalog))
            for widget, macro, bound in [("w_energy_min", "energy_kcal", "min"), ("w_energy_max", "energy_kcal", "max"), ("w_protein_min", "protein_g", "min")]:
                value = request["targets"].get(macro, {}).get(bound)
                st.session_state[widget] = float(value) if value is not None else None
        except (OSError, ValueError, KeyError, TypeError):
            st.warning("This plan could not be restored with its original data. Existing saved files are retained.")
    st.session_state.setdefault("w_days", 3)
    sides = [r for r in catalog["recipes"] if r["role"] == "vegetable_side"]
    side_titles = {r["id"]: r["title"] for r in sides}
    foods = list(catalog["foods"])
    food_label = lambda x: food_name(catalog, x)

    with st.container(key="w_card_have"):
        head, example = st.columns([4, 1], vertical_alignment="center")
        _section_label(head, "① What you have")
        if example.button("Fill example", key="w_example", width="stretch"):
            set_inventory(inventory_rows(parse_inventory_lines(EXAMPLE_INVENTORY, catalog), catalog))
        rows = inventory_inputs(catalog)
        st.caption("Leave empty to buy everything.", help="Weigh raw edible meat, fish and produce; dry pasta, rice and barley; oils and dairy as sold. "
                   "Cups, pieces, cooked weights and bone-in weights are not converted.")

    complete = False
    staple = None
    with st.container(key="w_card_prefs"):
        _section_label(st, "② Your preferences")
        lunches, likes, avoid = st.columns(3, gap="large")
        lunches.markdown("**Lunches**")
        days = lunches.number_input("Days", min_value=1, max_value=3, step=1, key="w_days")
        if "lunch_composition" in catalog:
            st.session_state.setdefault("w_complete", True)
            complete = lunches.checkbox("Main + staple + vegetables", key="w_complete",
                                        help="Add a staple and a vegetable side when the main dish lacks them.")
            staple_titles = {c["id"]: c["title"] for c in catalog["lunch_composition"]["staples"]}
            staple = lunches.selectbox("Staple", options=[AUTO, *staple_titles], format_func=lambda x: staple_titles.get(x, "Auto"), key="w_staple",
                                       disabled=not complete, help="Used only when the main dish has no staple of its own. "
                                       "Added staples and sides keep their base portions; only the main dish can scale.")
        side = lunches.selectbox("Vegetable side", options=[AUTO, *side_titles], format_func=lambda x: side_titles.get(x, "Auto" if complete else "None"),
                                 key="w_side", help="The same side is served with each main dish.")
        likes.markdown("**What you like**")
        groups = likes.multiselect("Meats", options=["chicken", "pork", "beef", "lamb", "duck", "fish", "shrimp"], key="w_groups",
                                   placeholder="Any", help="Main dishes come only from these protein groups. Leave empty for any.")
        meat = likes.checkbox("Meat, fish or shrimp every lunch", key="w_meat")
        simple = likes.checkbox("Prefer simpler recipes",key="w_simple",
            help="After existing stock and confirmed conditions: fewer quantified ingredients, then fewer/shorter written steps. This does not verify cooking time or difficulty.")
        required = likes.multiselect("Must use", options=foods, format_func=food_label, key="w_required", placeholder="None",
                                     help="Each of these appears in at least one lunch.")
        staple = None if staple in (None, AUTO) else staple
        side = None if side in (None, AUTO) else side
        avoid.markdown("**What you avoid**")
        excluded = avoid.multiselect("Exclude ingredients", options=foods, format_func=food_label, key="w_excluded", placeholder="None",
                                     help="Excluding an ingredient is not an allergy-safety check: product labels and cross-contact need separate checks.")

    with st.expander("Nutrition targets per lunch (optional)"):
        a, b, c = st.columns(3)
        minimum = a.number_input("Minimum energy (kcal)", min_value=0.0, value=None, step=1.0, key="w_energy_min")
        maximum = b.number_input("Maximum energy (kcal)", min_value=0.0, value=None, step=1.0, key="w_energy_max")
        protein = c.number_input("Minimum protein (g)", min_value=0.0, value=None, step=1.0, key="w_protein_min")
        adjust = st.checkbox("Allow 0.75, 1, 1.25 or 1.5 main-dish portions to meet targets", key="w_adjust")
        st.caption("Targets cover the whole lunch, including oils, sauces and added components. Leave blank to see estimates only.",
                   help="Fat and carbohydrate bounds or a protein maximum set earlier in chat are kept when you regenerate.")

    submitted = st.button("Generate plan", type="primary", key="w_generate")
    count_label=(f"{total:,} indexed source recipes with screened candidates for this request." if catalog.get("runtime_repository") else f"{len(catalog['recipes'])} project-adapted recipes, not yet kitchen-tested.")
    st.caption(count_label+" Nutrition is estimated from ingredient data and is "
               "not dietary advice. A complete lunch is a project rule, not a certification of nutritional adequacy.")
    if submitted:
        try:
            previous=st.session_state.get('q_plan')
            prior_targets=previous['request']['targets'] if previous and previous['catalog_sha256']==catalog['catalog_sha256'] else {}
            targets = {k:dict(v) for k,v in prior_targets.items() if k not in ['energy_kcal','protein_g']}
            if 'max' in prior_targets.get('protein_g',{}): targets['protein_g']={'max':prior_targets['protein_g']['max']}
            bounds = {k: str(v) for k, v in [("min", minimum), ("max", maximum)] if v is not None}
            if bounds:
                targets["energy_kcal"] = bounds
            if protein is not None:
                targets.setdefault("protein_g",{})["min"] = str(protein)
            request = {"days": int(days), "inventory": inventory_entries(rows, catalog),
                       "targets": targets, "require_meat": meat, "excluded": excluded,
                       "allow_portion_adjustment": adjust, "protein_groups": groups, "side_recipe_id": side,"required_ingredients":required}
            if simple or previous and 'prefer_simple' in previous['request']:
                request['prefer_simple']=simple
            if 'lunch_composition' in catalog:
                request['complete_lunch']=complete
                if complete: request['staple_component_id']=staple
            with st.spinner("Checking portions, whole-lunch nutrition and shopping quantities…"):
                plan = plan_quantified(catalog, request)
            if plan["status"] == "estimated":
                _activate(root, catalog, plan)
                st.session_state["w_notice"] = ("success", "Plan saved. Original stock was reserved once and shopping quantities were recalculated.")
                st.session_state.pop("q_change", None)
            else:
                st.session_state["w_notice"] = ("warning", plan["message"] + " The previous plan is retained.")
        except (OSError, ValueError, KeyError, TypeError) as exc:
            st.session_state["w_notice"] = ("error", str(exc) + " The previous plan is retained.")
    notice = st.session_state.get("w_notice")
    if notice:
        getattr(st, notice[0])(notice[1])
    plan = st.session_state.get("q_plan")
    if not plan:
        return
    if plan["catalog_sha256"] != catalog["catalog_sha256"]:
        st.warning("This displayed plan uses an older catalog. Generate a new Western plan to use the new recipes; the saved original is retained.")
        return
    change = st.session_state.get("q_change")
    if change:
        st.success(f"Day {change['day']}: {change['old_title']} → {change['new_title']}. Other main dishes and the selected side are retained; stock and purchases were recalculated.")
    st.button("Continue editing in chat", key="q_to_chat", on_click=_transfer_to_chat, args=(root, catalog, plan))
    render_western_result(root, catalog, plan)


def pills_html(items):
    """Small rounded tags. Each item is (text, kind) with kind in stock/buy/neutral."""
    spans = "".join(f'<span class="mp-pill mp-{kind}">{html.escape(text)}</span>' for text, kind in items)
    return f'<div class="mp-pills">{spans}</div>'


def emoji_label(catalog, key):
    """Food name with an emoji before each food word (see food_display.emoji_name)."""
    from .food_display import emoji_name
    food = catalog.get("foods", {}).get(key, {})
    return emoji_name(food_name(catalog, key), food.get("category") or food.get("group"))


_CHIP_ORDER = {"stock": 0, "buy": 1, "neutral": 2}
# One row of chips, estimated from text length (the chips are plain HTML, so the page cannot
# measure them). Kept conservative so the first row never wraps and "+N more" stays exact.
ROW_BUDGET_PX = 600
_CHIP_BASE_PX = 48   # padding, emoji and gap
_CHAR_PX = 8


def ingredient_chips_html(meal, card, catalog, row_budget=ROW_BUDGET_PX):
    """Day-card chips: emoji + full name, one row, then '+N more' on the next line.

    Ingredients you already have come first, then those to buy.
    """
    items = []
    for key, item in zip(meal.get("ingredients_g", {}), card["ingredients"]):
        items.append((emoji_label(catalog, key), item["kind"]))
    items.sort(key=lambda i: _CHIP_ORDER.get(i[1], 3))

    def chip(label, kind):
        return f'<span class="mp-pill mp-{kind}">{html.escape(label)}</span>'

    used, count = 0, 0
    for label, _ in items:
        width = _CHIP_BASE_PX + _CHAR_PX * (len(label) + label.count(" ") // 4)
        if count and used + width > row_budget:
            break
        used += width
        count += 1
    shown, hidden = items[:count], items[count:]
    out = '<div class="mp-pills">' + "".join(chip(*i) for i in shown) + "</div>"
    if hidden:
        out += (f'<details class="mp-more"><summary><span class="mp-more-open">+{len(hidden)} more</span>'
                '<span class="mp-more-close">Show less</span></summary><div class="mp-pills">'
                + "".join(chip(*i) for i in hidden) + "</div></details>")
    return out


def render_western_result(root, catalog, plan, on_replace=None, key_prefix="q", replacement_paused=False, on_component=None):
    lunch,shopping=st.tabs(['🍱 Lunches','🛒 Shopping list · '+str(len(plan['shopping_list']))])
    with lunch:
        render_western_meals(root,catalog,plan,on_replace,key_prefix,replacement_paused,on_component)
    with shopping:
        render_western_shopping(catalog,plan)


def render_western_meals(root, catalog, plan, on_replace=None, key_prefix="q", replacement_paused=False, on_component=None):
    from .quantified_ui import _activate
    summary = week_summary(plan)
    st.markdown(f'<div class="mp-week"><h3>📅 This week</h3><span>🍱 {summary["lunches"]} lunches · 🔥 avg {summary["avg_energy_kcal"]} kcal · '
                f'💪 {summary["avg_protein_g"]} g protein</span></div>', unsafe_allow_html=True)
    for meal in plan["meals"]:
        card = meal_card(meal, catalog)
        with st.container(key=f"{key_prefix}_meal_card_{meal['day']}"):
            head, action = st.columns([4, 1], vertical_alignment="top")
            head.markdown(f'<div class="mp-day">Day {card["day"]}</div><div class="mp-title">{html.escape(card["title"])}</div>'
                          f'<div class="mp-meta">{card["energy_kcal"]} kcal · P {card["protein_g"]} · C {card["carbohydrate_g"]} · '
                          f'F {card["fat_g"]} g · portion × {html.escape(str(card["portion_factor"]))}</div>', unsafe_allow_html=True)
            head.markdown(ingredient_chips_html(meal, card, catalog), unsafe_allow_html=True)
            if action.button("🔄 Swap main", key=f"{key_prefix}_replace_{meal['day']}", disabled=replacement_paused, width="stretch",
                             help="Replace this day's main dish and recalculate stock and shopping."):
                try:
                    if on_replace:
                        on_replace(meal["day"])
                        st.rerun()
                    outcome = replace_quantified(catalog, plan, meal["day"])
                    if outcome["status"] == "replaced":
                        _activate(root, catalog, outcome["plan"])
                        st.session_state["q_change"] = outcome["change"]
                        st.session_state["w_notice"] = ("success", "Main dish replaced; quantities saved.")
                    else:
                        st.session_state["w_notice"] = ("warning", outcome["message"])
                    st.rerun()
                except (OSError, ValueError, KeyError, TypeError) as exc:
                    st.error(str(exc))
            attempt = st.session_state.get("last_action_feedback") if key_prefix == "chatq" else None
            if attempt and attempt["day"] == meal["day"]:
                getattr(st, attempt["kind"])(attempt["message"])
            if plan['request'].get('complete_lunch'):
                with st.expander("🍝 Swap the staple or 🥦 vegetable side"):
                    render_component_swaps(root, catalog, plan, meal, key_prefix, replacement_paused, on_component)
            with st.expander("👩‍🍳 How to make it"):
                from .provenance import component_sources
                # Everyday view: one ingredient list, the steps, allergens and recipe links.
                st.write("**Ingredients** · " + " · ".join(f"{emoji_label(catalog, key)} {display_number(value)} g" for key, value in meal["ingredients_g"].items()))
                for i, step in enumerate(meal["steps"], 1):
                    st.write(f"{i}. {step}")
                st.caption("⚠️ Declared ingredient allergens: " + (", ".join(x.replace("_", " ") for x in meal.get("declared_allergens", [])) or "none listed; not an allergy certification"))
                for component in meal.get("components", []):
                    lines = component_sources(component)
                    if lines:
                        st.markdown("🔗 " + lines[0])
                    if component['role']=='staple_component':st.caption('Project-authored formulation; nutrient references are under Sources & details.')
                st.markdown(f"[🧯 Cooking safety reference]({catalog['safety_source']})")
                # Full provenance stays available, one switch away (expanders cannot nest).
                if st.toggle("🔬 Show sources & details", key=f"{key_prefix}_details_{meal['day']}"):
                    st.caption(f"Base dish portion × {display_number(meal['portion_factor'])}. Input weights, not cooked portion weights.")
                    if meal.get('component_presence'):
                        traits=meal['component_presence']
                        st.caption('Project component check: protein main · staple ('+', '.join(traits['staple_food_ids'])+') · vegetables '+display_number(traits['vegetable_input_g'])+' g input. Not a dietary adequacy certification.')
                        for component in meal['components']:
                            st.write(component['role'].replace('_',' ').title()+': '+component['title'])
                            st.caption(' · '.join(food_name(catalog, k)+' '+display_number(v)+' g' for k,v in component['ingredients_g'].items()))
                    for component in meal.get("components", []):
                        for line in component_sources(component)[1:]:st.markdown(line)
                        if component.get('source_normalization'):
                            source=component['source_normalization']
                            st.caption('Original source ingredients (before project portion scaling):')
                            st.write(source.get('original_ingredients',[]))
                            if source.get('runtime_reference_changes'):st.json(source['runtime_reference_changes'])
    if plan.get('inventory_feedback'):
        from .western_conversation import usage_reason
        with st.expander('🧺 Which of your ingredients were used?'):
            st.dataframe([{'Food':catalog['foods'][r['ingredient']]['aliases'][0],
                'Days':', '.join(map(str,r['scheduled_days'])) or 'none',
                'Eligible mains in searched candidates' if catalog.get('runtime_repository') else 'Eligible mains':r['eligible_main_count'],'Required':r['required_by_user'],
                'Explanation':usage_reason(r)} for r in plan['inventory_feedback']],hide_index=True,width='stretch')


def render_component_swaps(root, catalog, plan, meal, key_prefix, replacement_paused, on_component):
    from .quantified_ui import _activate
    for role,key,label in [('staple','staple_id','staple'),('vegetable_side','side_id','vegetable side')]:
        current=meal['component_selection'][key]
        if not current:
            st.caption('The '+label+' is contained in the main recipe; change the main to replace it.')
            continue
        components=(catalog['lunch_composition']['staples'] if role=='staple' else [r for r in catalog['recipes'] if r['role']=='vegetable_side'])
        titles={c['id']:c['title'] for c in components if c['id']!=current}
        choice=st.selectbox('Replace '+label+' on day '+str(meal['day']),options=[None,*titles],format_func=lambda x,t=titles:t.get(x,'Choose an alternative automatically'),key=f"{key_prefix}_{role}_choice_{meal['day']}",disabled=replacement_paused)
        if st.button('🔁 Swap '+label+' and recalculate',key=f"{key_prefix}_{role}_swap_{meal['day']}",disabled=replacement_paused):
            try:
                if on_component:
                    on_component(meal['day'],role,choice)
                    st.rerun()
                from .complete_lunch import replace_component
                outcome=replace_component(catalog,plan,meal['day'],role,choice)
                if outcome['status']=='replaced':
                    _activate(root,catalog,outcome['plan'])
                    st.session_state['q_change']=outcome['change']
                    st.session_state['w_notice']=('success','Component replaced; whole-lunch estimates and purchases recalculated.')
                else: st.session_state['w_notice']=('warning',outcome['message'])
                st.rerun()
            except (OSError,ValueError,KeyError,TypeError) as exc:
                st.error(str(exc))


def render_western_shopping(catalog,plan):
    st.markdown('<div class="mp-week"><h3>🛒 Shopping list</h3></div>', unsafe_allow_html=True)
    items = shopping_items(plan, catalog)
    if items:
        keys = [item["ingredient"] for item in plan.get("shopping_list", [])]
        st.markdown(pills_html([(f"{emoji_label(catalog, k)} {i['grams']} g", "buy") for k, i in zip(keys, items)]), unsafe_allow_html=True)
    else:
        st.caption("Nothing to buy: your stock covers every listed ingredient.")
    st.caption("Edible input grams; original stock is reserved once. Package sizes and bone/skin losses are not inferred.")
    with st.expander("📊 Full inventory balance"):
        st.dataframe([{"Food": food_name(catalog,r["ingredient"]), "Required g": r["required_g"], "Available g": r["available_g"], "Reserved g": r["from_stock_g"], "Buy g": r["purchase_g"], "Remaining g": r["remaining_g"]} for r in map(display_row, plan["ingredient_balance"])], hide_index=True, width="stretch")
    with st.expander("🔬 Food reference data and confirmed targets"):
        st.write("Per-lunch targets:", plan["request"]["targets"] or "None; estimates only")
        for key in sorted({k for m in plan["meals"] for k in m["ingredients_g"]}):
            f = catalog["foods"][key]
            st.markdown(f"[{f['label']} · FDC {f['fdc_id']}]({f['source_url']})")
        st.caption(catalog["calculation_basis"])
    left, right = st.columns(2)
    left.download_button("Download plan and shopping quantities", render_quantified(plan, catalog), "mealplan-western.md", mime="text/markdown", on_click="ignore")
    right.download_button("Download plan JSON", json.dumps(plan, ensure_ascii=False, indent=2), "mealplan-western.json", mime="application/json", on_click="ignore")
