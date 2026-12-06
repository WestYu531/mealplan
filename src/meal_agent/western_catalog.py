"""Adapt the checked English dataset to the live quantity planner schema."""
import copy

from .quantified import catalog_digest, validate_catalog, number, text_number, display_number, GRAM_FIELDS
from .recipe_dataset import calculate_nutrition, content_digest, QUOTA

ALIASES = {
    "chicken_breast": ["chicken breast", "鸡胸肉", "chicken_breast_raw"],
    "chicken_thigh": ["chicken thigh", "鸡腿肉", "chicken_thigh_raw"],
    "pork_tenderloin": ["pork tenderloin", "猪里脊"], "pork_ground": ["ground pork", "猪肉末"],
    "beef_sirloin": ["beef sirloin", "牛上腰脊肉"], "beef_ground": ["ground beef", "牛肉末"],
    "lamb_cubes": ["boneless lamb cubes", "羊肉块"], "lamb_ground": ["ground lamb", "羊肉末"],
    "duck_meat": ["skinless boneless duck meat", "去皮去骨鸭肉"],
    "salmon": ["farmed Atlantic salmon", "salmon", "养殖大西洋三文鱼"],
    "cod": ["Atlantic cod", "cod", "大西洋鳕鱼"], "shrimp": ["peeled raw shrimp", "shrimp", "生虾仁"],
    "broccoli": ["broccoli", "西兰花", "broccoli_raw"], "carrot": ["carrot", "carrots", "胡萝卜", "carrot_raw"],
    "tomato": ["tomato", "tomatoes", "番茄"], "onion": ["onion", "onions", "洋葱"],
    "green_pepper": ["green bell pepper", "绿甜椒"], "red_pepper": ["red bell pepper", "红甜椒"],
    "potato": ["peeled russet potato", "去皮褐皮土豆", "potato_raw"],
    "white_mushroom": ["white mushrooms", "白蘑菇"], "cabbage": ["cabbage", "卷心菜"],
    "celery": ["celery", "芹菜"], "egg": ["raw egg without shell", "去壳蛋液"],
    "garlic": ["garlic", "蒜"], "ginger": ["ginger", "姜"], "olive_oil": ["olive oil", "橄榄油"],
    "butter": ["unsalted butter", "无盐黄油"], "salt": ["salt", "食盐"], "sugar": ["sugar", "白砂糖"],
    "honey": ["honey", "蜂蜜"], "black_pepper": ["black pepper", "黑胡椒"],
    "paprika": ["paprika", "红甜椒粉"], "cumin": ["cumin seeds", "孜然籽"],
    "cayenne": ["cayenne pepper", "卡宴辣椒粉"], "cider_vinegar": ["cider vinegar", "苹果醋"],
    "balsamic_vinegar": ["balsamic vinegar", "意大利香醋"], "cornstarch": ["cornstarch", "玉米淀粉"],
    "lemon_juice": ["lemon juice", "柠檬汁"], "orange_juice": ["orange juice", "橙汁"],
    "thyme": ["dried thyme", "干百里香"], "rosemary": ["dried rosemary", "干迷迭香"],
    "oregano": ["dried oregano", "干牛至"], "parsley": ["fresh parsley", "鲜欧芹"], "basil": ["fresh basil", "鲜罗勒"],
    "mustard_powder": ["ground mustard seed", "芥末籽粉"], "parmesan": ["grated parmesan", "帕尔马干酪"],
    "breadcrumbs": ["plain dry breadcrumbs", "原味干面包屑"], "flour": ["all-purpose flour", "中筋面粉"],
    "milk": ["whole milk", "全脂牛奶"], "yogurt": ["plain whole-milk yogurt", "原味全脂酸奶"],
    "apple": ["apple with skin", "带皮苹果"], "green_beans": ["green beans", "四季豆"],
    "zucchini": ["zucchini", "西葫芦"], "eggplant": ["eggplant", "茄子"], "spinach": ["spinach", "菠菜"],
    "pasta": ["dry pasta", "dry spaghetti", "干意面"], "barley": ["dry pearl barley", "干珍珠大麦"],
}


def adapt_western_dataset(dataset):
    if (dataset.get("schema_version") != "mealplan-test-recipes-1" or dataset.get("language") != "en"
            or dataset.get("dataset_sha256") != content_digest(dataset) or dataset.get("quota") != QUOTA
            or len(dataset["recipes"]) != 40):
        raise ValueError("Western recipe dataset is incomplete or its checksum changed; rebuild it first.")
    foods = copy.deepcopy(dataset["foods"])
    for key, food in foods.items():
        food["aliases"] = ALIASES.get(key, [key.replace("_", " ")])
    recipes = []
    for original in dataset["recipes"]:
        expected = calculate_nutrition(original["ingredients_g"], foods)
        if expected != original["nutrition_per_base_serving"]:
            raise ValueError("Western dataset contains inconsistent recipe nutrition")
        recipes.append({"id": "western:" + original["id"], "title": original["title"],
                        "base_servings": original["base_servings"], "ingredients": copy.deepcopy(original["ingredients_g"]),
                        "steps": [s["text"] for s in original["steps"]], "group": original["group"],
                        "role": original["role"], "reference": copy.deepcopy(original["reference"]),
                        "declared_allergens": original["declared_allergens"][:],
                        "adaptation_notes": original["adaptation_notes"][:],
                        "process_water_g": original["process_water_g"], "safety": copy.deepcopy(original["safety"])})
    catalog = {"schema_version": "quantified-1", "catalog_family": "western_en_v1", "language": "en",
               "supports_dish_roles": True, "authorship": dataset["quantity_policy"],
               "review_status": dataset["review_status"], "calculation_basis": dataset["nutrition_basis"],
               "safety_source": "https://www.foodsafety.gov/food-safety-charts/safe-minimum-internal-temperatures",
               "source": {"dataset_id": dataset["dataset_id"], "dataset_sha256": dataset["dataset_sha256"],
                          "documentation": "https://fdc.nal.usda.gov/Foundation_Foods_Documentation/"},
               "recipe_license": {"id": dataset["recipe_content_license"], "url": dataset["recipe_license_url"]},
               "foods": foods, "recipes": recipes}
    catalog["catalog_sha256"] = catalog_digest(catalog)
    return validate_catalog(catalog)


def scale_english_steps(steps, multiplier):
    import re
    # Only explicitly labelled gram amounts scale. Oven/food temperatures,
    # numbered steps and safety endpoints must never be multiplied.
    return [re.sub(r"\b(\d+(?:\.\d+)?)\s+g\b", lambda m: text_number(number(m[1]) * multiplier) + " g", s) for s in steps]


def render_western_plan(plan, catalog):
    lines = ["# Western lunch plan", "", "Ingredient-input nutrition estimates, not cooked-meal measurements. These are project adaptations pending kitchen review.",
             ("Includes a protein main, a staple and vegetables under project component rules; not certification of a balanced diet." if plan["request"].get("complete_lunch") else "A main dish and optional vegetable side do not certify a complete or balanced lunch. Add an appropriate staple where needed."), ""]
    for meal in plan["meals"]:
        lines += [f"## Day {meal['day']}: {meal['title']}", "", f"Base dish portion x {display_number(meal['portion_factor'])}",
                  ", ".join(k + "=" + display_number(v) for k, v in meal["nutrition"].items()), ""]
        lines += [f"- {catalog['foods'][key]['label']}: {display_number(value)} g" for key, value in meal["ingredients_g"].items()]
        lines += [""] + [f"{i}. {s}" for i, s in enumerate(meal["steps"], 1)]
        if meal.get('component_presence'):
            traits=meal['component_presence']
            lines += ['', 'Component check: staple '+', '.join(traits['staple_food_ids'])+'; non-starchy vegetable inputs '+display_number(traits['vegetable_input_g'])+' g.']
        for component in meal.get("components", []):
            if component.get('ingredients_g'):
                lines += ['', component['role']+': '+component['title'],
                    'Inputs: '+', '.join(catalog['foods'][k]['aliases'][0]+' '+display_number(v)+' g' for k,v in component['ingredients_g'].items()),
                    'Component estimates: '+', '.join(k+'='+display_number(v) for k,v in component['nutrition'].items())]
            from .provenance import component_sources
            lines += ['',*component_sources(component)]
    lines += ["", "## Inventory and shopping (edible input grams)", "", "| Food | Required | Available | Reserved | Purchase | Remaining |", "|---|---:|---:|---:|---:|---:|"]
    lines += ["| " + " | ".join([r["label"], *[display_number(r[k]) for k in GRAM_FIELDS]]) + " |" for r in plan["ingredient_balance"]]
    if plan.get('inventory_feedback'):
        from .western_conversation import usage_reason
        lines += ['', '## Stock usage feedback', '']
        lines += ['- '+catalog['foods'][r['ingredient']]['aliases'][0]+': '+usage_reason(r)+
            ('; days '+', '.join(map(str,r['scheduled_days'])) if r['scheduled_days'] else '') for r in plan['inventory_feedback']]
    lines += ["", "## Food references", "", catalog["calculation_basis"]]
    for key in sorted({key for meal in plan["meals"] for key in meal["ingredients_g"]}):
        food = catalog["foods"][key]
        lines += [f"- [{food['label']} · FDC {food['fdc_id']}]({food['source_url']})"]
    lines += ["", "Food reference: " + catalog["source"]["documentation"], "Safety endpoints: " + catalog["safety_source"],
              "Recipe attribution and changes are recorded per component. Declared allergens are not cross-contact certification."]
    return "\n".join(lines)
