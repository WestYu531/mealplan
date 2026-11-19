"""Conservative title rules and transparent soft menu preferences.

These are quality heuristics, not nutritional or main-meal certification.
Retrieval remains exact ingredient matching; this module ranks planning only.
"""
import re

from .data_prep import normalized_text
from .retrieval import canonical

POLICY_VERSION = "quality-1"
PANTRY_TYPES = frozenset({
    "water", "salt", "sea salt", "kosher salt", "table salt", "pepper", "black pepper",
    "ground black pepper", "white pepper", "oil", "olive oil", "extra virgin olive oil",
    "vegetable oil", "canola oil", "sesame oil", "cooking spray", "butter",
    "soy sauce", "light soy sauce", "reduced sodium soy sauce", "vinegar", "white vinegar",
    "apple cider vinegar", "sugar", "brown sugar", "honey", "mustard", "ketchup",
    "hot sauce", "cornstarch", "salt and pepper",
})
NON_MEAL_PATTERNS = [
    r"\bside dish(?:es)?\b", r"\bmarinade(?:\s+for\b|$)",
    r"\bdressing(?:\s+for\b|$)", r"\bflavou?red oil(?:\s+for\b|$)",
    r"\bseasoning (?:mix|blend)\b",
    r"^(?:(?:basic|simple|easy|homemade)\s+)?(?:barbecue|bbq|dipping|stir.?fry|pizza|pasta) sauce$",
]
FAMILIES = [
    ("fried_rice", r"\bfried (?:\w+\s+){0,2}rice\b"),
    ("stir_fry", r"\bstir[ -]?fr(?:y|ied)\b"),
    ("curry", r"\b(?:curry|curried)\b"),
    ("pasta_noodles", r"\b(?:pasta|noodles?|spaghetti|linguine|fettuccine|macaroni|penne|lasagna)\b"),
    ("sandwich_wrap", r"\b(?:sandwich|wraps?|toastie|quesadilla|burrito|tacos?|panini)\b"),
    ("soup_stew", r"\b(?:soup|stew|chili|chowder)\b"),
    ("casserole", r"\b(?:casserole|bake|gratin)\b"),
    ("salad", r"\bsalad\b"),
    ("skillet", r"\bskillet\b"),
    ("omelet", r"\b(?:omelette?|frittata)\b"),
    ("rice_bowl", r"\b(?:rice bowl|bowl)\b"),
    ("savory_pie", r"\b(?:pot pie|quiche|shepherd.s pie)\b"),
]
INGREDIENT_CUES = {
    "bread": r"\bbread\b", "bread crumbs": r"\b(?:bread\s*crumbs?|breadcrumbs?)\b",
    "cracker crumbs": r"\bcracker crumbs?\b", "biscuits": r"\bbiscuits?\b",
    "tortellini": r"\btortellini\b", "pasta": r"\b(?:pasta|spaghetti|penne|macaroni|linguine)\b",
    "noodles": r"\bnoodles?\b", "tortilla": r"\btortillas?\b",
    "onion": r"\bonions?\b", "lettuce": r"\blettuce\b", "rice": r"\brice\b",
    "flour": r"\bflour\b", "milk": r"\bmilk\b", "cheese": r"\b(?:cheese|parmesan|cheddar|mozzarella)\b",
    "beans": r"\bbeans?\b", "potato": r"\bpotato(?:es)?\b", "broth": r"\b(?:broth|stock)\b",
}


def substantive_types(ingredients):
    return set(ingredients) - PANTRY_TYPES


def recipe_types(record, aliases):
    return {canonical(x, aliases) for x in record["ingredient_names"] if normalized_text(x)}


def non_meal_reason(record):
    title = normalized_text(record["title"])
    # A main dish WITH a sauce is different from a standalone sauce recipe.
    for pattern in NON_MEAL_PATTERNS:
        if re.search(pattern, title):
            if "side dish" not in pattern and re.search(r"\b(?:with|in)\b", title):
                continue
            return "explicit_non_meal_title"
    return None


def dish_family(record):
    title = normalized_text(record["title"])
    return next((name for name, pattern in FAMILIES if re.search(pattern, title)), "unknown")


def possible_unlisted_ingredients(record):
    """Flag lexical cues only. Never treat these guesses as shopping ingredients."""
    listed = " ; ".join(normalized_text(x) for x in record["ingredient_names"])
    steps = [normalized_text(x) for x in record.get("instructions", [])]
    # Optional serving suggestions are not mandatory ingredients. This also
    # means some omissions go undetected; the audit is deliberately incomplete.
    cooking = " ".join(step for step in steps if not step.startswith(("serve", "ladle")))
    hints = []
    for label, pattern in INGREDIENT_CUES.items():
        if re.search(pattern, cooking) and not re.search(pattern, listed):
            if label == "bread" and re.search(INGREDIENT_CUES["bread crumbs"], cooking):
                continue
            hints.append(label)
    if re.search(r"\badd\b[^.]{0,40}\bsoup\b", cooking) and not re.search(r"\bsoup\b", listed):
        hints.append("soup")
    return hints


def instruction_time_floor(record):
    """Longest explicit cooking/wait duration; never sum parallel steps."""
    longest = 0.0
    for raw in record.get("instructions", []):
        step = normalized_text(raw)
        for match in re.finditer(r"\b(\d+(?:\.\d+)?)(?:\s*(?:-|to)\s*\d+(?:\.\d+)?)?\s*(minutes?|mins?|hours?|hrs?)\b", step):
            prefix = step[max(0, match.start()-65):match.start()]
            if not re.search(r"\b(?:cook|bake|simmer|heat|stand|marinate|cool|chill|refrigerate|fry|microwave|roast|boil|rest|stir|wait)\b", prefix):
                continue
            if re.search(r"\b(?:store|leftovers?)\b", prefix):
                continue
            duration = float(match.group(1)) * (60 if match.group(2).startswith(("hour", "hr")) else 1)
            longest = max(longest, duration)
    return longest


def exceeds_time_evidence(record, max_minutes):
    return max_minutes is not None and instruction_time_floor(record) > max_minutes


def preference_key(record, inventory, selected, aliases):
    available = set(inventory)
    types = recipe_types(record, aliases)
    meaningful = substantive_types(types)
    owned = substantive_types(available)
    covered, prior_missing = set(), set()
    max_similarity = 0.0
    for prior in selected:
        prior_types = recipe_types(prior, aliases)
        covered |= prior_types & owned
        prior_missing |= substantive_types(prior_types - available)
        prior_meaningful = substantive_types(prior_types)
        union = meaningful | prior_meaningful
        max_similarity = max(max_similarity, len(meaningful & prior_meaningful) / len(union) if union else 0)
    missing = substantive_types(types - available)
    family = dish_family(record)
    family_repeats = sum(family != "unknown" and dish_family(prior) == family for prior in selected)
    # Lower is better. Soft tradeoffs permit an extra owned ingredient to lose
    # to a much simpler shopping list or a less repetitive dish.
    score = (len(missing - prior_missing) + 0.25 * len(missing)
             - 1.25 * len(meaningful & owned) - len((meaningful & owned) - covered)
             + 3.0 * family_repeats + 2.0 * max_similarity)
    minutes = record["total_minutes"]
    # Prefer candidates without detected omissions, then titles with a known
    # dish form. Neither signal certifies ingredient completeness or nutrition.
    duration = instruction_time_floor(record)
    time_conflict = record["total_minutes"] is not None and duration > record["total_minutes"]
    return (bool(possible_unlisted_ingredients(record)) or time_conflict, family == "unknown",
            score, -len(types & owned), len(types - available),
            minutes if minutes is not None else float("inf"), record["recipe_id"])
