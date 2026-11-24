"""Download the public USDA SR Legacy reference archive without an API key."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import tempfile
from urllib.request import Request, urlopen
import zipfile

ROOT = Path(__file__).resolve().parents[1]
URL = "https://fdc.nal.usda.gov/fdc-datasets/FoodData_Central_sr_legacy_food_json_2018-04.zip"


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--output", type=Path, default=ROOT / "data/raw/diet-data-check/usda_sr_legacy_2018_04.zip")
    args = p.parse_args()
    if args.output.exists():
        p.error("Reference archive already exists; no existing data was replaced")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".download-sr-", dir=args.output.parent) as tmp:
        downloaded = Path(tmp) / "source.zip"
        size, digest = 0, hashlib.sha256()
        with urlopen(Request(URL, headers={"User-Agent": "MealPlanCourseDataAudit/1.0"}), timeout=45) as response, downloaded.open("wb") as f:
            while chunk := response.read(1024 * 1024):
                size += len(chunk)
                if size > 30_000_000:
                    raise ValueError("Unexpected archive size; download stopped")
                f.write(chunk)
                digest.update(chunk)
        with zipfile.ZipFile(downloaded) as archive:
            member = next(n for n in archive.namelist() if n.endswith(".json"))
            rows = json.loads(archive.read(member))["SRLegacyFoods"]
            if len(rows) != 7793 or len({r["fdcId"] for r in rows}) != len(rows):
                raise ValueError("Unexpected SR Legacy release contents")
        os.replace(downloaded, args.output)
    print(json.dumps({"output": str(args.output), "source_url": URL, "records": len(rows), "bytes": size, "sha256": digest.hexdigest()}, indent=2))


if __name__ == "__main__":
    main()
