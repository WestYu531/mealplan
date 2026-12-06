"""Display-ready summaries of a quantity plan for the Streamlit pages.

The UI reads plan fields through these helpers only, so changes to the plan or
catalog format need updating here rather than in every rendering function.
"""
from decimal import Decimal
import re

from .quantified import display_number, number


def food_name(catalog, key):
    food = catalog.get("foods", {}).get(key)
    if food and food.get("aliases"):
        name=food["aliases"][0]
        name=re.sub(r'\s*\[\s*FDC\s*\d+\s*\]', '', name, flags=re.I)
        name=re.sub(r'\s*\([^)]*(?:USDA|Food Distribution Program)[^)]*\)', '', name, flags=re.I)
        name=re.sub(r'\s+', ' ', name).strip(' ,')
        names={'catsup':'Ketchup','cheese, cheddar':'Cheddar cheese'}
        return names.get(name.casefold(),name) or key.replace('_',' ')
    return key.replace("_", " ")


def meal_card(meal, catalog):
    """Title, rounded nutrition and per-ingredient stock/buy status for one lunch."""
    nutrition = meal.get("nutrition", {})
    allocation = {item["ingredient"]: item for item in meal.get("allocation", [])}
    ingredients = []
    for key in meal.get("ingredients_g", {}):
        item = allocation.get(key)
        if item is None:
            kind = "neutral"
        elif number(item["purchase_g"]) > 0:
            kind = "buy"
        elif number(item["from_stock_g"]) > 0:
            kind = "stock"
        else:
            kind = "neutral"
        ingredients.append({"name": food_name(catalog, key), "kind": kind})
    return {
        "day": meal["day"],
        "title": meal["title"],
        "energy_kcal": display_number(nutrition.get("energy_kcal", 0)),
        "protein_g": display_number(nutrition.get("protein_g", 0)),
        "carbohydrate_g": display_number(nutrition.get("carbohydrate_g", 0)),
        "fat_g": display_number(nutrition.get("fat_g", 0)),
        "portion_factor": display_number(meal["portion_factor"]) if meal.get("portion_factor") is not None else None,
        "ingredients": ingredients,
    }


def week_summary(plan):
    meals = plan.get("meals", [])
    if not meals:
        return {"lunches": 0, "avg_energy_kcal": "0.00", "avg_protein_g": "0.00"}
    count = Decimal(len(meals))
    energy = sum((number(m["nutrition"]["energy_kcal"]) for m in meals), Decimal(0)) / count
    protein = sum((number(m["nutrition"]["protein_g"]) for m in meals), Decimal(0)) / count
    return {"lunches": len(meals), "avg_energy_kcal": display_number(energy), "avg_protein_g": display_number(protein)}


def protein_rows(plan):
    """Per-day protein and the confirmed per-lunch minimum, if any."""
    rows = [{"day": f"Day {m['day']}", "protein": float(number(m["nutrition"]["protein_g"]))}
            for m in sorted(plan.get("meals", []), key=lambda m: m["day"])]
    minimum = plan.get("request", {}).get("targets", {}).get("protein_g", {}).get("min")
    return rows, (float(number(minimum)) if minimum is not None else None)


def shopping_items(plan, catalog):
    return [{"name": food_name(catalog, item["ingredient"]), "grams": display_number(item["purchase_g"])}
            for item in plan.get("shopping_list", [])]


def cooking_steps(plan):
    return [{"day": m["day"], "title": m["title"], "steps": list(m.get("steps", []))}
            for m in sorted(plan.get("meals", []), key=lambda m: m["day"])]
