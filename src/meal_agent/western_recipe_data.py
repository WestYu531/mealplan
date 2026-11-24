"""English presentation and validation for the separate Western fixture release."""


def english_steps_and_safety(recipe, foods, safety):
    safety = {k: v for k, v in safety.items() if k != "instruction"}
    group = recipe["group"]
    if group in ("chicken", "duck"):
        instruction = "Check the thickest part of the poultry with a food thermometer; it must reach at least 74 C."
    elif group == "fish":
        instruction = "Check the fish with a food thermometer; the centre must reach at least 63 C."
    elif group == "shrimp":
        instruction = "Cook the shrimp until the flesh is pearly or white and opaque throughout."
    elif group == "vegetable":
        instruction = "Wash produce under running water and use clean utensils. Cook the vegetables as specified, except for the clearly identified raw salads."
    else:
        instruction = "For these project test formulations, cook the meat to a conservative thermometer endpoint of at least 74 C. The separately recorded official minimum/rest fields are not a claim that 74 C is the official minimum for whole red-meat cuts."
    safety["instruction"] = instruction
    authored = recipe.get("instructions")
    if not isinstance(authored, list) or len(authored) < 3 or not all(isinstance(s, str) and s.strip() for s in authored):
        raise ValueError("English recipes need at least three explicit authored instructions")
    identifiers = list(recipe["ingredients_g"])
    steps = [{"text": "Weigh every ingredient listed below in its specified raw, dry or as-sold edible form. Use separate utensils for raw proteins and ready-to-eat foods. All gram amounts are project-authored test inputs.", "ingredient_ids": identifiers}]
    steps.extend({"text": s, "ingredient_ids": identifiers} for s in authored)
    steps.append({"text": instruction + " Include all listed oils and sauces in the input nutrition estimate. Process water is separate from shopping requirements and does not establish a cooked yield.", "ingredient_ids": identifiers})
    return steps, safety
