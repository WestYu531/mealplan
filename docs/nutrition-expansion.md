# Incremental nutrition-reference expansion

Run date: 2026-12-02 (America/Los_Angeles). This release adds evidence estimates, not production-qualified recipes.

## Results

| Check | Count |
|---|---:|
| recipes_processed | 342,806 |
| ingredient_lines | 2,877,759 |
| recipes_with_new_estimates | 146,258 |
| previous_all_major_reference_estimates | 865 |
| all_major_reference_estimates_after | 3,118 |
| newly_complete_major_reference_estimates | 2,253 |
| new_nutrient_mapped_lines | 209,146 |
| new_package_mass_lines | 19,648 |
| new_major_ingredient_lines | 209,075 |
| new_mass_lines | 54,808 |
| new_volume_lines | 134,690 |
| newly_complete_from_previous_single_missing_mapping | 1,071 |
| newly_complete_from_previous_multiple_missing_mappings | 1,182 |

There are now **3,118** batches with reference estimates for every current major/high-impact input, up from **865**. The increase of **2,253** consists of **1,071** recipes previously missing one distinct mapping and **1,182** previously missing multiple mappings. These are not 3,118 independently reviewed Western lunches.

New reference estimates cover 209,146 ingredient occurrences in 146,258 recipes. Ingredient occurrences and partly mapped recipes are never counted as complete recipes.

## Rules and source evidence

The 87 incremental rules use the same pinned USDA SR Legacy archive as the preceding stages. Each food has an exact FDC ID/description, portion ID where relevant, reference macros and recorded assumptions. Rules do not alter earlier source facts or estimates.

Project defaults include raw ground beef 85/15, lean ground beef 90/10, unspecified cooking oil using soybean oil, packed brown sugar, and regular salted stick margarine. These are labeled reference choices, not assertions about the source recipe. Explicit incompatible fat percentages, cooked states, drained contents, bone/skin forms and packing qualifiers are not discarded.

A food profile alone cannot convert a cup of meat into grams. Mass-only profiles therefore reject unsupported volume amounts. Whole chicken thighs/drumsticks with unspecified edible weight remain unresolved; only explicitly meat/boneless forms can use those direct-weight references.

Package-label ounces/grams are interpreted as nominal food contents only for rules explicitly flagged as as-sold foods (e.g. condensed soup, tomato paste, cream cheese). Their results remain weight estimates; no draining, container-mass or cooked-yield correction is inferred. A bare can or package without weight stays unresolved.

## Incremental standards

| Rule | Source food | Allowed household portions | Assumption |
|---|---|---|---|
| ground_beef_default_85_15 | [Beef, ground, 85% lean meat / 15% fat, raw (Includes foods for USDA's Food Distribution Program)](https://fdc.nal.usda.gov/food-details/171796/nutrients) | Direct source mass only | Unspecified raw ground beef uses 85% lean/15% fat reference. This is a project default, not observed source fat content. |
| ground_beef_90_10 | [Beef, ground, 90% lean meat / 10% fat, raw](https://fdc.nal.usda.gov/food-details/174030/nutrients) | Direct source mass only | Bare lean ground beef defaults to raw 90% lean/10% fat; exact other fat percentages must use their own reference. |
| ground_beef_95_5 | [Beef, ground, 95% lean meat / 5% fat, raw](https://fdc.nal.usda.gov/food-details/171790/nutrients) | Direct source mass only | Extra lean defaults to raw 95% lean/5% fat. |
| vinegar_default | [Vinegar, distilled](https://fdc.nal.usda.gov/food-details/172237/nutrients) | cup: 238 g (portion 90137); tablespoon: 149/10 g (portion 90136); teaspoon: 5 g (portion 90138) | Bare vinegar uses distilled vinegar reference; named wine/cider/balsamic vinegars are not substituted. |
| oil_default | [Oil, soybean, salad or cooking](https://fdc.nal.usda.gov/food-details/171411/nutrients) | cup: 218 g (portion 88662); tablespoon: 68/5 g (portion 88661); teaspoon: 9/2 g (portion 88663) | Unspecified cooking/vegetable/salad oil uses soybean oil reference; recorded project default, not an identified oil species. |
| canola_oil | [Oil, canola](https://fdc.nal.usda.gov/food-details/172336/nutrients) | cup: 218 g (portion 90375); tablespoon: 14 g (portion 90374); teaspoon: 9/2 g (portion 90376) | Food-specific USDA reference; explicit form qualifiers are retained. |
| sesame_oil | [Oil, sesame, salad or cooking](https://fdc.nal.usda.gov/food-details/171016/nutrients) | cup: 218 g (portion 87778); tablespoon: 68/5 g (portion 87777); teaspoon: 9/2 g (portion 87779) | Food-specific USDA reference; explicit form qualifiers are retained. |
| vinegar_redwine | [Vinegar, red wine](https://fdc.nal.usda.gov/food-details/172240/nutrients) | cup: 239 g (portion 90143); tablespoon: 149/10 g (portion 90142); teaspoon: 5 g (portion 90144) | Unspecified wine vinegar uses red wine vinegar reference. |
| vinegar_balsamic | [Vinegar, balsamic](https://fdc.nal.usda.gov/food-details/172241/nutrients) | cup: 255 g (portion 90146); tablespoon: 16 g (portion 90145); teaspoon: 53/10 g (portion 90147) | Food-specific USDA reference; explicit form qualifiers are retained. |
| brown_sugar_default_packed | [Sugars, brown](https://fdc.nal.usda.gov/food-details/168833/nutrients) | cup: 220 g (portion 83855); teaspoon: 23/5 g (portion 83857) | Unspecified brown sugar defaults to packed, not source-confirmed packing. Explicit unpacked uses original v1 rule. |
| margarine_default | [Margarine, regular, 80% fat, composite, stick, with salt, with added vitamin D](https://fdc.nal.usda.gov/food-details/171435/nutrients) | cup: 227 g (portion 88719); tablespoon: 14 g (portion 88718); teaspoon: 4 g (portion 88720) | Bare margarine defaults to regular 80% fat salted stick composite. Reduced-fat spreads need separate profiles. |
| green_beans_mass | [Beans, snap, green, raw](https://fdc.nal.usda.gov/food-details/169961/nutrients) | Direct source mass only | Raw trimmed edible green beans. Whole-bean cup density is not inferred. |
| green_beans_pieces | [Beans, snap, green, raw](https://fdc.nal.usda.gov/food-details/169961/nutrients) | cup: 100 g (portion 85758) | Food-specific USDA reference; explicit form qualifiers are retained. |
| green_beans_cooked | [Beans, snap, green, cooked, boiled, drained, without salt](https://fdc.nal.usda.gov/food-details/169141/nutrients) | cup: 125 g (portion 84317) | Boiled/drained without salt reference; not canned or raw. |
| mustard_yellow | [Mustard, prepared, yellow](https://fdc.nal.usda.gov/food-details/172234/nutrients) | cup: 249 g (portion 90131); teaspoon: 5 g (portion 90130) | Bare prepared mustard defaults to yellow mustard; Dijon remains unmapped, not equated to yellow mustard. |
| mustard_dry | [Spices, mustard seed, ground](https://fdc.nal.usda.gov/food-details/170929/nutrients) | tablespoon: 63/10 g (portion 87557); teaspoon: 2 g (portion 87556) | Food-specific USDA reference; explicit form qualifiers are retained. |
| baking_powder | [Leavening agents, baking powder, double-acting, sodium aluminum sulfate](https://fdc.nal.usda.gov/food-details/172803/nutrients) | teaspoon: 23/5 g (portion 91437) | Unspecified baking powder defaults to double-acting sodium aluminum sulfate reference. |
| ketchup | [Catsup](https://fdc.nal.usda.gov/food-details/168556/nutrients) | cup: 240 g (portion 83303); tablespoon: 17 g (portion 83301) | Food-specific USDA reference; explicit form qualifiers are retained. |
| heavy_cream | [Cream, fluid, heavy whipping](https://fdc.nal.usda.gov/food-details/170859/nutrients) | cup: 238 g (portion 87433); tablespoon: 15 g (portion 87434); fluid_ounce: 149/5 g (portion 87435) | Fluid heavy whipping cream reference, not whipped volume. |
| cream_cheese | [Cheese, cream](https://fdc.nal.usda.gov/food-details/173418/nutrients) | cup: 232 g (portion 92482); tablespoon: 29/2 g (portion 92481) | Food-specific USDA reference; explicit form qualifiers are retained. |
| cottage_cheese | [Cheese, cottage, creamed, large or small curd](https://fdc.nal.usda.gov/food-details/172179/nutrients) | cup: 225 g (portion 90036) | Bare cottage cheese uses creamed small-curd unpacked cup reference. |
| tomato_paste | [Tomato products, canned, paste, without salt added (Includes foods for USDA's Food Distribution Program)](https://fdc.nal.usda.gov/food-details/170459/nutrients) | cup: 262 g (portion 86697); tablespoon: 16 g (portion 86698) | No-salt-added tomato paste reference; source brand/sodium may differ. |
| tomato_sauce | [Tomato products, canned, sauce](https://fdc.nal.usda.gov/food-details/170054/nutrients) | cup: 245 g (portion 85971) | Plain canned tomato sauce reference, not pasta sauce or ketchup. |
| mushroom_soup_condensed | [Soup, cream of mushroom, canned, condensed](https://fdc.nal.usda.gov/food-details/171155/nutrients) | cup: 252 g (portion 88082) | Bare cream of mushroom soup defaults to canned condensed soup, not diluted ready-to-serve soup. |
| chicken_soup_condensed | [Soup, cream of chicken, canned, condensed](https://fdc.nal.usda.gov/food-details/171146/nutrients) | cup: 252 g (portion 88064) | Bare cream of chicken soup defaults to canned condensed soup, not diluted ready-to-serve soup. |
| tomato_soup_condensed | [Soup, tomato, canned, condensed](https://fdc.nal.usda.gov/food-details/172882/nutrients) | cup: 148 g (portion 91628) | Food-specific USDA reference; explicit form qualifiers are retained. |
| pecans_chopped | [Nuts, pecans](https://fdc.nal.usda.gov/food-details/170182/nutrients) | cup: 109 g (portion 86188) | Food-specific USDA reference; explicit form qualifiers are retained. |
| pecans_halves | [Nuts, pecans](https://fdc.nal.usda.gov/food-details/170182/nutrients) | cup: 99 g (portion 86189) | Food-specific USDA reference; explicit form qualifiers are retained. |
| salmon_raw_mass | [Fish, salmon, Atlantic, farmed, raw](https://fdc.nal.usda.gov/food-details/175167/nutrients) | Direct source mass only | Edible raw Atlantic farmed salmon reference; unspecified species uses this project default. Bone-in/whole fish are not matched. |
| dry_lentils | [Lentils, raw](https://fdc.nal.usda.gov/food-details/172420/nutrients) | cup: 192 g (portion 90594); tablespoon: 12 g (portion 90595) | Food-specific USDA reference; explicit form qualifiers are retained. |
| dry_chickpeas | [Chickpeas (garbanzo beans, bengal gram), mature seeds, raw](https://fdc.nal.usda.gov/food-details/173756/nutrients) | cup: 200 g (portion 93224); tablespoon: 25/2 g (portion 93225) | Food-specific USDA reference; explicit form qualifiers are retained. |
| dry_kidney_beans | [Beans, kidney, red, mature seeds, raw](https://fdc.nal.usda.gov/food-details/173744/nutrients) | cup: 184 g (portion 93210); tablespoon: 61/5 g (portion 93211) | Food-specific USDA reference; explicit form qualifiers are retained. |
| dry_quinoa | [Quinoa, uncooked](https://fdc.nal.usda.gov/food-details/168874/nutrients) | cup: 170 g (portion 83924) | Bare quinoa defaults to dry/uncooked; explicitly cooked quinoa needs separate profile. |
| pasta_dry_mass | [Pasta, dry, enriched](https://fdc.nal.usda.gov/food-details/169736/nutrients) | Direct source mass only | Bare pasta/spaghetti defaults to dry enriched pasta for explicit mass only; no generic pasta cup density. |
| dry_elbows | [Pasta, dry, enriched](https://fdc.nal.usda.gov/food-details/169736/nutrients) | cup: 122 g (portion 85414) | Shape-specific dry pasta household reference. |
| dry_penne | [Pasta, dry, enriched](https://fdc.nal.usda.gov/food-details/169736/nutrients) | cup: 95 g (portion 85415) | Shape-specific dry pasta household reference. |
| dry_rotini | [Pasta, dry, enriched](https://fdc.nal.usda.gov/food-details/169736/nutrients) | cup: 96 g (portion 85417) | Shape-specific dry pasta household reference. |
| dry_shells | [Pasta, dry, enriched](https://fdc.nal.usda.gov/food-details/169736/nutrients) | cup: 64 g (portion 85418) | Shape-specific dry pasta household reference. |
| peas_raw | [Peas, green, raw](https://fdc.nal.usda.gov/food-details/170419/nutrients) | cup: 145 g (portion 86613) | Food-specific USDA reference; explicit form qualifiers are retained. |
| rice_longgrain_default_raw | [Rice, white, long-grain, regular, raw, enriched](https://fdc.nal.usda.gov/food-details/168877/nutrients) | cup: 185 g (portion 83927) | Bare long-grain rice defaults to raw white long-grain; bare rice remains unresolved. |
| mass_egg | [Egg, whole, raw, fresh](https://fdc.nal.usda.gov/food-details/171287/nutrients) | Direct source mass only | Direct mass only; reference food/form: Egg, whole, raw, fresh. Source raw edible-food basis must match. |
| mass_egg_white | [Egg, white, raw, fresh](https://fdc.nal.usda.gov/food-details/172183/nutrients) | Direct source mass only | Direct mass only; reference food/form: Egg, white, raw, fresh. Source raw edible-food basis must match. |
| mass_egg_yolk | [Egg, yolk, raw, fresh](https://fdc.nal.usda.gov/food-details/172184/nutrients) | Direct source mass only | Direct mass only; reference food/form: Egg, yolk, raw, fresh. Source raw edible-food basis must match. |
| mass_quail_egg | [Egg, quail, whole, fresh, raw](https://fdc.nal.usda.gov/food-details/172191/nutrients) | Direct source mass only | Direct mass only; reference food/form: Egg, quail, whole, fresh, raw. Source raw edible-food basis must match. |
| mass_onion | [Onions, raw](https://fdc.nal.usda.gov/food-details/170000/nutrients) | Direct source mass only | Direct mass only; reference food/form: Onions, raw. Source raw edible-food basis must match. |
| mass_potato | [Potatoes, flesh and skin, raw](https://fdc.nal.usda.gov/food-details/170026/nutrients) | Direct source mass only | Direct mass only; reference food/form: Potatoes, flesh and skin, raw. Source raw edible-food basis must match. |
| mass_potato_russet | [Potatoes, russet, flesh and skin, raw (Includes foods for USDA's Food Distribution Program)](https://fdc.nal.usda.gov/food-details/170027/nutrients) | Direct source mass only | Direct mass only; reference food/form: Potatoes, russet, flesh and skin, raw (Includes foods for USDA's Food Distribution Program). Source raw edible-food basis must match. |
| mass_potato_white | [Potatoes, white, flesh and skin, raw](https://fdc.nal.usda.gov/food-details/170028/nutrients) | Direct source mass only | Direct mass only; reference food/form: Potatoes, white, flesh and skin, raw. Source raw edible-food basis must match. |
| mass_potato_red | [Potatoes, red, flesh and skin, raw](https://fdc.nal.usda.gov/food-details/170029/nutrients) | Direct source mass only | Direct mass only; reference food/form: Potatoes, red, flesh and skin, raw. Source raw edible-food basis must match. |
| mass_sweet_potato | [Sweet potato, raw, unprepared (Includes foods for USDA's Food Distribution Program)](https://fdc.nal.usda.gov/food-details/168482/nutrients) | Direct source mass only | Direct mass only; reference food/form: Sweet potato, raw, unprepared (Includes foods for USDA's Food Distribution Program). Source raw edible-food basis must match. |
| mass_tomato | [Tomatoes, red, ripe, raw, year round average](https://fdc.nal.usda.gov/food-details/170457/nutrients) | Direct source mass only | Direct mass only; reference food/form: Tomatoes, red, ripe, raw, year round average. Source raw edible-food basis must match. |
| mass_cherry_tomato | [Tomatoes, red, ripe, raw, year round average](https://fdc.nal.usda.gov/food-details/170457/nutrients) | Direct source mass only | Direct mass only; reference food/form: Tomatoes, red, ripe, raw, year round average. Source raw edible-food basis must match. |
| mass_plum_tomato | [Tomatoes, red, ripe, raw, year round average](https://fdc.nal.usda.gov/food-details/170457/nutrients) | Direct source mass only | Direct mass only; reference food/form: Tomatoes, red, ripe, raw, year round average. Source raw edible-food basis must match. |
| mass_carrot | [Carrots, raw](https://fdc.nal.usda.gov/food-details/170393/nutrients) | Direct source mass only | Direct mass only; reference food/form: Carrots, raw. Source raw edible-food basis must match. |
| mass_bell_pepper | [Peppers, sweet, green, raw](https://fdc.nal.usda.gov/food-details/170427/nutrients) | Direct source mass only | Direct mass only; reference food/form: Peppers, sweet, green, raw. Source raw edible-food basis must match. |
| mass_red_bell_pepper | [Peppers, sweet, red, raw](https://fdc.nal.usda.gov/food-details/170108/nutrients) | Direct source mass only | Direct mass only; reference food/form: Peppers, sweet, red, raw. Source raw edible-food basis must match. |
| mass_jalapeno | [Peppers, jalapeno, raw](https://fdc.nal.usda.gov/food-details/168576/nutrients) | Direct source mass only | Direct mass only; reference food/form: Peppers, jalapeno, raw. Source raw edible-food basis must match. |
| mass_zucchini | [Squash, summer, zucchini, includes skin, raw](https://fdc.nal.usda.gov/food-details/169291/nutrients) | Direct source mass only | Direct mass only; reference food/form: Squash, summer, zucchini, includes skin, raw. Source raw edible-food basis must match. |
| mass_cucumber | [Cucumber, with peel, raw](https://fdc.nal.usda.gov/food-details/168409/nutrients) | Direct source mass only | Direct mass only; reference food/form: Cucumber, with peel, raw. Source raw edible-food basis must match. |
| mass_garlic | [Garlic, raw](https://fdc.nal.usda.gov/food-details/169230/nutrients) | Direct source mass only | Direct mass only; reference food/form: Garlic, raw. Source raw edible-food basis must match. |
| mass_celery | [Celery, raw](https://fdc.nal.usda.gov/food-details/169988/nutrients) | Direct source mass only | Direct mass only; reference food/form: Celery, raw. Source raw edible-food basis must match. |
| mass_scallion | [Onions, spring or scallions (includes tops and bulb), raw](https://fdc.nal.usda.gov/food-details/170005/nutrients) | Direct source mass only | Direct mass only; reference food/form: Onions, spring or scallions (includes tops and bulb), raw. Source raw edible-food basis must match. |
| mass_broccoli | [Broccoli, raw](https://fdc.nal.usda.gov/food-details/170379/nutrients) | Direct source mass only | Direct mass only; reference food/form: Broccoli, raw. Source raw edible-food basis must match. |
| mass_cauliflower | [Cauliflower, raw](https://fdc.nal.usda.gov/food-details/169986/nutrients) | Direct source mass only | Direct mass only; reference food/form: Cauliflower, raw. Source raw edible-food basis must match. |
| mass_cabbage | [Cabbage, raw](https://fdc.nal.usda.gov/food-details/169975/nutrients) | Direct source mass only | Direct mass only; reference food/form: Cabbage, raw. Source raw edible-food basis must match. |
| mass_romaine | [Lettuce, cos or romaine, raw](https://fdc.nal.usda.gov/food-details/169247/nutrients) | Direct source mass only | Direct mass only; reference food/form: Lettuce, cos or romaine, raw. Source raw edible-food basis must match. |
| mass_asparagus | [Asparagus, raw](https://fdc.nal.usda.gov/food-details/168389/nutrients) | Direct source mass only | Direct mass only; reference food/form: Asparagus, raw. Source raw edible-food basis must match. |
| mass_mushroom | [Mushrooms, white, raw](https://fdc.nal.usda.gov/food-details/169251/nutrients) | Direct source mass only | Direct mass only; reference food/form: Mushrooms, white, raw. Source raw edible-food basis must match. |
| mass_parsley | [Parsley, fresh](https://fdc.nal.usda.gov/food-details/170416/nutrients) | Direct source mass only | Direct mass only; reference food/form: Parsley, fresh. Source raw edible-food basis must match. |
| mass_cilantro | [Coriander (cilantro) leaves, raw](https://fdc.nal.usda.gov/food-details/169997/nutrients) | Direct source mass only | Direct mass only; reference food/form: Coriander (cilantro) leaves, raw. Source raw edible-food basis must match. |
| mass_lemon | [Lemons, raw, without peel](https://fdc.nal.usda.gov/food-details/167746/nutrients) | Direct source mass only | Direct mass only; reference food/form: Lemons, raw, without peel. Source raw edible-food basis must match. |
| mass_lime | [Limes, raw](https://fdc.nal.usda.gov/food-details/168155/nutrients) | Direct source mass only | Direct mass only; reference food/form: Limes, raw. Source raw edible-food basis must match. |
| mass_avocado | [Avocados, raw, all commercial varieties](https://fdc.nal.usda.gov/food-details/171705/nutrients) | Direct source mass only | Direct mass only; reference food/form: Avocados, raw, all commercial varieties. Source raw edible-food basis must match. |
| mass_banana | [Bananas, raw](https://fdc.nal.usda.gov/food-details/173944/nutrients) | Direct source mass only | Direct mass only; reference food/form: Bananas, raw. Source raw edible-food basis must match. |
| mass_apple | [Apples, raw, with skin (Includes foods for USDA's Food Distribution Program)](https://fdc.nal.usda.gov/food-details/171688/nutrients) | Direct source mass only | Direct mass only; reference food/form: Apples, raw, with skin (Includes foods for USDA's Food Distribution Program). Source raw edible-food basis must match. |
| mass_orange | [Oranges, raw, all commercial varieties](https://fdc.nal.usda.gov/food-details/169097/nutrients) | Direct source mass only | Direct mass only; reference food/form: Oranges, raw, all commercial varieties. Source raw edible-food basis must match. |
| mass_pear | [Pears, raw](https://fdc.nal.usda.gov/food-details/169118/nutrients) | Direct source mass only | Direct mass only; reference food/form: Pears, raw. Source raw edible-food basis must match. |
| mass_strawberry | [Strawberries, raw](https://fdc.nal.usda.gov/food-details/167762/nutrients) | Direct source mass only | Direct mass only; reference food/form: Strawberries, raw. Source raw edible-food basis must match. |
| mass_kiwi | [Kiwifruit, green, raw](https://fdc.nal.usda.gov/food-details/168153/nutrients) | Direct source mass only | Direct mass only; reference food/form: Kiwifruit, green, raw. Source raw edible-food basis must match. |
| mass_chicken_breast | [Chicken, broiler or fryers, breast, skinless, boneless, meat only, raw](https://fdc.nal.usda.gov/food-details/171077/nutrients) | Direct source mass only | Direct mass only; reference food/form: Chicken, broiler or fryers, breast, skinless, boneless, meat only, raw. Project default: raw boneless skinless edible breast piece. |
| mass_chicken_thigh | [Chicken, broilers or fryers, dark meat, thigh, meat only, raw](https://fdc.nal.usda.gov/food-details/173627/nutrients) | Direct source mass only | Explicitly boneless skinless thigh meat mass only. Bare thigh weight may include bones and is not mapped. |
| mass_chicken_drumstick | [Chicken, broilers or fryers, dark meat, drumstick, meat only, raw](https://fdc.nal.usda.gov/food-details/173614/nutrients) | Direct source mass only | Explicitly boneless skinless drumstick meat mass only; never whole drumstick gross weight. |
| mass_bacon | [Pork, cured, bacon, unprepared](https://fdc.nal.usda.gov/food-details/168277/nutrients) | Direct source mass only | Direct mass only; reference food/form: Pork, cured, bacon, unprepared. Source raw edible-food basis must match. |
| mass_cheddar | [Cheese, cheddar (Includes foods for USDA's Food Distribution Program)](https://fdc.nal.usda.gov/food-details/173414/nutrients) | Direct source mass only | Direct mass only; reference food/form: Cheese, cheddar (Includes foods for USDA's Food Distribution Program). Source raw edible-food basis must match. |
| mass_swiss_cheese | [Cheese, swiss](https://fdc.nal.usda.gov/food-details/171251/nutrients) | Direct source mass only | Direct mass only; reference food/form: Cheese, swiss. Source raw edible-food basis must match. |
| mass_white_bread | [Bread, white, commercially prepared (includes soft bread crumbs)](https://fdc.nal.usda.gov/food-details/174924/nutrients) | Direct source mass only | Direct mass only; reference food/form: Bread, white, commercially prepared (includes soft bread crumbs). Source raw edible-food basis must match. |
| mass_whole_wheat_bread | [Bread, whole-wheat, commercially prepared](https://fdc.nal.usda.gov/food-details/172688/nutrients) | Direct source mass only | Direct mass only; reference food/form: Bread, whole-wheat, commercially prepared. Source raw edible-food basis must match. |

## Reproduce this stage

After the base raw-to-volume replay, run from that project/data workspace root:

```sh
python scripts/run_nutrition_expansion.py
```

This builds the source-hash-checked table, runs 9 boundary tests, applies all mappings to the pinned 342,806-record base release and validates all rows and new nutrient equations. It writes a new output folder and refuses to replace an earlier release. No model calls or online access are required.

For a clean raw replay plus this extension:

```sh
# From the repository root, with dependencies and verified raw inputs ready:
python scripts/reproduce_planning_data.py run --output-dir data/processed/m5-data/teacher-run
# The latest source/scripts are snapshotted into this workspace:
cd data/processed/m5-data/teacher-run/workspace
python scripts/run_nutrition_expansion.py
```

The base reproduction manifest still expects 865; that manifest describes v1 before this incremental stage. The new stage requires 865 baseline records and validates its own larger post-expansion count. The earlier raw-to-volume replay remains intact and has not been rerun unnecessarily.

## Validation and review

Full validator compared all 342,806 records, replayed 209,146 new estimates and independently checked 836,584 nutrient equations. All old source fields, earlier estimates and active catalog hashes were preserved.

Output: `data/processed/m5-data/nutrition-expanded-20261203T035932443554Z`. Validation: `validation.json`; source and implementation snapshots: `manifest.json` and `implementation-snapshot/`.

A fixed hash sample of 100 of the 2,253 newly complete candidates is prepared for independent review: `data/processed/m5-data/nutrition-expansion-review-20261203T035932443554Z/`. Labels are blank and no accuracy result is claimed. Regenerate with:

```sh
python scripts/prepare_nutrition_expansion_review.py <expansion-output-folder> --output-dir <new-review-folder>
```

## Remaining priorities

The remaining count of recipes missing exactly one distinct mapping is now 18,008. It grew because many formerly multi-gap recipes moved into that category. Prioritize source-form and package evidence as well as profiles; do not fill these rows with a generic density.

| Exact normalized missing food | Potential complete recipes |
|---|---:|
| soup tomato | 474 |
| celery seed | 223 |
| and beans pork | 187 |
| bread crumbs | 173 |
| dijon mustard | 124 |
| chops pork | 121 |
| chicken wings | 116 |
| cream mushroom of soup | 99 |
| rice | 94 |
| garlic salt | 86 |
| cheese parmesan | 74 |
| tomatoes | 73 |
| sausage | 69 |
| poultry seasoning | 61 |
| beans green | 60 |

Potential assumes every food form/unit occurrence can legitimately be resolved; these are not new qualified recipes. Unknown package sizes, ambiguous alternatives (butter or margarine), bare bone-in cuts and food species/form gaps remain explicit. Western meal suitability, near duplicates, finished-dish nutrition behavior and independent mapping accuracy still need evaluation. The active application remains on its separate existing recipe release.

## Food-specific packaging and ingredient stage (2026-12-02)

A further 31-rule stage preserved all previous records and raised complete major-input reference coverage from 3,118 to 5,225 candidates (+2,107). Of the newly complete candidates, 886 use new explicitly labeled default package/item-count weights. This remains reference coverage, not final quality approval or production activation. See [package standards, full validation and repeatable commands](package-food-standards.md).
