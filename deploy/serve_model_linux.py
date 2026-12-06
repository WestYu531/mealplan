"""Linux-only project-local Ollama service; private loopback endpoint."""
import json
import os
import platform
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main():
    if platform.system() != "Linux" or platform.machine() != "x86_64":
        raise SystemExit("Linux x86_64 only")
    config = json.loads((ROOT / "config/local-model-m1.json").read_text())
    binary = ROOT / "data/models/ollama-runtime" / ("v" + config["runtime_version"] + "-linux/bin/ollama")
    if not binary.is_file():
        raise SystemExit("Run deploy/bootstrap_linux.sh on the VM first")
    os.environ.update({"OLLAMA_HOST": "127.0.0.1:11435", "OLLAMA_MODELS": str(ROOT / "data/models/ollama"),
                       "OLLAMA_NO_CLOUD": "1", "OLLAMA_NUM_PARALLEL": "1", "OLLAMA_MAX_LOADED_MODELS": "1",
                       "OLLAMA_CONTEXT_LENGTH": "8192", "OLLAMA_FLASH_ATTENTION": "1",
                       "OLLAMA_KV_CACHE_TYPE": "q8_0", "OLLAMA_KEEP_ALIVE": "2m", "OLLAMA_NOHISTORY": "1"})
    os.execv(str(binary), [str(binary), "serve"])


if __name__ == "__main__":
    main()
