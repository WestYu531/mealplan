"""Conservative recipe normalization. This module does not call an LLM.

Ingredient quantities are deliberately NOT zipped with ingredient names:
the downloaded Food.com source often has unequal lists and no quantity units.
"""
import hashlib
import html
import json
import math
import re
import unicodedata

SCHEMA_VERSION = "1.0"
NUTRIENTS = {
    "calories_kcal_source": "Calories",
    "protein_g_source": "ProteinContent",
    "fat_g_source": "FatContent",
    "carbohydrate_g_source": "CarbohydrateContent",
}
SOURCE_COLUMNS = [
    "RecipeId", "Name", "Description", "RecipeCategory", "Keywords",
    "RecipeIngredientParts", "RecipeIngredientQuantities", "RecipeInstructions",
    "RecipeServings", "RecipeYield", "CookTime", "PrepTime", "TotalTime",
    "Calories", "ProteinContent", "FatContent", "CarbohydrateContent",
]


def clean_text(value):
    if not isinstance(value, str):
        return ""
    return " ".join(unicodedata.normalize("NFKC", html.unescape(value)).split())


def normalized_text(value):
    return clean_text(value).casefold()


def normalize_ingredient(value, aliases):
    # Do not strip cooked/raw, frozen/fresh, sizes, or food-processing qualifiers.
    name = normalized_text(value)
    return aliases.get(name, name)


def clean_list(value):
    if not isinstance(value, (list, tuple)):
        return []
    return [text for item in value if (text := clean_text(item))]


def nonnegative_number(value):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return float(value) if math.isfinite(value) and value >= 0 else None


def positive_integer(value):
    number = nonnegative_number(value)
    if number is None or number <= 0 or not number.is_integer():
        return None
    return int(number)


def duration_minutes(value):
    """Parse day/hour/minute/second ISO durations; unknown is None, not zero."""
    text = clean_text(value).upper()
    match = re.fullmatch(
        r"P(?:(\d+(?:\.\d+)?)D)?(?:T(?:(\d+(?:\.\d+)?)H)?"
        r"(?:(\d+(?:\.\d+)?)M)?(?:(\d+(?:\.\d+)?)S)?)?", text
    )
    if not match or not any(match.groups()):
        return None
    day, hour, minute, second = (float(x or 0) for x in match.groups())
    return day * 1440 + hour * 60 + minute + second / 60


def fingerprint(record):
    # Include quantities, servings and source nutrition: these may distinguish
    # otherwise identical recipes. Ignore title/author/category-only differences.
    payload = {
        "ingredients": record["ingredient_names_normalized"],
        "quantities": record["ingredient_quantities_raw"],
        "instructions": [normalized_text(x) for x in record["instructions"]],
        "servings": record["servings"],
        "nutrition": [record[key] for key in NUTRIENTS],
    }
    return hashlib.sha256(json.dumps(payload, ensure_ascii=False, sort_keys=True).encode()).hexdigest()


def normalize_recipe(row, aliases, policy):
    """Return (record, rejection_reason). Flags describe quality, not safety."""
    identifier = positive_integer(row.get("RecipeId"))
    if identifier is None:
        return None, "invalid_recipe_id"
    title = clean_text(row.get("Name"))
    if not title:
        return None, "missing_title"
    category = clean_text(row.get("RecipeCategory"))
    if normalized_text(category) in policy["non_food_categories"]:
        return None, "non_food_category"
    ingredients = clean_list(row.get("RecipeIngredientParts"))
    if not ingredients:
        return None, "missing_ingredients"
    instructions = clean_list(row.get("RecipeInstructions"))
    if not instructions:
        return None, "missing_instructions"
    tags = clean_list(row.get("Keywords"))
    raw_quantities = row.get("RecipeIngredientQuantities")
    quantities = [clean_text(x) or None for x in raw_quantities] if isinstance(raw_quantities, (list, tuple)) else []
    names_normalized = [normalize_ingredient(x, aliases) for x in ingredients]
    servings = positive_integer(row.get("RecipeServings"))
    nutrition = {key: nonnegative_number(row.get(source)) for key, source in NUTRIENTS.items()}
    matched_labels = sorted({normalized_text(x) for x in [category, *tags]} & policy["excluded_lunch_labels"])
    flags = ["ingredient_list_not_manually_verified", "quantity_units_not_available", "nutrition_basis_not_verified"]
    if len(quantities) != len(ingredients):
        flags.append("quantity_ingredient_count_mismatch")
    if not quantities or any(x is None for x in quantities):
        flags.append("quantity_value_missing")
    if servings is None:
        flags.append("servings_missing")
    if any(value is None for value in nutrition.values()):
        flags.append("nutrition_incomplete")
    if nutrition["calories_kcal_source"] == 0:
        flags.append("zero_source_calories")
    if not category:
        flags.append("category_missing")
    if not tags:
        flags.append("tags_missing")
    if len(ingredients) != len(row.get("RecipeIngredientParts") or []):
        flags.append("empty_ingredient_entries_removed")
    total = duration_minutes(row.get("TotalTime"))
    if total is None:
        flags.append("total_time_missing_or_invalid")
    slug = re.sub(r"[^a-z0-9]+", "-", normalized_text(title)).strip("-") or "recipe"
    record = {
        "recipe_id": f"foodcom:{identifier}",
        "source_recipe_id": identifier,
        "source": "Food.com / irkaal Kaggle snapshot",
        "source_url": f"https://www.food.com/recipe/{slug}-{identifier}",
        "source_url_status": "constructed_from_id_not_checked",
        "title": title,
        "description": clean_text(row.get("Description")),
        "category": category,
        "tags": tags,
        "ingredient_names": ingredients,
        "ingredient_names_normalized": names_normalized,
        "ingredient_quantities_raw": quantities,
        "instructions": instructions,
        "servings": servings,
        "yield_text": clean_text(row.get("RecipeYield")),
        "prep_minutes": duration_minutes(row.get("PrepTime")),
        "cook_minutes": duration_minutes(row.get("CookTime")),
        "total_minutes": total,
        **nutrition,
        "nutrition_basis": "source_values_unverified_do_not_assume_per_serving",
        "lunch_candidate": not matched_labels,
        "lunch_exclusion_labels": matched_labels,
        "precise_calculation_ready": False,
        "quality_flags": flags,
        "search_text": "\n".join([title, category, "; ".join(tags), "; ".join(names_normalized), clean_text(row.get("Description"))]),
    }
    record["content_fingerprint"] = fingerprint(record)
    return record, None


def load_rules(aliases_path, policy_path):
    aliases = json.loads(aliases_path.read_text())
    aliases = {normalized_text(k): normalized_text(v) for k, v in aliases.items()}
    policy = json.loads(policy_path.read_text())
    for key in ["non_food_categories", "excluded_lunch_labels"]:
        policy[key] = {normalized_text(x) for x in policy[key]}
    return aliases, policy
