"""Traceable reference estimates, with hard gates before production promotion.

USDA household portion weights are estimates for a specified food/form. They
are never generic densities or measurements of the user's ingredients.
"""
from decimal import Decimal, localcontext
from fractions import Fraction
import re

from .data_audit import AMOUNT, UNITS, parse_ingredient
from .data_prep import clean_text

MACROS = {"energy_kcal": (1008, "kcal"), "protein_g": (1003, "g"),
          "fat_g": (1004, "g"), "carbohydrate_g": (1005, "g")}


def decimal_text(value):
    with localcontext() as context:
        context.prec = 32
        number = Decimal(value.numerator) / Decimal(value.denominator) if isinstance(value, Fraction) else Decimal(str(value))
        return format(number.quantize(Decimal("0.000001")).normalize(), "f")


def nutrient_profile(food):
    by_id = {x["nutrient"]["id"]: x for x in food.get("foodNutrients", [])}
    mapping = dict(MACROS)
    if 2047 in by_id:
        mapping["energy_kcal"] = (2047, "kcal")
    profile, refs, missing = {}, {}, []
    for name, (identifier, unit) in mapping.items():
        item = by_id.get(identifier)
        if item is None or item.get("amount") is None or item["nutrient"]["unitName"].lower() != unit:
            missing.append(name)
            continue
        value = Decimal(str(item["amount"]))
        if not value.is_finite() or value < 0:
            missing.append(name)
            continue
        profile[name] = str(item["amount"])
        refs[name] = {"nutrient_id": identifier, "unit": unit}
    return {"per_100g": profile, "nutrient_refs": refs, "missing_macros": missing}


def food_identity(line):
    text = clean_text(line).lower().replace("⁄", "/")
    match = re.match(r"^(" + AMOUNT + r")(?![\d/.])\s*(.*)$", text)
    rest = match[2] if match else text
    token = re.match(r"([a-z]+)\b\s*", rest)
    if token and token[1] in UNITS:
        rest = rest[token.end():]
    # Preserve original line for form/state review; only simplify food identity.
    base = rest.split(",", 1)[0]
    base = re.sub(r"\([^)]*\)", " ", base)
    base = re.sub(r"\b(?:small|medium|large|fresh|freshly|raw|finely|coarsely|thinly|firmly|packed|chopped|diced|sliced|minced|peeled|grated|cloves?|clove|leaves|leaf)\b", " ", base)
    return " ".join(base.split())


def build_aliases(rules, foods):
    aliases = {}
    for rule in rules:
        key = (rule["source"], rule["fdc_id"])
        if key not in foods or foods[key]["description"] != rule["expected_description"]:
            raise ValueError(f"Reference identity mismatch: {key}")
        for alias in rule["aliases"]:
            normalized = food_identity(alias)
            if normalized in aliases and aliases[normalized] != rule:
                raise ValueError(f"Ambiguous curated identity: {normalized}")
            aliases[normalized] = rule
    return aliases


def normalize_modifier(value):
    text = clean_text(value).lower()
    text = re.sub(r"\btablespoons?\b", "tbsp", text)
    text = re.sub(r"\bteaspoons?\b", "tsp", text)
    text = re.sub(r"\bcloves\b", "clove", text)
    return text.strip()


def matching_portions(line, unit, food):
    """Require matching household measure AND food preparation, never nearest."""
    lower = clean_text(line).lower()
    if unit == "count":
        if re.search(r"\bcloves?\b", lower):
            expected = "clove"
        else:
            sizes = [x for x in ["small", "medium", "large"] if re.search(r"\b" + x + r"\b", lower)]
            if len(sizes) != 1:
                return []
            expected = sizes[0]
    else:
        forms = []
        for name in ["chopped", "diced", "sliced", "minced", "ground", "packed", "whole", "leaves"]:
            if re.search(r"\b" + name + r"\b", lower):
                # The food's own identity can already specify the form, e.g.
                # cinnamon, ground has a portion labelled simply "tsp".
                if not re.search(r"\b" + name + r"\b", food["description"].lower()):
                    forms.append(name)
        expected = unit + (", " + ", ".join(forms) if forms else "")
    return [p for p in food.get("foodPortions", [])
            if normalize_modifier(p.get("modifier", "")) == expected
            and p.get("amount", p.get("value", 0)) > 0 and p.get("gramWeight", 0) > 0]


def standardize_line(line, aliases, foods):
    parsed = parse_ingredient(line)
    result = {"source_text": clean_text(line), "food_identity_key": food_identity(line),
              "status": "unresolved", "blockers": [], "grams_estimate": None,
              "per_100g": None, "nutrition_estimate": None,
              "conversion_evidence": None, "production_ready": False}
    rule = aliases.get(result["food_identity_key"])
    if rule is None:
        result["blockers"].append("food_identity_not_curated")
        return result
    food = foods[(rule["source"], rule["fdc_id"])]
    profile = nutrient_profile(food)
    result.update(fdc_id=rule["fdc_id"], reference_source=rule["source"],
                  reference_description=food["description"], reference_state=rule["state"],
                  reference_url=f"https://fdc.nal.usda.gov/food-details/{rule['fdc_id']}/nutrients",
                  per_100g=profile["per_100g"], nutrient_refs=profile["nutrient_refs"])
    if profile["missing_macros"]:
        result["blockers"].append("source_macros_missing")
    lower = clean_text(line).lower()
    # Do not reuse a raw food's profile for a cooked, canned or drained item.
    if re.search(r"\b(?:cooked|roasted|canned|drained|thawed|smoked)\b", lower):
        result["blockers"].append("food_state_needs_specific_mapping")
    if re.search(r"\bfrozen\b", lower) and rule["state"] != "frozen":
        result["blockers"].append("food_state_needs_specific_mapping")
    if rule["state"] == "dry" and re.search(r"\bfresh\b(?!\s+ground)|\braw\b", lower):
        result["blockers"].append("food_state_needs_specific_mapping")
    if re.search(r"\b(?:or|optional|plus)\b|to taste|as needed|for (?:serving|garnish)|[()]", lower):
        result["blockers"].append("alternative_optional_package_or_unbounded_amount")
    if parsed["kind"] in ["range", "unparsed", "unicode_fraction_needs_review", "qualified_quantity_needs_review"]:
        result["blockers"].append("quantity_needs_review")
    if result["blockers"]:
        return result
    amount = Fraction(parsed["quantity"]) if parsed["quantity"] else None
    quantity = None
    if parsed["grams"] is not None:
        quantity = Fraction(parsed["grams"])
        result["conversion_evidence"] = {"method": "explicit_mass", "source_unit": parsed["unit"],
                                         "source_quantity": parsed["quantity"],
                                         "mass_conversion": "1 lb = 453.59237 g; 1 oz = 28.349523125 g"}
    else:
        unit = parsed["unit"] if parsed["kind"] == "volume" else "count"
        portions = matching_portions(line, unit, food)
        ratios = {Fraction(str(p["gramWeight"])) / Fraction(str(p.get("amount", p.get("value")))) for p in portions}
        # Several portions may express the same weight (1 clove=3g and
        # 3 cloves=9g). Accept agreement; conflicting weights stay unresolved.
        if len(ratios) != 1 or amount is None:
            result["blockers"].append("matching_food_specific_portion_missing_or_ambiguous")
            return result
        portion = portions[0]
        quantity = amount * Fraction(str(portion["gramWeight"])) / Fraction(str(portion.get("amount", portion.get("value"))))
        result["conversion_evidence"] = {"method": "USDA_food_specific_reference_portion",
                                         "portion_id": portion["id"], "modifier": portion["modifier"],
                                         "consistent_portion_ids": [p["id"] for p in portions],
                                         "reference_amount": str(portion.get("amount", portion.get("value"))),
                                         "reference_grams": str(portion["gramWeight"]),
                                         "source_quantity": parsed["quantity"],
                                         "limitation": "USDA household measure estimate, not a measured ingredient weight; confirm recipe measure convention"}
    result["grams_estimate"] = decimal_text(quantity)
    result["nutrition_estimate"] = {name: decimal_text(quantity * Fraction(value) / 100)
                                      for name, value in profile["per_100g"].items()}
    result["status"] = "reference_estimate_available"
    # Every reference estimate remains subject to recipe completeness, edible
    # basis and human/kitchen review. It cannot be auto-promoted by this module.
    return result


NON_LUNCH = [r"\b(?:cake|muffins?|dessert|fudge|whipped cream|apple crisp|waffles?|dip|sauce|butter|marinade|seasoning blend|puree|mashed potatoes|coleslaw|slaw)\b",
             r"\b(?:salad dressing|garlic dip|carving|udon noodles|sauteed apples|grilled artichokes|beet salad)\b"]


def classify_role(title):
    if any(re.search(pattern, title.lower()) for pattern in NON_LUNCH):
        # A main dish WITH sauce/butter is not a standalone sauce/butter.
        if re.search(r"\b(?:with|in)\b", title.lower()) and re.search(r"\b(?:chicken|pork|beef|salmon|cod|ribs|shrimp)\b", title.lower()):
            return "meal_candidate_needs_review"
        return "component_or_non_lunch_needs_review"
    return "meal_candidate_needs_review"


def standardize_recipe(record, aliases, foods):
    source = record["source"]
    ingredients = [standardize_line(line, aliases, foods) for line in source["ingredient_lines"]]
    resolved = sum(x["status"] == "reference_estimate_available" for x in ingredients)
    result = {"recipe_id": record["recipe_id"], "title": record["title"],
              "source_url": source["final_url"], "source_checked_at_utc": source["checked_at_utc"],
              "source_page_sha256": source["page_sha256"],
              "servings": source.get("exact_servings"), "yield_raw": source.get("yield_raw"),
              "role": classify_role(record["title"]), "ingredients": ingredients,
              "resolved_ingredients": resolved, "total_ingredients": len(ingredients),
              "recipe_nutrition": None, "production_ready": False,
              "review_status": "agent_reference_checks_only; human_and_kitchen_review_pending",
              "recipe_blockers": ["recipe_completeness_and_edible_weight_basis_not_verified",
                                  "source_steps_not_rechecked_for_promotion"]}
    cues = {"lentil": r"\blentils?\b", "potato": r"\bpotato(?:es)?\b",
            "chicken": r"\bchicken\b", "shrimp": r"\b(?:shrimp|prawns?)\b",
            "salmon": r"\bsalmon\b", "lamb": r"\blamb\b", "tofu": r"\btofu\b"}
    ingredient_text = " ; ".join(source["ingredient_lines"]).lower()
    result["title_ingredient_review_hints"] = [name for name, pattern in cues.items()
                                               if re.search(pattern, record["title"].lower())
                                               and not re.search(pattern, ingredient_text)]
    if result["title_ingredient_review_hints"]:
        result["recipe_blockers"].append("title_ingredient_missing_from_source_list_needs_review")
    if not source.get("exact_servings"):
        result["recipe_blockers"].append("exact_servings_missing")
    if resolved < len(ingredients):
        result["recipe_blockers"].append("unresolved_ingredients_no_complete_nutrition")
    return result
