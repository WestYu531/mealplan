# Reproducing the planning-data pipeline

This pipeline rebuilds candidate data and its coverage evidence from five pinned
raw files. It does not promote the resulting recipes into the application or
certify 100,000 nutrition-ready Western lunches.

## Environment

Use Python 3.12 from the project root:

```sh
python3.12 -m venv .venv-data
source .venv-data/bin/activate
python -m pip install -r requirements-data.txt
python scripts/check_data_reproduction.py
python scripts/reproduce_planning_data.py plan
python scripts/reproduce_planning_data.py preflight
```

The versions in `requirements-data.txt` match the locally verified data environment.
A local replay using this environment is distinct from a new machine installing
those packages for the first time. The run receipt records which was tested.

## Raw inputs

`config/data_reproduction_v1.json` pins the exact paths, file sizes and SHA256
checksums for all inputs. A different source version fails validation instead of
silently producing a different result.

| Input | Acquisition | Purpose |
|---|---|---|
| Food.com `recipes.parquet` | [Kaggle source](https://www.kaggle.com/datasets/irkaal/foodcom-recipes-and-reviews); download the Parquet file manually into `data/raw/diet-data-check/recipes.parquet` | Same-source recipe and yield comparison |
| Allrecipes `recipe.csv` | Fixed Hugging Face repository revision in the manifest | Same-source comparison and historical candidate audit |
| Culinary `dataset.csv` | Fixed [Zenodo record 15169428](https://zenodo.org/records/15169428) | Same-source comparison and historical candidate audit |
| RecipeNLG CSV | Fixed third-party Hugging Face mirror revision in `config/recipenlg_source_policy.json` | Complete source recipe text, instructions and batch candidates |
| USDA SR Legacy JSON ZIP | Fixed official archive linked in the manifest | Item/volume household weights and reference nutrient profiles |

Food.com may require the teacher to sign into Kaggle. This runner does not handle
account credentials. If Kaggle supplies a different file version, use the pinned
original file through an authorized course distribution, or explicitly revise
and re-audit the release; do not disable the checksum.

RecipeNLG's pinned file is a third-party mirror. Equality with the original
authors' archive has not been independently established. Source research and
education terms and recipe attribution remain applicable. This pipeline does
not establish public redistribution rights for a source-text bundle.

The raw files total **2,661,262,339 bytes**. Allow at least **15 GB free disk** for
copies, intermediate indexes, normalized outputs and logs. Processing time depends
on hardware; use the timestamps in `run.json` rather than a promised fixed duration.
No model API key, Google Cloud VM or paid LLM call is required for this data stage.

## Full replay

When all raw inputs are present and verified:

```sh
python scripts/reproduce_planning_data.py run
```

To download missing public inputs as part of the run, first place the Food.com
Parquet file at its required path, then run:

```sh
python scripts/reproduce_planning_data.py run --download-missing
```

RecipeNLG uses the existing resumable range downloader. The smaller public inputs
use bounded downloads with full checksum validation. A cached local file with the
wrong checksum is not replaced. Source availability may change; the receipt
distinguishes actual downloads from verified local raw-cache copies.

Each run creates a **new isolated workspace** under
`data/processed/m5-data/raw-reproduction-<UTC timestamp>/workspace/`. It starts
without processed datasets. Source/config/scripts are snapshotted, verified raw
inputs are separately copied, and the following stages run in order:

1. Rebuild the complete Food.com clean corpus and analysis.
2. Rebuild Allrecipes candidate evidence.
3. Audit and source/content-deduplicate full RecipeNLG.
4. Rebuild the earlier Allrecipes/Culinary candidate IDs from raw inputs.
5. Validate the RecipeNLG audit and the historical 83,942-ID union.
6. Recover units and check source recipe variants; validate the result.
7. Materialize recipe batches; validate against the raw CSV.
8. Build and apply item-weight standards; validate the result.
9. Build and apply food-specific volume/nutrient standards; validate the result.
10. Reconcile the historical candidate cohort and rank the remaining mapping gaps.

The dated subfolder names inside the workspace are fixed dependency labels from
the original policies, not claims that the new run happened on those dates. The
outer run directory and receipt contain the actual execution timestamps.

Small `data/verified` protection fixtures exist only inside the isolated workspace
because the legacy audit tools hash those paths to prove non-activation. They are
explicitly marked as fixtures, contain no recipes and are not application catalogs.
The original application's catalog and saved plans are not used or modified.

The runner stops on the first error, preserves its logs and marks `run.json` as
failed. It refuses to overwrite a previous workspace. Fix the cause and create a
new run; there is no silent skip or success-on-partial-data behavior.

## What to compare

`run.json` records source and implementation hashes, package versions, every stage,
log hashes and final counts. Individual stage manifests and validation files
contain the detailed checks. The runner requires these semantic counts:

| Check | Expected |
|---|---:|
| Historical source-ID candidate union | 83,942 |
| Current materialized recipe batches | 342,806 |
| Ingredient lines converted with item standards | 328,451 |
| Ingredient lines converted with volume standards | 548,193 |
| Direct-weight ingredient lines newly nutrient-matched | 14,646 |
| Current batches with all major/high-impact nutrient reference estimates | 865 |

Per-row estimated values and source text are preserved and checked by the stage
validators. Some reports include timestamps, absolute execution paths, protected
fixture hashes or serialized database details. Whole-directory byte identity
across machines is therefore not promised. Semantic record identities, conversion
values and required counts are the reproducibility contract.

**865 is an estimate-coverage count, not a production-qualified recipe count.**
The historical 83,942 count used different screening rules and is not a subset
claim about the current batch release. Review the reconciliation report before
comparing these numbers. Western meal suitability, near duplicates and independent
mapping accuracy still require evaluation.

## Teacher demonstration versus raw reproduction

For a demonstration, the app currently uses its separate 50-recipe active release.
The 342,806-candidate data pipeline does not automatically change that release.
A future submitted processed-data bundle should carry its manifest, source
attributions, standard versions and checksum, and be distributed through a
permitted course storage link. Such a hosted bundle/link has **not** been published
by this work. The raw replay above remains the transparent route to regenerate
the candidate data; do not tell the teacher that ignored local files are in GitHub.

## Completed local raw-data replay (2026-12-02, Los Angeles)

Run receipt: `data/processed/m5-data/raw-reproduction-20261203T033702478603Z/run.json`. All 16 stages passed in approximately 15.0 minutes on the existing local data environment. This is an observed run duration, not a hardware-independent guarantee.

All five raw inputs were separately copied from their checksum-verified cache; no processed datasets were seeded. Fresh preprocessing reproduced all expected counts, including the historical 83,942 IDs, 342,806 batches and 865 complete-major-reference candidates. The rebuilt batch, count-standardized and volume-standardized compressed datasets also have the exact same SHA256 values as the original local releases. Per-ID historical disposition counts are identical. The original active-catalog hashes are unchanged. Detailed comparison: `data/processed/m5-data/raw-reproduction-20261203T033702478603Z/baseline-comparison.json`.

This validates the complete raw-to-processed replay with the current code and installed Python dependencies. A new-machine package installation, independent human accuracy review, and fresh public-network download of every source were not tested in this run. No processed-data bundle was hosted and these local code changes have not been pushed to GitHub.

## Incremental reference expansion (2026-12-02)

The v1 865-record coverage count above remains a frozen baseline. An additional source-preserving stage added 87 food/form rules and increased full major-input reference coverage to 3,118 candidates (+2,253). It also produced a new remaining-gap ranking and an unlabeled 100-record review packet. This does not certify 3,118 high-quality Western planning recipes. See [incremental standards, validation and reproduction](nutrition-expansion.md).

## Food-specific packaging and ingredient stage (2026-12-02)

A further 31-rule stage preserved all previous records and raised complete major-input reference coverage from 3,118 to 5,225 candidates (+2,107). Of the newly complete candidates, 886 use new explicitly labeled default package/item-count weights. This remains reference coverage, not final quality approval or production activation. See [package standards, full validation and repeatable commands](package-food-standards.md).
