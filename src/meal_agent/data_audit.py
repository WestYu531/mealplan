"""Source-backed audit gates. No guessed quantities, densities or food mappings."""
from fractions import Fraction
from html.parser import HTMLParser
import json
import re

from .data_prep import clean_text, normalized_text
from .menu_quality import non_meal_reason, possible_unlisted_ingredients

VERSION = "source-audit-1"
AMOUNT = r"(?:\d+\s+\d+/\d+|\d+/\d+|\d+(?:\.\d+)?)"
UNITS = {
    "g": ("mass", "g"), "gram": ("mass", "g"), "grams": ("mass", "g"),
    "kg": ("mass", "kg"), "kilogram": ("mass", "kg"), "kilograms": ("mass", "kg"),
    "oz": ("mass", "oz"), "ounce": ("mass", "oz"), "ounces": ("mass", "oz"),
    "lb": ("mass", "lb"), "lbs": ("mass", "lb"), "pound": ("mass", "lb"), "pounds": ("mass", "lb"),
    "cup": ("volume", "cup"), "cups": ("volume", "cup"),
    "tablespoon": ("volume", "tbsp"), "tablespoons": ("volume", "tbsp"), "tbsp": ("volume", "tbsp"),
    "teaspoon": ("volume", "tsp"), "teaspoons": ("volume", "tsp"), "tsp": ("volume", "tsp"),
    "ml": ("volume", "ml"), "milliliter": ("volume", "ml"), "milliliters": ("volume", "ml"),
    "liter": ("volume", "l"), "liters": ("volume", "l"), "l": ("volume", "l"),
    "pint": ("volume", "pint"), "pints": ("volume", "pint"),
    "quart": ("volume", "quart"), "quarts": ("volume", "quart"),
    "gallon": ("volume", "gallon"), "gallons": ("volume", "gallon"),
}


class LinkedDataParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=False)
        self.active = False
        self.parts = []
        self.blocks = []

    def handle_starttag(self, tag, attrs):
        if tag.lower() == "script":
            self.active = dict(attrs).get("type", "").lower() == "application/ld+json"
            self.parts = []

    def handle_data(self, data):
        if self.active:
            self.parts.append(data)

    def handle_endtag(self, tag):
        if tag.lower() == "script" and self.active:
            self.blocks.append("".join(self.parts))
            self.active = False


def recipe_objects(page):
    parser = LinkedDataParser()
    parser.feed(page)

    def walk(value):
        if isinstance(value, list):
            for item in value:
                yield from walk(item)
        elif isinstance(value, dict):
            types = value.get("@type", [])
            if isinstance(types, str):
                types = [types]
            if "Recipe" in types:
                yield value
            # Only traverse graph containers, not review.itemReviewed recipes.
            for key in ("@graph", "mainEntity"):
                if key in value:
                    yield from walk(value[key])

    found = []
    for block in parser.blocks:
        try:
            found.extend(walk(json.loads(block)))
        except (ValueError, TypeError):
            continue
    return found


def amount_value(text):
    return sum((Fraction(x) for x in text.split()), Fraction(0))


def parse_ingredient(line):
    text = clean_text(line).replace("⁄", "/")
    result = {"source_text": text, "quantity": None, "unit": None,
              "kind": "unparsed", "grams": None}
    # NFKC turns ½ into 1/2; mixed unicode fractions can be ambiguous.
    if re.search(r"[¼½¾⅐⅑⅒⅓⅔⅕⅖⅗⅘⅙⅚⅛⅜⅝⅞]", line):
        result["kind"] = "unicode_fraction_needs_review"
        return result
    match = re.match(r"^(" + AMOUNT + r")(?![\d/.])\s*(.*)$", text)
    if not match:
        return result
    tail = match[2].strip()
    if re.match(r"^(?:[-–—]|to\b)", tail, re.I):
        result["kind"] = "range"
        return result
    try:
        number = amount_value(match[1])
    except (ValueError, ZeroDivisionError):
        return result
    if number <= 0:
        return result
    result["quantity"] = str(number)
    token = re.match(r"^([a-z]+)\b", tail, re.I)
    unit = UNITS.get(token[1].lower()) if token else None
    if unit:
        kind, name = unit
        result.update(kind=kind, unit=name)
        # A package expression, fluid ounce, alternatives or optional ingredients
        # need review even if an initial mass looks parseable.
        if re.search(r"\b(?:or|optional|fluid|plus)\b|to taste|as needed|for (?:serving|garnish)|[()]", tail, re.I):
            result["kind"] = "qualified_quantity_needs_review"
        elif kind == "mass":
            factor = {"g": Fraction(1), "kg": Fraction(1000),
                      "oz": Fraction("28.349523125"), "lb": Fraction("453.59237")}[name]
            result["grams"] = str(number * factor)
    else:
        result["kind"] = "count_or_package_needs_weight"
    return result


def exact_servings(value):
    values = value if isinstance(value, list) else [value]
    found = set()
    for item in values:
        for text in clean_text(str(item)).split(","):
            text = text.strip()
            # '3 cups, 6 servings' has an explicit serving count; a bare
            # '2 cups' or '1 loaf' does not. Ranges are never made exact.
            match = re.fullmatch(r"(\d+(?:\.\d+)?)\s*(?:servings?|serving\(s\)|portions?|people)?", text, re.I)
            if match and Fraction(match[1]) > 0:
                found.add(Fraction(match[1]))
            elif re.search(r"\b(?:serving|portion|people)", text, re.I):
                return None
    return str(next(iter(found))) if len(found) == 1 else None


def extract_source(page, record, final_url):
    recipes = recipe_objects(page)
    expected = str(record["source_recipe_id"])
    if not re.search(r"(?:-|/)" + re.escape(expected) + r"(?:[/?#]|$)", final_url):
        return {"status": "identity_mismatch"}
    # Exact normalized title match avoids selecting an unrelated Recipe node.
    matches = [r for r in recipes if normalized_text(r.get("name")) == normalized_text(record["title"])]
    if len(matches) != 1:
        return {"status": "title_or_recipe_node_needs_review", "recipe_nodes": len(recipes)}
    recipe = matches[0]
    ingredients = recipe.get("recipeIngredient")
    if not isinstance(ingredients, list) or not ingredients or not all(isinstance(x, str) and clean_text(x) for x in ingredients):
        return {"status": "ingredient_lines_missing"}
    parsed = [parse_ingredient(x) for x in ingredients]
    servings = exact_servings(recipe.get("recipeYield", ""))
    return {
        "status": "source_ingredient_lines_recovered",
        "source_title": clean_text(recipe.get("name")),
        "ingredient_lines": [clean_text(x) for x in ingredients],
        "parsed_ingredients": parsed,
        "yield_raw": recipe.get("recipeYield"), "exact_servings": servings,
        "nutrition_raw": recipe.get("nutrition"),
        "nutrition_basis": "unverified_do_not_assume_per_serving",
        "all_lines_explicit_mass": all(x["grams"] is not None for x in parsed),
        "ingredient_count_changed": len(ingredients) != len(record["ingredient_names"]),
        "source_steps_present": bool(recipe.get("recipeInstructions")),
        "human_review_status": "not_reviewed",
        "precise_calculation_ready": False,
    }


def audit_local(record):
    flags = list(record.get("quality_flags", []))
    if non_meal_reason(record):
        flags.append("explicit_non_meal_title")
    hints = possible_unlisted_ingredients(record)
    if hints:
        flags.append("possible_unlisted_ingredients")
    return {"flags": sorted(set(flags)), "omission_hints_not_facts": hints,
            "retrieval_gate": "exclude_explicit_non_meal" if "explicit_non_meal_title" in flags else "candidate_needs_review",
            "precise_calculation_ready": False}
