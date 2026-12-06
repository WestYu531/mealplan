"""Display-only helpers for ingredient chips: a short readable name and an emoji.

Nothing here changes stored plans, food identities or calculations. The full
reference name stays available (chip tooltip, recipe details).
"""
import re

# First match wins, so specific foods come before the general words they contain
# ("chicken broth" is a broth, "sweet potato" is not a potato, "eggplant" is not an egg).
_EMOJI_RULES = [
    (r"broth|stock|bouillon|\bsoup\b", "🥣"),
    (r"peanut butter|almond butter|nut butter", "🥜"),
    (r"chorizo|sausage|frankfurter|hot dog|salami|pepperoni|bratwurst", "🌭"),
    (r"bacon|\bham\b|prosciutto", "🥓"),
    (r"shrimp|prawn", "🦐"),
    (r"\bclams?\b|mussel|oyster|scallop|mollusk", "🦪"),
    (r"\bcrab|lobster|crustacean", "🦀"),
    (r"salmon|tuna|\bcod\b|tilapia|\bfish\b|trout|halibut|sardine|anchov|mackerel|pollock", "🐟"),
    (r"turkey", "🦃"),
    (r"\bduck\b", "🦆"),
    (r"chicken|poultry|\bhen\b", "🍗"),
    (r"\bpork\b|\bpig\b", "🐷"),
    (r"\bbeef\b|\bveal\b", "🐄"),
    (r"\blamb\b|mutton", "🐑"),
    (r"steak|venison|\bgame\b|\bmeat\b", "🥩"),
    (r"eggplant", "🍆"),
    (r"\beggs?\b", "🥚"),
    (r"cream of mushroom", "🍄"),
    (r"cheese|parmesan|cheddar|mozzarella|ricotta|feta", "🧀"),
    (r"butter|margarine", "🧈"),
    (r"\bmilk\b|\bcream\b|yogh?urt", "🥛"),
    (r"ketchup|catsup|salsa|mayonnaise|dressing|mustard|\bsauce\b|gravy", "🥫"),
    (r"vinegar", "🫙"),
    (r"\boils?\b|shortening|\blard\b", "🫒"),
    (r"\brice\b", "🍚"),
    (r"pasta|spaghetti|macaroni|noodle|lasagna|penne", "🍝"),
    (r"bread|\brolls?\b|\bbuns?\b|toast|bagel|tortilla|cracker|biscuit|muffin|pita", "🍞"),
    (r"flour|wheat|barley|\boats?\b|oatmeal|cornmeal|cereal|quinoa|couscous|bulgur|semolina", "🌾"),
    (r"sweet potato|\byam\b", "🍠"),
    (r"potato", "🥔"),
    (r"broccoli|cauliflower", "🥦"),
    (r"carrot", "🥕"),
    (r"onion|scallion|shallot|\bleeks?\b|chive", "🧅"),
    (r"garlic", "🧄"),
    (r"tomato", "🍅"),
    (r"black pepper|pepper, black|white pepper", "🧂"),
    (r"peppers?, sweet|sweet peppers?|bell peppers?|green peppers?|red peppers?", "🫑"),
    (r"chili|chile|jalape|cayenne|hot peppers?", "🌶️"),
    (r"mushroom", "🍄"),
    (r"\bpeas?\b|snow pea|snap pea", "🫛"),
    (r"\bbeans?\b|chickpea|garbanzo|lentil|legume|\bsoy", "🫘"),
    (r"\bcorn\b|maize", "🌽"),
    (r"cucumber|zucchini|squash|pickle", "🥒"),
    (r"lettuce|spinach|cabbage|kale|greens|chard|arugula|celery|asparagus|bok choy", "🥬"),
    (r"avocado", "🥑"),
    (r"lemon|\blime", "🍋"),
    (r"\bapples?\b", "🍎"),
    (r"banana", "🍌"),
    (r"orange|tangerine|mandarin", "🍊"),
    (r"grape|raisin", "🍇"),
    (r"pineapple", "🍍"),
    (r"berry|berries", "🍓"),
    (r"peach|apricot|nectarine", "🍑"),
    (r"coconut", "🥥"),
    (r"saffron|spice|cumin|paprika|cinnamon|oregano|basil|thyme|rosemary|parsley|cilantro|coriander|"
     r"\bherbs?\b|seasoning|anise|nutmeg|ginger|turmeric|curry|clove|dill|sage|bay leaf|vanilla", "🌿"),
    (r"\bsalt\b", "🧂"),
    (r"almond|peanut|walnut|pecan|cashew|pistachio|hazelnut|\bnuts?\b|\bseeds?\b|sesame", "🥜"),
    (r"sugar|honey|syrup|molasses|chocolate|cocoa|jam|jelly", "🍯"),
    (r"\bwine\b|\bbeer\b|sherry|brandy|rum\b", "🍷"),
    (r"\bwater\b", "💧"),
]
_EMOJI_RULES = [(re.compile(pattern), emoji) for pattern, emoji in _EMOJI_RULES]

# Fallback by the food's group (USDA category or the project's simpler group names).
_GROUP_EMOJI = {
    "vegetable": "🥬", "vegetables and vegetable products": "🥬",
    "fruit": "🍎", "fruits and fruit juices": "🍎",
    "legume": "🫘", "legumes and legume products": "🫘",
    "fish": "🐟", "finfish and shellfish products": "🐟",
    "chicken": "🍗", "poultry products": "🍗",
    "beef": "🥩", "beef products": "🥩", "pork": "🥩", "pork products": "🥩",
    "lamb": "🥩", "lamb, veal, and game products": "🥩",
    "sausages and luncheon meats": "🌭",
    "dairy": "🥛", "dairy and egg products": "🥛",
    "grain": "🌾", "cereal grains and pasta": "🌾", "breakfast cereals": "🥣",
    "baked products": "🍞",
    "soups, sauces, and gravies": "🥣", "condiment": "🥫",
    "fats and oils": "🫒",
    "spice": "🌿", "spices and herbs": "🌿", "aromatic": "🧄",
    "sweets": "🍬", "beverages": "🥤", "nut and seed products": "🥜", "snacks": "🍿",
}

# Leading USDA class words whose specific food is the next part ("Spices, saffron").
_TAKE_NEXT = {"spices", "mollusks", "crustaceans", "fish", "nuts", "seeds", "cereals", "snacks",
              "beverages", "seeds and nuts"}
# Class words kept after the specific part ("Beans, kidney" -> "kidney beans").
_APPEND_CLASS = {"cheese": "cheese", "beans": "beans", "oil": "oil", "sausage": "sausage", "bread": "bread",
                 "cracker": "crackers", "sauce": "sauce", "soup": "soup", "vinegar": "vinegar"}
_MEATS = {"pork", "beef", "lamb", "veal", "chicken", "turkey", "duck", "goose", "game meat"}
_MAX_CHARS = 28


def _clean(name):
    name = re.sub(r"\s*\[FDC \d+\]", "", name)
    return re.sub(r"\s*\([^)]*\)", "", name).strip()


def short_food_name(name):
    """A short chip label from a display name; already-short names are kept as they are."""
    name = _clean(name)
    parts = [p.strip() for p in name.split(",") if p.strip()]
    if not parts:
        return name
    if len(parts) == 1 and len(parts[0].split()) <= 4:
        short = parts[0]
    else:
        first = parts[0].lower()
        second = parts[1].lower() if len(parts) > 1 else ""
        if first in _TAKE_NEXT and second:
            short = second
        elif first == "sausage" and "chorizo" in name.lower():
            short = "chorizo"
        elif first in _APPEND_CLASS and second:
            word = _APPEND_CLASS[first]
            short = second if word in second or (word == "soup" and re.search(r"broth|stock|bouillon", second)) else second + " " + word
        elif first in _MEATS:
            short = first
        else:
            short = parts[0]
    short = short[0].lower() + short[1:] if short[:1].isupper() and not short.isupper() else short.lower() if short.isupper() else short
    if len(short) > _MAX_CHARS:
        short = short[:_MAX_CHARS].rsplit(" ", 1)[0] + "…"
    return short


def food_emoji(name, group=None):
    """An emoji for a food: matched by name first, then by its food group."""
    for text in (short_food_name(name).lower(), _clean(name).lower()):
        for pattern, emoji in _EMOJI_RULES:
            if pattern.search(text):
                return emoji
    return _GROUP_EMOJI.get((group or "").strip().lower(), "🍽️")


# Comma-separated parts that only describe the food (form, processing, additions) get no emoji.
_DESCRIPTOR = re.compile(r"^(without|no |low|reduced|unsalted|includes|canned|packed|cooked|prepared|frozen|"
                         r"dried|dry|drained|boiled|roasted|raw|fresh|ready-to-|made with|solids|liquids|meat only|lean|separable|"
                         r"mature seeds|immature seeds|skinless|boneless|with skin|without skin)", re.I)


def emoji_name(name, group=None):
    """Put an emoji before every food word in a name: 'Sausage, pork, chorizo, raw' ->
    '🌭 Sausage, 🐷 pork, 🌭 chorizo, raw'. The first part always gets one (food group fallback)."""
    parts = [p.strip() for p in _clean(name).split(",") if p.strip()]
    if not parts:
        return name
    out = []
    for i, part in enumerate(parts):
        emoji = None
        if i == 0 or not _DESCRIPTOR.match(part):
            text = part.lower()
            emoji = next((e for pattern, e in _EMOJI_RULES if pattern.search(text)), None)
        if i == 0 and emoji is None:
            emoji = food_emoji(name, group)
        out.append(f"{emoji} {part}" if emoji else part)
    return ", ".join(out)
