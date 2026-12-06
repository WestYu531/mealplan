"""Install a checksum-verified macOS runtime, then pull/check the pinned model.

No Homebrew, administrator access, system PATH modification or cloud inference.
Start serve_local_model.py in another terminal before the model step.
"""
import argparse
import hashlib
import json
import os
import platform
import re
import tarfile
import tempfile
from pathlib import Path
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parents[1]


def verified_blob(path, url, checksum, size):
    if path.exists():
        with path.open("rb") as source:
            valid = path.stat().st_size == size and hashlib.file_digest(source, "sha256").hexdigest() == checksum
        if not valid:
            raise ValueError("Existing model blob failed integrity checks; preserve it for inspection: " + path.name)
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".part")
    digest = hashlib.sha256(); count = 0
    with urlopen(url, timeout=60) as response, temporary.open("wb") as target:
        while chunk := response.read(1024 * 1024):
            target.write(chunk); digest.update(chunk); count += len(chunk)
    if count != size or digest.hexdigest() != checksum:
        raise ValueError("Downloaded blob failed checksum/size checks; no model manifest was published")
    temporary.replace(path)


def install_frozen_model(config):
    raw = (ROOT / config["frozen_manifest"]).read_bytes()
    if hashlib.sha256(raw).hexdigest() != config["model_digest"]:
        raise ValueError("Frozen model manifest digest mismatch")
    manifest = json.loads(raw)
    storage = ROOT / "data/models/ollama"
    for blob in [manifest["config"], *manifest["layers"]]:
        digest = blob["digest"]
        if not re.fullmatch(r"sha256:[0-9a-f]{64}", digest) or type(blob["size"]) is not int or blob["size"] <= 0:
            raise ValueError("Invalid frozen blob metadata")
        print("Verifying/downloading pinned blob:", digest, flush=True)
        verified_blob(storage / "blobs" / digest.replace(":", "-"),
                      "https://registry.ollama.ai/v2/library/qwen3/blobs/" + digest,
                      digest.split(":")[1], blob["size"])
    # Layout belongs to the pinned Ollama version; no mutable registry tag is used.
    target = storage / "manifests/registry.ollama.ai/library" / config["served_model"] / "latest"
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.exists() and target.read_bytes() != raw:
        backup = ROOT / "data/processed/local-model-m1/previous-alias-manifest.json"
        backup.parent.mkdir(parents=True, exist_ok=True)
        if not backup.exists(): backup.write_bytes(target.read_bytes())
    temporary = target.with_suffix(".tmp"); temporary.write_bytes(raw); temporary.replace(target)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--runtime-only", action="store_true")
    args = parser.parse_args()
    config = json.loads((ROOT / "config/local-model-m1.json").read_text())
    if platform.system() != "Darwin":
        raise SystemExit("This M1 installer is for macOS. GCP installation belongs to M5.")
    runtime = ROOT / "data/models/ollama-runtime" / ("v" + config["runtime_version"])
    runtime.mkdir(parents=True, exist_ok=True)
    archive = runtime / "ollama-darwin.tgz"
    if not archive.exists():
        print("Downloading pinned Ollama runtime…", flush=True)
        temporary = archive.with_suffix(".part")
        with urlopen(config["macos_archive_url"], timeout=60) as response, temporary.open("wb") as target:
            while chunk := response.read(1024 * 1024):
                target.write(chunk)
        temporary.replace(archive)
    with archive.open("rb") as source:
        checksum = hashlib.file_digest(source, "sha256").hexdigest()
    if checksum != config["macos_archive_sha256"]:
        raise SystemExit("Runtime checksum mismatch; nothing was executed")
    marker = runtime / "installation.json"
    installed = json.loads(marker.read_text()) if marker.exists() else {}
    binary_path = runtime / "ollama"
    actual = hashlib.file_digest(binary_path.open("rb"), "sha256").hexdigest() if binary_path.exists() else None
    if installed.get("archive_sha256") != checksum or installed.get("binary_sha256") != actual:
        # Never truncate a live signed macOS executable: stage a new directory.
        stage = Path(tempfile.mkdtemp(prefix=".ollama-install-", dir=runtime.parent))
        with tarfile.open(archive) as bundle:
            bundle.extractall(stage, filter="data")
        with (stage / "ollama").open("rb") as source:
            binary_sha = hashlib.file_digest(source, "sha256").hexdigest()
        (stage / "installation.json").write_text(json.dumps({"archive_sha256": checksum, "binary_sha256": binary_sha}, indent=2) + "\n")
        archive.rename(stage / archive.name)
        backup = runtime.with_name(runtime.name + ".previous-" + stage.name.rsplit("-", 1)[-1])
        runtime.rename(backup)
        stage.rename(runtime)
        print("Previous runtime retained at:", backup)
    print("Pinned runtime installed:", runtime)
    if args.runtime_only:
        return
    expected = config.get("model_digest")
    if not expected:
        raise SystemExit("Missing frozen model digest; refusing an unpinned setup")
    import sys
    sys.path.insert(0, str(ROOT / "src"))
    from meal_agent.local_llm import LocalOllama
    client = LocalOllama(config)
    if client.request("/api/version")["version"] != config["runtime_version"]:
        raise SystemExit("Start the pinned project-local server first")
    install_frozen_model(config)
    verified = client.preflight()
    output = ROOT / "data/processed/local-model-m1"
    output.mkdir(parents=True, exist_ok=True)
    (output / "installation.json").write_text(json.dumps(verified, indent=2) + "\n")
    print("Verified local model:", config["served_model"], expected)


if __name__ == "__main__":
    main()
