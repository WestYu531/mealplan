# Source recovery and review gates

Run from the project root after installing `requirements-data.txt`:

```sh
python scripts/audit_recipe_sources.py --sample-size 200 --seed 6120 --fetch-sources --output-dir data/processed/source-audit/seed-6120-n200-v1
```

Omit `--fetch-sources` for an offline structural audit. The script uses seeded
reservoir sampling without replacement over the entire lunch candidate file,
records its SHA-256, and audits all selected records rather than replacing
unavailable pages with easier examples. Reusing the same output directory is
allowed only for the same input hash, seed, sample size and audit version.
Successful or failed source checks are cached; use a new folder to recheck pages.

Public Food.com Recipe JSON-LD is checked against the selected recipe ID in the
final URL and exact normalized title. The robots policy is checked first. Two
workers fetch public pages without credentials, retries or access workarounds.
Only relevant ingredient/yield/nutrition metadata and provenance are retained;
review text, author information, images and full HTML are not copied into the
review dataset. Raw source files and all existing retrieval indexes stay intact.

## Outputs (ignored by Git)

- `manifest.json`: reproducibility settings and source file hash.
- `sample.json`: the original selected cleaned records.
- `source-cache/*.json`: source ingredient lines, yield and nutrient metadata,
  page hash, URL and retrieval timestamp, or an explicit failure status.
- `audit-results.json`: per-record local flags, source evidence and disposition.
- `audit-summary.json` / `audit-report.md`: population field counts, sample
  recovery counts and explicit limitations.
- `source-recovered-candidates.parquet`: recovered source lines and metadata,
  excluding explicit non-meal titles, with review and calculation gates intact.
- `review-worksheet.csv`: blank human decisions, never auto-labelled as reviewed.

## Gates

1. Existing local data supports retrieval only: numeric arrays without units
   cannot be paired or converted safely when lengths differ.
2. Source ingredient lines recovered means complete strings were obtained from
   the matching page. It does not certify ingredient completeness or food safety.
3. Exact mass quantities may be parsed, including standard ounce/pound mass
   conversion. Cups, teaspoons, item counts, packages, optional alternatives and
   ranges stay unresolved. No density, package mass or edible yield is inferred.
4. Servings must be an exact count. A yield of "2 cups" or "3–4 servings" is
   not silently turned into a serving count. Nutrition remains source values
   with an unverified serving basis.
5. Human review must check every ingredient, quantity, raw/cooked edible basis,
   source nutrition basis and precise USDA food mapping before promotion.
   Recipe-level cooking and suitability review remains a separate requirement.

Nothing in this audit is automatically added to `data/verified/quantified_catalog.json`.
The existing 10 prototype recipes are separate from this sample. Counts of source
recovery must not be presented as an accuracy rate or extrapolated into the total
number of recipes that will eventually be accurate. Unavailable sources remain
unresolved rather than being labelled bad recipes. Heuristic omission cues and
non-meal title rules are review aids, not manual truth labels.
