"""Serve the project-local pinned Ollama runtime on loopback only; Ctrl-C to stop."""
import json
import os
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]


def main():
    config = json.loads((ROOT / "config/local-model-m1.json").read_text())
    binary = ROOT / "data/models/ollama-runtime" / ("v" + config["runtime_version"]) / "ollama"
    if not binary.is_file():
        raise SystemExit("Install the pinned runtime first: python scripts/setup_local_model.py --runtime-only")
    os.environ.update({
        "OLLAMA_HOST": urlsplit(config["base_url"]).netloc,
        "OLLAMA_MODELS": str(ROOT / "data/models/ollama"),
        "OLLAMA_NO_CLOUD": "1", "OLLAMA_NUM_PARALLEL": "1",
        "OLLAMA_MAX_LOADED_MODELS": "1", "OLLAMA_CONTEXT_LENGTH": str(config["num_ctx"]),
        "OLLAMA_FLASH_ATTENTION": "1", "OLLAMA_KV_CACHE_TYPE": "q8_0",
        "OLLAMA_KEEP_ALIVE": config["keep_alive"], "OLLAMA_NOHISTORY": "1",
    })
    os.execv(str(binary), [str(binary), "serve"])


if __name__ == "__main__":
    main()
