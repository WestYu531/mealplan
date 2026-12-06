"""Read-only GCP readiness report. Never enables APIs or changes resources."""
import argparse
import json
import subprocess
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def commands(target):
    common = ["--project=" + target["project"], "--quiet", "--format=json"]
    return {
        "global": ["gcloud", "compute", "project-info", "describe", *common],
        "region": ["gcloud", "compute", "regions", "describe", target["zone"].rsplit("-", 1)[0], *common],
        "instances": ["gcloud", "compute", "instances", "list", *common],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--plan", action="store_true", help="Print read-only commands without contacting GCP")
    args = parser.parse_args()
    target = json.loads((ROOT / "deploy/gcp-target.json").read_text())
    calls = commands(target)
    if args.plan:
        print(json.dumps(calls, indent=2)); return
    raw = {name: json.loads(subprocess.check_output(cmd, timeout=90)) for name, cmd in calls.items()}
    relevant = lambda data: [q for q in data.get("quotas", []) if q["metric"] in
                            {"GPUS_ALL_REGIONS", "NVIDIA_L4_GPUS", "G2_CPUS", "CPUS"}]
    report = {
        "checked_at_utc": datetime.now(timezone.utc).isoformat(), "project": target["project"],
        "region": target["zone"].rsplit("-", 1)[0], "global_quotas": relevant(raw["global"]),
        "regional_quotas": relevant(raw["region"]), "cloud_mutations": 0,
        "instances": [{"name": vm["name"], "status": vm["status"],
                       "zone": vm["zone"].rsplit("/", 1)[-1],
                       "machine": vm["machineType"].rsplit("/", 1)[-1],
                       "gpus": [{"type": gpu["acceleratorType"].rsplit("/", 1)[-1],
                                 "count": gpu["acceleratorCount"]} for gpu in vm.get("guestAccelerators", [])]}
                      for vm in raw["instances"]],
        "caveat": "Quota is not a capacity reservation. Driver, Linux packages and live inference remain untested."
    }
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
