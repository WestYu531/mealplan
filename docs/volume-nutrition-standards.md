# Food-specific volume and nutrition standards

## Purpose

Apply versioned food/form household portions automatically to source recipe batches. Preserve all source ingredient lines, steps, native servings, previous count estimates and confirmed-mass fields. No model-generated weights or nutritional facts are used.

## Source and conventions

- Pinned USDA SR Legacy archive: `data/raw/diet-data-check/usda_sr_legacy_2018_04.zip`.
- Archive SHA256: `0fe8ae486a2c8eb42cb96413f058deb51863a46c8fb8eeb4b1fb45006dd338ef`.
- Catalog SHA256: `d220e4f74421b88d83c22ec878221d1066610f27aab89cc80924a3e143b1065c`.
- Project nutrition household convention, 240 ml/cup and 15 ml/tablespoon, not a claim of exact US customary SI conversion. Prefer same-unit USDA portions, otherwise scale within the same food/form. Direct USDA measures can differ slightly through source rounding.
- Prefer an exact USDA portion for the input unit. Otherwise scale a portion of the SAME food/form under the recorded project volume convention. Grams are never inferred from volume alone.
- Each resolved result includes original form, FDC link, exact portion ID, rational mass, reference macros, assumptions and source/estimate distinction.
- Unspecified flour defaults to all-purpose; milk to whole milk; butter to salted butter. These defaults are recorded per rule.
- Bare rice, oil, vegetable oil, brown sugar packing, unspecified cheese form, cooked/frozen/canned substitutions and unsupported preparation qualifiers remain unresolved.
- Source gram/ounce weights may receive the matching reference nutrient profile. These are input-mass reference estimates, not confirmed edible weights.

## Current food/form rules

| Rule | Source food | Portions: grams per unit | Assumption |
|---|---|---|---|
| flour_ap | [Wheat flour, white, all-purpose, enriched, bleached](https://fdc.nal.usda.gov/food-details/168894/nutrients) | cup: 125 g (portion 83944) | Unspecified flour defaults to white all-purpose enriched flour, level unsifted cup; not self-rising or whole wheat. |
| rice_white_raw | [Rice, white, long-grain, regular, raw, enriched](https://fdc.nal.usda.gov/food-details/168877/nutrients) | cup: 185 g (portion 83927) | Exact listed food/form; household portions are reference estimates. |
| rice_white_cooked | [Rice, white, long-grain, regular, enriched, cooked](https://fdc.nal.usda.gov/food-details/168878/nutrients) | cup: 158 g (portion 83928) | Unspecified cooked rice uses regular white long-grain rice; bare rice remains unresolved. |
| rice_brown_raw | [Rice, brown, long-grain, raw (Includes foods for USDA's Food Distribution Program)](https://fdc.nal.usda.gov/food-details/169703/nutrients) | cup: 185 g (portion 85377) | Exact listed food/form; household portions are reference estimates. |
| rice_brown_cooked | [Rice, brown, long-grain, cooked (Includes foods for USDA's Food Distribution Program)](https://fdc.nal.usda.gov/food-details/169704/nutrients) | cup: 202 g (portion 85378) | Exact listed food/form; household portions are reference estimates. |
| oats_dry | [Cereals, oats, regular and quick, not fortified, dry](https://fdc.nal.usda.gov/food-details/173904/nutrients) | cup: 81 g (portion 93454) | Dry regular/quick rolled oats; cooked oatmeal is not mapped. |
| cornstarch | [Cornstarch](https://fdc.nal.usda.gov/food-details/169698/nutrients) | cup: 128 g (portion 85370) | Exact listed food/form; household portions are reference estimates. |
| olive_oil | [Oil, olive, salad or cooking](https://fdc.nal.usda.gov/food-details/171413/nutrients) | cup: 216 g (portion 88668); tablespoon: 27/2 g (portion 88667); teaspoon: 9/2 g (portion 88669) | Exact listed food/form; household portions are reference estimates. |
| soybean_oil | [Oil, soybean, salad or cooking](https://fdc.nal.usda.gov/food-details/171411/nutrients) | cup: 218 g (portion 88662); tablespoon: 68/5 g (portion 88661); teaspoon: 9/2 g (portion 88663) | Exact listed food/form; household portions are reference estimates. |
| butter_salted | [Butter, salted](https://fdc.nal.usda.gov/food-details/173410/nutrients) | cup: 227 g (portion 92458); tablespoon: 71/5 g (portion 92457) | Bare butter defaults to salted butter; softened/melted mass uses same household reference estimate, not measured density. |
| butter_unsalted | [Butter, without salt](https://fdc.nal.usda.gov/food-details/173430/nutrients) | cup: 227 g (portion 92513); tablespoon: 71/5 g (portion 92512) | Exact listed food/form; household portions are reference estimates. |
| milk_whole | [Milk, whole, 3.25% milkfat, with added vitamin D](https://fdc.nal.usda.gov/food-details/171265/nutrients) | cup: 244 g (portion 88314); tablespoon: 15 g (portion 88316); fluid_ounce: 61/2 g (portion 88315); quart: 976 g (portion 88317) | Bare milk defaults to whole 3.25% milk with vitamin D; other fat percentages need separate profiles. |
| sugar_white | [Sugars, granulated](https://fdc.nal.usda.gov/food-details/169655/nutrients) | cup: 200 g (portion 85288); teaspoon: 21/5 g (portion 85287) | Exact listed food/form; household portions are reference estimates. |
| sugar_brown_packed | [Sugars, brown](https://fdc.nal.usda.gov/food-details/168833/nutrients) | cup: 220 g (portion 83855); teaspoon: 23/5 g (portion 83857) | Exact listed food/form; household portions are reference estimates. |
| sugar_brown_unpacked | [Sugars, brown](https://fdc.nal.usda.gov/food-details/168833/nutrients) | cup: 145 g (portion 83856); teaspoon: 3 g (portion 83854) | Exact listed food/form; household portions are reference estimates. |
| sour_cream | [Cream, sour, cultured](https://fdc.nal.usda.gov/food-details/171257/nutrients) | cup: 230 g (portion 88297); tablespoon: 12 g (portion 88296) | Bare sour cream uses full-fat cultured sour cream. |
| mayonnaise | [Salad dressing, mayonnaise, regular](https://fdc.nal.usda.gov/food-details/171009/nutrients) | cup: 220 g (portion 87759); tablespoon: 69/5 g (portion 87758) | Exact listed food/form; household portions are reference estimates. |
| honey | [Honey](https://fdc.nal.usda.gov/food-details/169640/nutrients) | cup: 339 g (portion 85264); tablespoon: 21 g (portion 85265) | Exact listed food/form; household portions are reference estimates. |
| vinegar_white | [Vinegar, distilled](https://fdc.nal.usda.gov/food-details/172237/nutrients) | cup: 238 g (portion 90137); tablespoon: 149/10 g (portion 90136); teaspoon: 5 g (portion 90138) | Exact listed food/form; household portions are reference estimates. |
| vinegar_cider | [Vinegar, cider](https://fdc.nal.usda.gov/food-details/173469/nutrients) | cup: 239 g (portion 92599); tablespoon: 149/10 g (portion 92598); teaspoon: 5 g (portion 92600) | Exact listed food/form; household portions are reference estimates. |
| soy_sauce | [Soy sauce made from soy and wheat (shoyu)](https://fdc.nal.usda.gov/food-details/174277/nutrients) | cup: 255 g (portion 94070); tablespoon: 16 g (portion 94068); teaspoon: 53/10 g (portion 94069) | Exact listed food/form; household portions are reference estimates. |
| soy_sauce_low_sodium | [Soy sauce made from soy and wheat (shoyu), low sodium](https://fdc.nal.usda.gov/food-details/172473/nutrients) | cup: 255 g (portion 90679); tablespoon: 71/5 g (portion 90677); teaspoon: 9/2 g (portion 90678) | Exact listed food/form; household portions are reference estimates. |
| worcestershire | [Sauce, worcestershire](https://fdc.nal.usda.gov/food-details/171610/nutrients) | cup: 275 g (portion 89071); tablespoon: 17 g (portion 89070) | Exact listed food/form; household portions are reference estimates. |
| broth_chicken | [Soup, chicken broth, ready-to-serve](https://fdc.nal.usda.gov/food-details/174536/nutrients) | cup: 249 g (portion 94531) | Bare chicken broth defaults to ready-to-serve, not condensed or dry cubes. |
| broth_chicken_low_sodium | [Soup, chicken broth, low sodium, canned](https://fdc.nal.usda.gov/food-details/171609/nutrients) | cup: 240 g (portion 89069) | Exact listed food/form; household portions are reference estimates. |
| parmesan_grated | [Cheese, parmesan, grated](https://fdc.nal.usda.gov/food-details/171247/nutrients) | cup: 100 g (portion 88261); tablespoon: 5 g (portion 88262) | Exact listed food/form; household portions are reference estimates. |
| cheddar_shredded | [Cheese, cheddar (Includes foods for USDA's Food Distribution Program)](https://fdc.nal.usda.gov/food-details/173414/nutrients) | cup: 113 g (portion 92469) | Exact listed food/form; household portions are reference estimates. |
| cheddar_diced | [Cheese, cheddar (Includes foods for USDA's Food Distribution Program)](https://fdc.nal.usda.gov/food-details/173414/nutrients) | cup: 132 g (portion 92467) | Exact listed food/form; household portions are reference estimates. |
| cheddar_melted | [Cheese, cheddar (Includes foods for USDA's Food Distribution Program)](https://fdc.nal.usda.gov/food-details/173414/nutrients) | cup: 244 g (portion 92468) | Exact listed food/form; household portions are reference estimates. |
| onion_chopped | [Onions, raw](https://fdc.nal.usda.gov/food-details/170000/nutrients) | cup: 160 g (portion 85855); tablespoon: 10 g (portion 85857) | Exact listed food/form; household portions are reference estimates. |
| onion_sliced | [Onions, raw](https://fdc.nal.usda.gov/food-details/170000/nutrients) | cup: 115 g (portion 85856) | Exact listed food/form; household portions are reference estimates. |
| carrot_chopped | [Carrots, raw](https://fdc.nal.usda.gov/food-details/170393/nutrients) | cup: 128 g (portion 86555) | Exact listed food/form; household portions are reference estimates. |
| carrot_grated | [Carrots, raw](https://fdc.nal.usda.gov/food-details/170393/nutrients) | cup: 110 g (portion 86556) | Exact listed food/form; household portions are reference estimates. |
| carrot_sliced | [Carrots, raw](https://fdc.nal.usda.gov/food-details/170393/nutrients) | cup: 122 g (portion 86557) | Exact listed food/form; household portions are reference estimates. |
| celery_chopped | [Celery, raw](https://fdc.nal.usda.gov/food-details/169988/nutrients) | cup: 101 g (portion 85824) | Use chopped celery cup; USDA tablespoon has no explicit chop form and is not selected. |
| garlic_minced | [Garlic, raw](https://fdc.nal.usda.gov/food-details/169230/nutrients) | cup: 136 g (portion 84478); teaspoon: 14/5 g (portion 84479) | Exact listed food/form; household portions are reference estimates. |
| green_pepper_chopped | [Peppers, sweet, green, raw](https://fdc.nal.usda.gov/food-details/170427/nutrients) | cup: 149 g (portion 86623); tablespoon: 93/10 g (portion 86625) | Exact listed food/form; household portions are reference estimates. |
| red_pepper_chopped | [Peppers, sweet, red, raw](https://fdc.nal.usda.gov/food-details/170108/nutrients) | cup: 149 g (portion 86062); tablespoon: 93/10 g (portion 86064) | Exact listed food/form; household portions are reference estimates. |
| green_pepper_sliced | [Peppers, sweet, green, raw](https://fdc.nal.usda.gov/food-details/170427/nutrients) | cup: 92 g (portion 86624) | Exact listed food/form; household portions are reference estimates. |
| red_pepper_sliced | [Peppers, sweet, red, raw](https://fdc.nal.usda.gov/food-details/170108/nutrients) | cup: 92 g (portion 86063) | Exact listed food/form; household portions are reference estimates. |
| zucchini_chopped | [Squash, summer, zucchini, includes skin, raw](https://fdc.nal.usda.gov/food-details/169291/nutrients) | cup: 124 g (portion 84607) | Exact listed food/form; household portions are reference estimates. |
| zucchini_sliced | [Squash, summer, zucchini, includes skin, raw](https://fdc.nal.usda.gov/food-details/169291/nutrients) | cup: 113 g (portion 84608) | Exact listed food/form; household portions are reference estimates. |
| mushroom_sliced | [Mushrooms, white, raw](https://fdc.nal.usda.gov/food-details/169251/nutrients) | cup: 70 g (portion 84526) | Exact listed food/form; household portions are reference estimates. |
| mushroom_whole | [Mushrooms, white, raw](https://fdc.nal.usda.gov/food-details/169251/nutrients) | cup: 96 g (portion 84527) | Exact listed food/form; household portions are reference estimates. |
| tomato_chopped | [Tomatoes, red, ripe, raw, year round average](https://fdc.nal.usda.gov/food-details/170457/nutrients) | cup: 180 g (portion 86682) | Fresh raw tomato; canned qualifier never discarded. |
| potato_diced | [Potatoes, flesh and skin, raw](https://fdc.nal.usda.gov/food-details/170026/nutrients) | cup: 150 g (portion 85917) | Raw potato flesh and skin; peeled qualifier never discarded. |
| spinach_raw | [Spinach, raw](https://fdc.nal.usda.gov/food-details/168462/nutrients) | cup: 30 g (portion 83132) | Raw loose spinach leaves; not cooked, frozen, packed, chopped or drained. |
| lemon_juice | [Lemon juice, raw](https://fdc.nal.usda.gov/food-details/167747/nutrients) | cup: 244 g (portion 81887); fluid_ounce: 61/2 g (portion 81888) | Exact listed food/form; household portions are reference estimates. |
| lime_juice | [Lime juice, raw](https://fdc.nal.usda.gov/food-details/168156/nutrients) | cup: 242 g (portion 82572); fluid_ounce: 154/5 g (portion 82573) | Exact listed food/form; household portions are reference estimates. |
| salt_table | [Salt, table](https://fdc.nal.usda.gov/food-details/173468/nutrients) | cup: 292 g (portion 92596); tablespoon: 18 g (portion 92595); teaspoon: 6 g (portion 92594) | Bare salt defaults to table salt; kosher salt excluded. |
| pepper_ground | [Spices, pepper, black](https://fdc.nal.usda.gov/food-details/170931/nutrients) | tablespoon: 69/10 g (portion 87561); teaspoon: 23/10 g (portion 87560) | Exact listed food/form; household portions are reference estimates. |

## Reproduce

Run from the project root after the existing batch/count pipeline has materialized its checksum-verified input. The count-stage input location is pinned in `config/volume_standards_v1.json`.

```sh
.venv-langgraph/bin/python scripts/build_volume_standards.py
.venv-langgraph/bin/python scripts/check_volume_standards.py
.venv-langgraph/bin/python scripts/apply_volume_standards.py
.venv-langgraph/bin/python scripts/validate_volume_standards.py data/processed/m5-data/<new-output-folder>
```

The input archive remains the previously pinned USDA source; no online model, API key or paid model call is needed for this stage. Each run writes a new directory with a source hash, implementation snapshot, outputs manifest and coverage report.

## Meaning of coverage

`all_core_and_high_impact_mapped` means every major/high-impact ingredient has an input reference estimate under the current standards. This is not a human-reviewed recipe, finished-dish nutrition certification or proof of Western lunch suitability.

`estimated_nutrients_for_mapped_inputs` is the sum of mapped ingredient inputs only. Omitted ingredient indices are explicit; unresolved ingredients are never silently counted as zero. Original `batch_nutrients` and qualification flags remain unchanged. Unknown ordinary seasoning amounts remain as original recipe text; this stage does not rewrite cooking instructions or fabricate amounts.

## Remaining work

Broaden controlled food/form profiles for meat cuts, dry/cooked grains and legumes, oils, dairy and packaged foods. Review mapping accuracy on a held-out labeled sample, remove near duplicates and screen actual Western lunch relevance before promoting recipes. Count unique qualified recipes after those steps; do not count ingredient conversions as recipes.

## Full application results (2026-12-02, Los Angeles)

Output: `data/processed/m5-data/volume-standardized-20261203T030704670431Z`.

| Check | Count |
|---|---:|
| recipes_processed | 342,806 |
| ingredient_lines | 2,877,759 |
| recipes_with_new_estimates | 256,351 |
| recipes_all_major_nutrition_reference_estimates_available | 865 |
| recipes_with_partial_nutrition_estimates | 298,935 |
| new_nutrient_mapped_lines | 562,839 |
| volume_lines_converted | 548,193 |
| core_lines_newly_mapped | 219,846 |
| high_impact_lines_newly_mapped | 227,600 |
| derived_volume_conversions | 72,289 |
| direct_mass_lines_nutrient_matched | 14,646 |

There are **865 batches with all current core/high-impact ingredient nutrition references available**, before cuisine/near-duplicate/human quality evaluation. **256,351 recipes with any new estimate is not a qualified-recipe count.** The active product remains on the existing catalog; this stage adds zero production-qualified recipes.

The earlier count-stage 8,218 records had complete major input-weight evidence; that metric did not require nutrient-profile matching. It is not comparable to the stricter 865 figure above.

Highest-frequency unresolved source strings are ground beef (27,181), vinegar (13,292), brown sugar (12,520), vegetable oil (12,373), oil (11,534). These are ingredient occurrences, not unique recipes. Prioritize nutrition profiles/defaults for common meat cuts and fats, while preserving explicit fat percentage, preparation and packing qualifiers. Bare generic oil and alternatives require a separately documented policy, not silent substitution.
