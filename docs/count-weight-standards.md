# Uniform count-weight standards — 2026-12-02

User-authorized project defaults are applied automatically to recipe data. Unknown item size does not require a per-recipe question: use the fixed standard and retain its estimate label.

## Policy

- Eggs default to large; produce with size-specific USDA portions defaults to medium. Other items use the explicitly selected USDA count portion.
- A stated size uses its selected USDA portion when present. Otherwise the fixed project size factors in the versioned policy are used and recorded. These factors are project conventions, not USDA observations.
- Direct gram/weight information takes precedence. Explicit per-item/total weights are honored; an ambiguous multi-item weight is retained for review.
- A dozen means 12 standard items. An item half means half a standard item; the preparation word “halved” does not halve the original count.
- Counts remain the inventory basis. Gram values are estimated edible equivalents, not measured gross purchase weights. Cooking states, package weights and bone/skin forms are not silently substituted.
- Whole-recipe nutrition remains pending; reference nutrition attached to count-resolved lines is an input-food estimate.

USDA SR Legacy archive SHA256: `0fe8ae486a2c8eb42cb96413f058deb51863a46c8fb8eeb4b1fb45006dd338ef`.
Standard table checksum: `e4b11e1cd06604e2c156f0638379a57a8dd49f116887dbfdc12906f29c970392`.

USDA source: https://fdc.nal.usda.gov/fdc-datasets/FoodData_Central_sr_legacy_food_json_2018-04.zip
USDA edible-weight documentation: https://fdc.nal.usda.gov/fdc-datasets/SR-Legacy-Archive/sr26_doc.pdf

## Default table

Weights exclude inedible refuse according to the selected USDA household portion. Project-derived bunch/head rules are identified separately. All original source text is preserved.

| Food | Standard count measure | Default size | g per measure | Basis | FDC ID |
|---|---|---|---:|---|---:|
| 鸡蛋 (egg) | item | large | 50 | USDA_food_portion | 171287 |
| 蛋白 (egg_white) | item | large | 33 | USDA_food_portion | 172183 |
| 蛋黄 (egg_yolk) | item | large | 17 | USDA_food_portion | 172184 |
| 鹌鹑蛋 (quail_egg) | item | standard | 9 | USDA_food_portion | 172191 |
| 洋葱 (onion) | item | medium | 110 | USDA_food_portion | 170000 |
| 土豆 (potato) | item | medium | 213 | USDA_food_portion | 170026 |
| 褐皮土豆 (potato_russet) | item | medium | 213 | USDA_food_portion | 170027 |
| 白土豆 (potato_white) | item | medium | 213 | USDA_food_portion | 170028 |
| 红皮土豆 (potato_red) | item | medium | 213 | USDA_food_portion | 170029 |
| 红薯 (sweet_potato) | item | standard | 130 | USDA_food_portion | 168482 |
| 番茄 (tomato) | item | medium | 123 | USDA_food_portion | 170457 |
| 樱桃番茄 (cherry_tomato) | item | standard | 17 | USDA_food_portion | 170457 |
| 长形番茄 (plum_tomato) | item | standard | 62 | USDA_food_portion | 170457 |
| 胡萝卜 (carrot) | item | medium | 61 | USDA_food_portion | 170393 |
| 甜椒 (bell_pepper) | item | medium | 119 | USDA_food_portion | 170427 |
| 红甜椒 (red_bell_pepper) | item | medium | 119 | USDA_food_portion | 170108 |
| 墨西哥辣椒 (jalapeno) | item | standard | 14 | USDA_food_portion | 168576 |
| 西葫芦 (zucchini) | item | medium | 196 | USDA_food_portion | 169291 |
| 黄瓜 (cucumber) | item | standard | 301 | USDA_food_portion | 168409 |
| 去皮黄瓜 (cucumber_peeled) | item | medium | 201 | USDA_food_portion | 169225 |
| 蒜瓣 (garlic) | clove | standard | 3 | USDA_food_portion | 169230 |
| 芹菜茎 (celery) | stalk | medium | 40 | USDA_food_portion | 169988 |
| 小葱 (scallion) | item | medium | 15 | USDA_food_portion | 170005 |
| 西兰花 (broccoli) | head | standard | 304 | project_count_convention | 170379 |
| 花菜 (cauliflower) | head | medium | 588 | USDA_food_portion | 169986 |
| 卷心菜 (cabbage) | head | medium | 908 | USDA_food_portion | 169975 |
| 罗马生菜 (romaine) | head | standard | 626 | USDA_food_portion | 169247 |
| 菠菜 (spinach) | bunch | standard | 340 | USDA_food_portion | 168462 |
| 芦笋 (asparagus) | spear | medium | 16 | USDA_food_portion | 168389 |
| 白蘑菇 (mushroom) | item | medium | 18 | USDA_food_portion | 169251 |
| 欧芹 (parsley) | sprig | standard | 1 | USDA_food_portion | 170416 |
| 香菜 (cilantro) | sprig | standard | 2.2222 | USDA_food_portion | 169997 |
| 柠檬 (lemon) | item | standard | 58 | USDA_food_portion | 167746 |
| 一个柠檬的汁 (lemon_juice) | item | standard | 48 | USDA_food_portion | 167747 |
| 青柠 (lime) | item | standard | 67 | USDA_food_portion | 168155 |
| 一个青柠的汁 (lime_juice) | item | standard | 44 | USDA_food_portion | 168156 |
| 牛油果 (avocado) | item | standard | 201 | USDA_food_portion | 171705 |
| 香蕉 (banana) | item | medium | 118 | USDA_food_portion | 173944 |
| 苹果 (apple) | item | medium | 182 | USDA_food_portion | 171688 |
| 去皮苹果 (apple_peeled) | item | medium | 161 | USDA_food_portion | 171689 |
| 橙子 (orange) | item | medium | 131 | USDA_food_portion | 169097 |
| 梨 (pear) | item | medium | 178 | USDA_food_portion | 169118 |
| 草莓 (strawberry) | item | medium | 12 | USDA_food_portion | 167762 |
| 猕猴桃 (kiwi) | item | standard | 69 | USDA_food_portion | 168153 |
| 生去皮去骨鸡胸肉 (chicken_breast) | item | standard | 272 | USDA_food_portion | 171077 |
| 生去皮鸡腿上腿肉 (chicken_thigh) | item | standard | 149 | USDA_food_portion | 173627 |
| 生去皮鸡小腿肉 (chicken_drumstick) | item | standard | 122 | USDA_food_portion | 173614 |
| 生培根片 (bacon) | slice | standard | 28 | USDA_food_portion | 168277 |
| 切达奶酪片 (cheddar) | slice | standard | 28 | USDA_food_portion | 173414 |
| 瑞士奶酪片 (swiss_cheese) | slice | standard | 28 | USDA_food_portion | 171251 |
| 白面包片 (white_bread) | slice | standard | 29 | USDA_food_portion | 174924 |
| 全麦面包片 (whole_wheat_bread) | slice | standard | 32 | USDA_food_portion | 172688 |

## Direct application

```bash
python scripts/build_count_standards.py
python scripts/check_count_standards.py
python scripts/apply_count_standards.py
python scripts/validate_count_standards.py data/processed/m5-data/count-standardized-<run-id>
```

The 52-rule definition is in `config/count_standards_v1.json`; the source-derived table is in `config/count_weight_standards.json`. The reusable converter is `meal_agent.count_standards.CountWeights`. No API/model is needed. Rebuilds from the same pinned USDA archive are byte-identical.

## Completed dataset application

Run: `data/processed/m5-data/count-standardized-20261203T024547732463Z`.

| Check | Count |
|---|---:|
| recipes_processed | 342,806 |
| ingredient_lines | 2,877,759 |
| count_lines_unresolved | 481,663 |
| recipes_with_count_estimates | 197,315 |
| recipes_with_core_count_estimates | 187,743 |
| recipes_all_core_direct_input_mass_before | 3,005 |
| recipes_all_core_input_mass_or_count_estimate_after | 8,218 |
| recipes_newly_complete_core_input_weight_evidence | 5,213 |
| count_lines_converted | 328,451 |
| core_count_lines_converted | 302,935 |
| count_lines_with_reference_nutrition_estimate | 325,729 |
| source_weight_overrides | 1,487 |
| project_convention_count_lines | 5,150 |

The full 342,806-recipe candidate dataset has been processed. 197,315 recipes have at least one count-weight estimate. This does not mean 197,315 complete nutritional recipes. The 8,218 recipes with major input-weight evidence still need input-form/profile checks; remaining recipes commonly contain volume measures or unsupported foods.

Twelve source-backed boundary tests passed, including source-weight precedence, fractional/dozen counts, food-specific units, cooked/bone-in exclusion and deterministic rebuilding. Full-output validation replayed every conversion, checked 326,964 default-weight equations and 1,302,916 reference-nutrient equations, reconciled counts and confirmed original facts plus active catalogs were unchanged.

## Next data stage

Food-specific cup/tablespoon-to-gram mappings and broader USDA food identity/form matching remain necessary. New candidate estimates have not been auto-promoted into the existing planner; the 100,000 fully qualified planning-recipe goal is still open.
