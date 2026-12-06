# 100,000-recipe delivery

Status: complete for the agreed project-estimate data contract. This is a data release, not a claim of clinical nutrition precision or completion of the whole application.

- Canonical package: `data/delivery/mealplan-100k-v1/`.
- Distinct original source recipes: **100,000**. No portion variants or ingredient mappings are counted as extra recipes.
- Preserved English-corpus recipe text, original ingredient lists, methods, source URLs, stable source IDs and corpus-row hashes.
- Mapped nutrition inputs: **630,623**. Calories, protein, fat and carbohydrates come from the pinned USDA reference; source quantities, household conversions and project estimates remain separate.
- Original corpus rows verified: **100,000**. Nutrient equations checked: **2,522,492**.
- Final retained/replacement semantic sample: **300/300 passed** after corrections and quarantine. Earlier failed/incomplete rounds are retained. This curated sample does not establish an unbiased population error rate.
- Full 100,000-record reconstruction: **byte-identical**. Dataset SHA256: `bdf3e988c5a965e4627c10a692121cda53b7d04cc492a68a048af5c2a0904a10`.
- Total external-call estimated charges/reservations: **$14.923474**, within the authorized $15 ceiling. Unknown-billing reservations remain charged to the budget.

## Files and teacher reproduction

See the package `README.md`, `data-report.html`, `quality-report.json`, `frozen-annotations.jsonl.gz`, `usda-used-foods.json`, `manifest.json` and `reproduction-result.json`. A teacher needs the package and the pinned original RecipeNLG CSV; Python 3.10+ standard library is sufficient:

```sh
python rebuild.py --package . --source /path/to/RecipeNLG_dataset.csv --output rebuilt.jsonl.gz
```

The command reattaches the original text and recomputes all macro values using frozen annotations and USDA values. It does not call a model or require cloud credentials. RecipeNLG's non-commercial research/education access terms apply; recipients must agree to those terms.

## Interpretation limits

Counts, nominal packages, density, edible yields, food reference variants and a bounded missing minor quantity can be project estimates. Ordinary omitted seasonings are not assumed to have zero nutrients. Exact author servings, measured cooked yields, sodium and micronutrient goals are not established. Source language is the English corpus with a Latin-script heuristic; live availability of every original external website has not been verified. Recipes cover meal components and are not all complete, nutritionally balanced lunches by themselves.
