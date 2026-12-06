#!/usr/bin/env bash
# Run ONLY after explicitly starting the VM. Without --apply this only prints a plan.
set -euo pipefail
cd "$(dirname "$0")/.."
if [[ "${1:-}" != "--apply" ]]; then
  echo 'Plan: check Linux/NVIDIA; install pinned uv/Python/Ollama locally; verify data; build runtime DB.'
  echo 'No cloud resources are created or started. On the running VM: bash deploy/bootstrap_linux.sh --apply'
  exit 0
fi
[[ "$(uname -s)" == Linux && "$(uname -m)" == x86_64 ]] || { echo 'Linux x86_64 only'; exit 1; }
[[ ! -e .env && ! -e .streamlit/secrets.toml ]] || { echo 'Use a clean deployment checkout without private environment files'; exit 1; }
for tool in python3 curl tar zstd nvidia-smi; do command -v "$tool" >/dev/null || { echo "Missing prerequisite: $tool (see deploy/README.md)"; exit 1; }; done
nvidia-smi --query-gpu=name,driver_version,memory.total --format=csv
mkdir -p data/models/gcp-tools data/models/ollama-runtime
python3 - <<'PY'
import hashlib, json, subprocess, urllib.request
from pathlib import Path
config = json.loads(Path('deploy/gcp-target.json').read_text())
for kind, dest in [('uv', Path('data/models/gcp-tools/uv.tar.gz')),
                   ('ollama', Path('data/models/gcp-tools/ollama.tar.zst'))]:
    if not dest.exists():
        part = dest.with_suffix('.part')
        with urllib.request.urlopen(config[kind + '_url'], timeout=90) as response, part.open('wb') as target:
            while chunk := response.read(1024*1024): target.write(chunk)
        part.replace(dest)
    sha = hashlib.sha256()
    with dest.open('rb') as source:
        while chunk := source.read(1024*1024): sha.update(chunk)
    if sha.hexdigest() != config[kind + '_sha256']: raise SystemExit(kind + ' checksum mismatch')
    if kind == 'ollama' and dest.stat().st_size != config['ollama_bytes']: raise SystemExit('Ollama size mismatch')
    runtime = Path('data/models/ollama-runtime/v0.40.21-linux') if kind == 'ollama' else Path('data/models/gcp-tools')
    runtime.mkdir(parents=True, exist_ok=True)
    # Checksum-verified official archives only, extracted as the unprivileged deployment user.
    subprocess.run(['tar', '-xf', str(dest), '-C', str(runtime)], check=True)
PY
UV="$PWD/data/models/gcp-tools/uv-x86_64-unknown-linux-gnu/uv"
export UV_PYTHON_INSTALL_DIR="$PWD/data/models/gcp-tools/python"
"$UV" python install 3.12.4
"$UV" venv --python 3.12.4 .venv-langgraph
"$UV" pip sync --python .venv-langgraph/bin/python requirements-langgraph-lock.txt
.venv-langgraph/bin/python deploy/data_assets.py --unpack
.venv-langgraph/bin/python - <<'PY'
import json, sys
sys.path.insert(0, 'scripts')
from setup_local_model import install_frozen_model
from pathlib import Path
install_frozen_model(json.loads(Path('config/local-model-m1.json').read_text()))
PY
.venv-langgraph/bin/python scripts/build_planning_runtime.py --release data/delivery/mealplan-100k-v1
echo 'Bootstrap complete. No services have been started. Next: python deploy/install_services.py --apply'
