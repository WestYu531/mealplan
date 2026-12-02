"""Publish the Western catalog separately; preserve the original catalog/plans."""
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from meal_agent.western_catalog import adapt_western_dataset
from meal_agent.storage import save_session
from check_western_data import audit_project
from meal_agent.quantified import load_catalog


def activate(root=ROOT):
    root = Path(root)
    active = root / 'data/verified/western_catalog.json'
    if active.exists() and json.loads(active.read_text()).get('m5_release'):
        raise ValueError('M5 is active. Rebuild both catalog and preparation library with scripts/build_m5_release.py --activate; the older builder cannot downgrade this pair.')
    report, options = audit_project(root)
    if not report['activation_allowed']:
        raise ValueError('Western data gate blocked activation. Run python scripts/check_western_data.py --overwrite to inspect the report. Existing catalogs are retained.')
    dataset = json.loads((root / "data/processed/western-recipes-en-v1/dataset.json").read_text())
    if dataset.get('dataset_sha256') != report['dataset_sha256']:
        raise ValueError('Dataset changed during activation; run the audit again.')
    catalog = adapt_western_dataset(dataset)
    from meal_agent.complete_lunch import enable_composition
    catalog = enable_composition(catalog,options['planning_policy'],report['staple_components'])
    if (root/'config/catalog_expansion_v2/release.json').exists():
        from meal_agent.catalog_expansion import load_expansion_inputs,expand_catalog
        catalog=expand_catalog(catalog,*load_expansion_inputs(root))
    destination = root / "data/verified/western_catalog.json"
    if destination.exists():
        previous = load_catalog(destination)
        if previous['catalog_sha256'] != catalog['catalog_sha256']:
            archive = destination.parent / 'catalog-archive' / (previous['catalog_sha256'] + '.json')
            if archive.exists():
                if load_catalog(archive) != previous:
                    raise ValueError('Archived catalog conflict; existing files retained.')
            else:
                save_session(archive, previous)
    save_session(destination, catalog)
    return destination, catalog


def main():
    destination, catalog = activate()
    print(json.dumps({"recipes": len(catalog["recipes"]), "foods": len(catalog["foods"]), "output": str(destination), "catalog_sha256": catalog["catalog_sha256"]}))


if __name__ == "__main__":
    main()
