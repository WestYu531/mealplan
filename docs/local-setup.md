# Local setup: macOS / Apple Silicon

This is the native local-trial route. For a Linux/NVIDIA server, use the [Docker guide](../deploy/DOCKER.md). These instructions start no cloud machines and require no Google credentials.

## 1. Install Python dependencies

From a fresh clone with Python 3.12 available as `python3.12`:

```bash
python3.12 -m venv .venv-langgraph
.venv-langgraph/bin/python -m pip install -r requirements-langgraph-lock.txt
```

The tested local machine has Apple Silicon and 18 GB unified memory. Other machines have not been accepted by this guide. Allow disk space for two archives, extracted data/indexes, dependencies and approximately 5.23 GB of model weights.

## 2. Verify and unpack the data

Download the two archives using the Google Drive links in the [README](../README.md); they are available without signing in. Put them in `data/delivery/`, then run:

```bash
.venv-langgraph/bin/python deploy/data_assets.py
.venv-langgraph/bin/python deploy/data_assets.py --unpack
.venv-langgraph/bin/python scripts/build_planning_runtime.py
```

Unpack only into a fresh checkout: it deliberately refuses to overwrite an existing release or support catalog. Ordinary restarts do not need unpacking/rebuilding. A checksum mismatch blocks setup; obtain the correct archive rather than editing the manifest.

## 3. Install the frozen model

Install the pinned macOS runtime:

```bash
.venv-langgraph/bin/python scripts/setup_local_model.py --runtime-only
```

In terminal A, keep the model server running:

```bash
.venv-langgraph/bin/python scripts/serve_local_model.py
```

In terminal B, download/verify the frozen model and test real generation:

```bash
.venv-langgraph/bin/python scripts/setup_local_model.py
.venv-langgraph/bin/python scripts/check_local_model.py --generate
```

The first install needs internet; inference runs on this machine. Qwen3-8B Q4_K_M and Ollama versions/digests are pinned in `config/`. The application selects Ollama and has no Gemini fallback. A new checkout needs no `.env` or API key for this route; keep any existing private configuration out of GitHub.

## 4. Run the app

For a foreground trial, keep terminal A running and use terminal B:

```bash
.venv-langgraph/bin/python scripts/start_web.py --workflow langgraph
```

Open **http://127.0.0.1:8501**. Ctrl-C in each terminal stops the respective service.

For later trials managed independently of a temporary terminal, first stop both foreground commands, then run:

```bash
.venv-langgraph/bin/python scripts/local_services.py start
.venv-langgraph/bin/python scripts/local_services.py status
# When finished:
.venv-langgraph/bin/python scripts/local_services.py stop
```

The launcher uses the current macOS GUI session's launchd; it installs no login item. Jobs end at logout or reboot. It refuses to take over ports already served outside the launcher. Logs are under `data/processed/local-services/`; do not publish logs containing user information.

## 5. Verify

Run the regression suite from [the README](../README.md), then create a new plan, swap a dish, check shopping quantities, open citations and restore a saved conversation. Offline tests use fixtures and mocked model responses; they do not replace real-generation and browser acceptance.
