# Food-specific package and common-ingredient reference standards

Run date: 2026-12-02 (America/Los_Angeles). This is a reference-coverage release, not a production-qualified recipe release.

## Results

| Check | Count |
|---|---:|
| recipes_processed | 342,806 |
| ingredient_lines | 2,877,759 |
| new_nutrient_mapped_lines | 121,982 |
| new_count_lines | 37,878 |
| new_major_ingredient_lines | 96,258 |
| standard_package_count_estimates | 53,874 |
| project_count_convention_lines | 14,726 |
| explicit_count_weight_overrides | 36 |
| recipes_with_new_estimates | 97,127 |
| previous_all_major_reference_estimates | 3,118 |
| all_major_reference_estimates_after | 5,225 |
| newly_complete_major_reference_estimates | 2,107 |
| new_volume_lines | 63,341 |
| new_package_mass_lines | 3,991 |
| new_count_or_unit_unspecified_lines | 16,032 |
| newly_complete_with_default_package_counts | 886 |
| newly_complete_from_previous_single_missing_mapping | 1,848 |
| newly_complete_from_previous_multiple_missing_mappings | 259 |
| new_mass_lines | 740 |

Full major/high-impact input reference coverage increased from **3,118 to 5,225** independent recipe candidates, an increase of **2,107**. Of the newly complete candidates, **886 use at least one new default package/item-count estimate**. The others can still contain earlier reference estimates/defaults; none is automatically certified as author-exact or production-ready.

The new stage resolves 121,982 ingredient occurrences in 97,127 recipes. These are ingredient/partial-coverage counts, not complete-recipe counts. The 2,107 newly complete recipes include 1,848 previously missing one distinct food mapping and 259 previously missing multiple mappings.

## Weight precedence and interpretation

1. Keep source facts and all prior estimates immutable.
2. An explicit source gram/ounce package weight takes priority over an unspecified-package default.
3. For a supported food and package/item type only, use its recorded household count default if the source omitted size.
4. Mark default grams as estimates and retain the original package/item count. USDA reference portions are not claims about the source author's actual package.
5. Reject incompatible forms and ambiguous weight scopes: reduced-fat/diluted/ready-to-serve soup, family/large cans, unsupported jar/box sizes and alternatives are not silently normalized away.
6. One can never receives a universal weight. Unspecified pork-and-beans and tomato cans remain unresolved in this stage.

The generic mushroom-condensed-soup 305 g can is explicitly a **project convention** anchored to USDA cream-of-chicken packaging. The catalog stores its distinct supporting food/portion ID and never mislabels it as an official mushroom-can portion.

Fresh/soft crumbs use 45 g/cup; unspecified crumbs default to dry plain 108 g/cup; seasoned dry crumbs use 120 g/cup. Fresh is retained as a meaningful qualifier for crumbs. Panko is not silently substituted.

Unknown garlic salt/Dijon identities, butter-or-margarine alternatives and ambiguous bone-in meat inputs remain unresolved. Existing ordinary-seasoning omission rules are unchanged; no qualification threshold was relaxed.

## Versioned rules

| Rule | Reference food | Household volume / mass | Package/item default | Assumption |
|---|---|---|---|
| tomato_soup_default_condensed | [Soup, tomato, canned, condensed](https://fdc.nal.usda.gov/food-details/172882/nutrients) | Explicit input mass only | can: 294 g; USDA_food_portion_default | Bare tomato soup defaults to canned condensed soup. Bare can uses the USDA 294 g can reference, not an observed package size. Ready-to-serve/diluted variants are excluded. |
| cream_mushroom_can | [Soup, cream of mushroom, canned, condensed](https://fdc.nal.usda.gov/food-details/171155/nutrients) | cup: 252 g (portion 88082) | can: 305 g; project_food_package_convention | Bare cream of mushroom soup defaults to undiluted condensed soup. Unspecified can uses a PROJECT 305 g condensed-soup package convention borrowed from a USDA cream-of-chicken can; this is not a USDA mushroom-can portion. |
| campbells_cream_mushroom | [CAMPBELL'S, Cream of Mushroom Soup, condensed](https://fdc.nal.usda.gov/food-details/172901/nutrients) | cup: 258 g (portion 91657) | can: 305 g; project_food_package_convention | Named Campbell cream-of-mushroom reference; unspecified can still uses the separately labeled PROJECT 305 g condensed-soup convention. |
| cream_chicken_can | [Soup, cream of chicken, canned, condensed](https://fdc.nal.usda.gov/food-details/171146/nutrients) | cup: 252 g (portion 88064) | can: 305 g; USDA_food_portion_default | Unspecified can defaults to the USDA 305 g condensed cream-of-chicken can; not measured source content. |
| cream_celery_can | [Soup, cream of celery, canned, condensed](https://fdc.nal.usda.gov/food-details/171540/nutrients) | cup: 252 g (portion 88955) | can: 305 g; USDA_food_portion_default | Undiluted condensed celery soup; unspecified can uses USDA 305 g can reference. |
| onion_soup_condensed | [Soup, onion, canned, condensed](https://fdc.nal.usda.gov/food-details/171551/nutrients) | cup: 246 g (portion 88973) | can: 298 g; USDA_food_portion_default | Undiluted canned onion soup; unspecified can uses USDA 298 g reference. Bare onion soup and French onion soup remain unresolved. |
| cream_onion_can | [Soup, cream of onion, canned, condensed](https://fdc.nal.usda.gov/food-details/171552/nutrients) | cup: 252 g (portion 88975) | can: 305 g; USDA_food_portion_default | Bare cream of onion soup defaults to condensed; unspecified can uses USDA 305 g reference. |
| dry_onion_mix_packet | [Soup, onion, dry, mix](https://fdc.nal.usda.gov/food-details/171165/nutrients) | tablespoon: 15/2 g (portion 88100) | packet: 39 g; USDA_food_portion_default | Dry mix only. An explicitly named packet/envelope defaults to USDA 39 g packet; a generic package or box without size is not treated as one packet. |
| breadcrumbs_default_dry | [Bread, crumbs, dry, grated, plain](https://fdc.nal.usda.gov/food-details/174928/nutrients) | cup: 108 g (portion 95194) | No unspecified-package size | Unspecified bread crumbs default to dry plain crumbs; soft/seasoned/panko forms are not substituted. |
| breadcrumbs_soft | [Bread, white, commercially prepared (includes soft bread crumbs)](https://fdc.nal.usda.gov/food-details/174924/nutrients) | cup: 45 g (portion 95171) | No unspecified-package size | Soft commercial white-bread crumbs reference; 45 g/cup, not dry crumbs. |
| breadcrumbs_seasoned | [Bread, crumbs, dry, grated, seasoned](https://fdc.nal.usda.gov/food-details/172806/nutrients) | cup: 120 g (portion 91444) | No unspecified-package size | USDA dry seasoned crumbs reference; not a claim of source seasoning composition. |
| parmesan_default_grated | [Cheese, parmesan, grated](https://fdc.nal.usda.gov/food-details/171247/nutrients) | cup: 100 g (portion 88261); tablespoon: 5 g (portion 88262) | No unspecified-package size | Unspecified Parmesan defaults to grated for household volume; shredded/hard-piece forms retain distinct identities. |
| parmesan_shredded | [Cheese, parmesan, shredded](https://fdc.nal.usda.gov/food-details/173431/nutrients) | tablespoon: 5 g (portion 92515) | No unspecified-package size | Food-specific USDA reference; no incompatible preparation state is removed. |
| celery_seed | [Spices, celery seed](https://fdc.nal.usda.gov/food-details/170920/nutrients) | teaspoon: 2 g (portion 87538); tablespoon: 13/2 g (portion 87539) | No unspecified-package size | Food-specific USDA reference; no incompatible preparation state is removed. |
| poultry_seasoning | [Spices, poultry seasoning](https://fdc.nal.usda.gov/food-details/171331/nutrients) | teaspoon: 3/2 g (portion 88451); tablespoon: 22/5 g (portion 88452) | No unspecified-package size | Food-specific USDA reference; no incompatible preparation state is removed. |
| garlic_powder | [Spices, garlic powder](https://fdc.nal.usda.gov/food-details/171325/nutrients) | teaspoon: 31/10 g (portion 88439); tablespoon: 97/10 g (portion 88440) | No unspecified-package size | Food-specific USDA reference; no incompatible preparation state is removed. |
| onion_powder | [Spices, onion powder](https://fdc.nal.usda.gov/food-details/171327/nutrients) | teaspoon: 12/5 g (portion 88443); tablespoon: 69/10 g (portion 88444) | No unspecified-package size | Food-specific USDA reference; no incompatible preparation state is removed. |
| paprika | [Spices, paprika](https://fdc.nal.usda.gov/food-details/171329/nutrients) | teaspoon: 23/10 g (portion 88447); tablespoon: 34/5 g (portion 88448) | No unspecified-package size | Food-specific USDA reference; no incompatible preparation state is removed. |
| vanilla_extract | [Vanilla extract](https://fdc.nal.usda.gov/food-details/173471/nutrients) | cup: 208 g (portion 92605); teaspoon: 21/5 g (portion 92603); tablespoon: 13 g (portion 92604) | No unspecified-package size | Bare vanilla defaults to vanilla extract, not vanilla bean, powder or artificial extract. |
| baking_soda | [Leavening agents, baking soda](https://fdc.nal.usda.gov/food-details/175040/nutrients) | teaspoon: 23/5 g (portion 95484) | No unspecified-package size | Food-specific USDA reference; no incompatible preparation state is removed. |
| raisins_loose | [Raisins, dark, seedless (Includes foods for USDA's Food Distribution Program)](https://fdc.nal.usda.gov/food-details/168165/nutrients) | cup: 145 g (portion 82588) | No unspecified-package size | Bare raisins default to dark seedless loose/unpacked; packed and golden remain separate. |
| raisins_packed | [Raisins, dark, seedless (Includes foods for USDA's Food Distribution Program)](https://fdc.nal.usda.gov/food-details/168165/nutrients) | cup: 165 g (portion 82587) | No unspecified-package size | Food-specific USDA reference; no incompatible preparation state is removed. |
| raisins_golden | [Raisins, golden, seedless](https://fdc.nal.usda.gov/food-details/168164/nutrients) | cup: 145 g (portion 82586) | No unspecified-package size | Golden seedless unpacked reference; explicit packed variants remain separate. |
| pork_beans | [Beans, baked, canned, with pork and tomato sauce](https://fdc.nal.usda.gov/food-details/173733/nutrients) | cup: 246 g (portion 93197) | No unspecified-package size | Pork-and-beans uses canned beans with pork and tomato sauce. Explicit package weights may be used as sold; an unspecified can size remains unresolved. |
| tomato_juice | [Tomato juice, canned, with salt added](https://fdc.nal.usda.gov/food-details/170458/nutrients) | cup: 243 g (portion 86694) | No unspecified-package size | Salted canned tomato juice reference; low-sodium/unsalted variants not substituted. |
| tomato_juice_unsalted | [Tomato juice, canned, without salt added](https://fdc.nal.usda.gov/food-details/170545/nutrients) | cup: 243 g (portion 86828) | No unspecified-package size | Food-specific USDA reference; no incompatible preparation state is removed. |
| orange_juice | [Orange juice, raw (Includes foods for USDA's Food Distribution Program)](https://fdc.nal.usda.gov/food-details/169098/nutrients) | cup: 248 g (portion 84231); fluid_ounce: 31 g (portion 84232) | No unspecified-package size | Ready-to-drink raw orange juice reference; frozen/concentrated forms are excluded. |
| shortening | [Shortening, household, soybean (partially hydrogenated)-cottonseed (partially hydrogenated)](https://fdc.nal.usda.gov/food-details/171011/nutrients) | cup: 205 g (portion 87764); tablespoon: 64/5 g (portion 87763) | No unspecified-package size | Household soybean/cottonseed shortening reference; not lard or butter. |
| butter_stick | [Butter, salted](https://fdc.nal.usda.gov/food-details/173410/nutrients) | Explicit input mass only | stick: 113 g; USDA_food_portion_default | Raw recipe stick means a standard US USDA 113 g salted-butter stick. Explicit source weights take priority; tablespoon/cup butter estimates from previous releases remain untouched. |
| margarine_stick | [Margarine, regular, hard, soybean (hydrogenated)](https://fdc.nal.usda.gov/food-details/171018/nutrients) | Explicit input mass only | stick: 113 g; USDA_food_portion_default | Standard USDA 113 g hard soybean-margarine stick reference, not a reduced-fat spread. Earlier margarine volume estimates remain unchanged. |
| chicken_bouillon_cube | [Soup, chicken broth cubes, dry](https://fdc.nal.usda.gov/food-details/171563/nutrients) | Explicit input mass only | cube: 24/5 g; USDA_food_portion_default | Dry chicken broth cube default 4.8 g per USDA cube; brands/sizes may differ. No generic cube or beef/vegetable cube substitution. |

## Reproduction

Continue from the pinned preceding 87-rule expansion:

```sh
python scripts/run_package_food_standards.py
```

When the preceding expansion was rebuilt in another directory:

```sh
python scripts/run_package_food_standards.py --input-dir <preceding-expansion-folder>
```

The input gzip SHA256 is pinned in the new definition, and the input manifest and validation must also pass. A same-count but different dataset is rejected. The new run writes a fresh directory; no earlier release is replaced.

After a fresh base raw-to-volume replay, this command rebuilds the 87-rule expansion and then this stage:

```sh
# Run inside the isolated replay workspace with the verified data environment active:
python scripts/run_package_food_standards.py --from-base
```

The earlier raw pipeline itself is documented in [data-reproduction.md](data-reproduction.md). Its 865 expected count is the frozen base; the 3,118 count belongs to the next stage, and 5,225 to this stage. These versions are intentionally retained. The base raw pipeline was not rerun unnecessarily for this incremental change.

## Verification and review

Nine boundary tests passed, including explicit-weight overrides, fractional sticks, food/form separation and unsupported package sizes. Full validation compared all 342,806 records, replayed 121,982 estimates and checked 487,928 nutrient equations. All source facts, previous estimates and original active-catalog hashes were preserved.

Output: `data/processed/m5-data/package-standardized-20261203T041735261685Z`. Its manifest contains the source/implementation snapshots and validation receipt. No model calls, source rewriting, recipe activation or GitHub upload was performed.

A separate deterministic 100-record sample of the 2,107 newly complete recipes is prepared at `data/processed/m5-data/package-food-review-20261203T041735261685Z/`. Labels remain blank; no empirical accuracy result or independent quality approval is claimed. Rebuild the sample with:

```sh
python scripts/prepare_package_food_review.py <package-stage-output> --output-dir <new-review-directory>
```

## Next gaps

| Exact normalized missing food | Potential single-mapping completions |
|---|---:|
| chops pork | 248 |
| hamburger | 178 |
| rice | 153 |
| dijon mustard | 146 |
| chicken wings | 135 |
| garlic salt | 129 |
| mashed potatoes sweet | 116 |
| minced onion | 111 |
| grated onion | 110 |
| chicken | 96 |
| tomatoes | 90 |
| sausage | 89 |
| cheese grated | 85 |
| grated zucchini | 85 |
| chicken cut up | 82 |

These are prioritization counts, not promises that a single profile or density can legitimately resolve every occurrence. Remaining work includes raw/cooked and edible-form evidence, scalable food-name normalization, Western meal screening, near-duplicate control and independent accuracy review. The 100,000 fully qualified recipe goal remains incomplete; the active app still uses its separate existing recipe release.
