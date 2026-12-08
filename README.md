# MealPlan

A conversational meal-planning course project. Use ingredients you already have, plan lunches, adjust portions and nutrition goals, swap dishes, and generate a shopping list. A separate workspace supports five-day meal preparation.

**Stack:** Streamlit · LangGraph · SQLite retrieval · self-hosted Qwen3-8B (Q4_K_M) through Ollama. Runtime inference does not use Gemini or a paid inference API.

**Live demo (full system with the self-hosted model):** http://8.231.227.57:8501, hosted on a GCP VM with one NVIDIA L4 while the VM is running.

## Get the project

```bash
git clone https://github.com/WestYu531/mealplan.git
cd mealplan
```

The repository is public; no access request is needed. `main` is the submission branch; `West` is the integration branch. Record `git rev-parse HEAD` when reproducing a result.

## Quick start with Docker (one command, no GPU)

```bash
docker build -t mealplan .
docker run --rm -p 8501:8501 mealplan
# open http://localhost:8501
```

The default image needs only Docker and internet access during the build. It downloads the two pinned data archives, verifies their sizes and SHA-256 checksums against [deploy/data-manifest.json](deploy/data-manifest.json), and builds the 100k-recipe runtime database inside the image (about 1 GB of downloads and build output). No manual data step, `.env` or GPU is needed. The container serves Streamlit on `0.0.0.0:8501`, runs as a non-root user and has a Docker `HEALTHCHECK` on `/_stcore/health`.

This image does not include the self-hosted model. The planner UI, recipe data and saved plans work; chat messages that need the model show a "model unavailable" notice and keep the current plan. For full chat, use the GPU deployment in [deploy/DOCKER.md](deploy/DOCKER.md) or the macOS local trial below.

## Required data

Download both archives from the [Google Drive release folder](https://drive.google.com/drive/folders/1-dOeC3xvSPZsosd-kP8-eXmII0IghZFV) and place the original `.tar.gz` files in `data/delivery/`:

| Archive | Contents |
| --- | --- |
| [mealplan-100k-v1.tar.gz](https://drive.google.com/file/d/1MbDX6KJN4nCCwGMfDG-sogfhM1gn_38D/view?usp=drivesdk) | 100,000 standardized source recipes, provenance and frozen processing resources |
| [mealplan-runtime-support-v1.tar.gz](https://drive.google.com/file/d/1Iq_T4n-bexOmIhuEzb1uxGKGNsm36QVu/view?usp=drivesdk) | Reviewed Western recipes and the separate five-day meal-prep library |

The files are read-only to anyone with the link; no Google sign-in is required. Use Drive’s Download button; the larger archive may show a virus-scan size warning before download. Anonymous full-file downloads and SHA-256 checks were verified on December 6, 2026. File sizes and SHA-256 checksums are in [the data manifest](deploy/data-manifest.json), also included in the shared folder. Follow the selected setup guide to verify/unpack the files. Archives, weights, credentials, sessions and test outputs remain excluded from GitHub.

The 100k dataset contains tagged quantity/nutrition estimates; it is not 100k manually reviewed Western lunches. Five-day preparation uses a smaller reviewed library. See [data release and reproduction](docs/data-delivery-current.md).

## Setup and run

Choose one route; do not start two stacks on the same ports.

| Route | Requirements and instructions |
| --- | --- |
| macOS local trial | Python 3.12, the two data archives, and internet for first-time model downloads. Follow [local setup](docs/local-setup.md). Validated on Apple Silicon with 18 GB memory. |
| Docker demo (default) | Docker only. `docker build -t mealplan . && docker run --rm -p 8501:8501 mealplan`. Data is fetched and verified during the build; no model, so chat replies show a "model unavailable" notice. See [Quick start](#quick-start-with-docker-one-command-no-gpu). |
| Docker server | Linux x86_64, Docker Engine/Compose v2, NVIDIA GPU/driver and NVIDIA Container Toolkit. Follow [Docker setup](deploy/DOCKER.md). Python dependencies are packaged inside the images. |

**Docker status:** the default demo image (`docker build .`) was built and run on December 7, 2026 for both arm64 and linux/amd64 (emulated): the build fetched and verified both archives and indexed 100,000 recipes, the container became healthy in about 9 s, `/_stcore/health` and the page returned 200, and the planner rendered with no errors (chat showed the expected "model unavailable" notice). For the GPU stack: application-image build and app-only container checks passed on Apple Silicon through Linux x86_64 emulation, including reading the 100k index, rendering the UI, generating the three-lunch example and serving the banner. The Compose GPU stack (model image, Compose initialization, NVIDIA inference) has not been accepted end to end. The live demo above does not use it: it runs the same code with native systemd services on a GCP `g2-standard-8` VM (one NVIDIA L4). On that endpoint the 41-case native-model suite measured median 1.96 s and P95 3.08 s per case.

After first-time macOS setup, start without opening a browser:

```bash
.venv-langgraph/bin/python scripts/local_services.py start
```

Open **http://127.0.0.1:8501**. Check or stop the local services:

```bash
.venv-langgraph/bin/python scripts/local_services.py status
.venv-langgraph/bin/python scripts/local_services.py stop
```

These commands are macOS-only. Linux installation and service management are documented in [the deployment runbook](deploy/README.md). The app listens on `127.0.0.1:8501`; the private model service uses `127.0.0.1:11435`.

## Try it

1. Open the meal planner and say: “I have chicken, beef, potatoes, tomatoes and zucchini. Plan three lunches.”
2. Confirm specific food types and amounts when asked. Choose a goal; body-profile inputs are requested for goal-based estimates.
3. Review lunches, estimated nutrition, source passages/links and the shopping list. Try swapping a main, staple or vegetable side.
4. Use the separate five-day workspace for meal preparation. Save/download a plan if needed.

The planner prioritizes existing stock; it may add missing ingredients to the shopping list. Nutrition is an estimate, not a clinical prescription. Written steps and ingredient counts can guide simpler choices, but cooking times and kitchen results have not been verified.

## Checks and troubleshooting

```bash
# Offline regression suite; uses fixtures/mocks, not paid model calls.
.venv-langgraph/bin/python -m unittest discover -s tests -v
# With the model service running: verify runtime/model identity and real generation.
.venv-langgraph/bin/python scripts/check_local_model.py --generate
```

- **Connection refused:** check service status; starting only the web page does not install a model. See [local setup](docs/local-setup.md).
- **Missing data:** obtain both archives, verify their checksums, then unpack/build once in a fresh checkout. Do not overwrite existing sessions to retry setup.
- **First model startup:** installation downloads approximately 5.23 GB of model assets; generation can take time. The app has no cloud-model fallback.
- **Remote access:** a loopback URL is not a public server. The public demo is http://8.231.227.57:8501 while the GCP VM is running. If you deploy your own copy, open the app port to your audience and test it from another computer; an IP address is enough, and no DNS is needed.

## Where cloud models were used

The submitted runtime uses only the self-hosted Qwen3 model. `src/meal_agent/model_provider.py` rejects any `LLM_PROVIDER` other than `ollama` and any model other than the pinned alias, and `tests/test_local_runtime.py` checks that the app entry points do not construct the legacy Gemini parsers or import `google.genai`. Building the 100k data release makes no model calls ([data reproduction](docs/data-reproduction.md)).

Earlier milestones used Gemini on Vertex AI as the intent parser and in some offline evaluation and review scripts. That code (`GeminiIntentParser` in `src/meal_agent/intent.py` and the `scripts/` files that import `google.genai`) is kept only so those historical results can be reproduced. The app does not call it.

## Documentation

- [Architecture and source-backed RAG](docs/self-hosted-model-m3.md)
- [Native-model evaluation](docs/self-hosted-model-m4.md) and [remediation results](docs/self-hosted-model-m4-remediation.md)
- [Data integration](docs/runtime-100k-integration.md) and [reproduction](docs/data-reproduction.md)
- [Deployment preparation and remaining acceptance](deploy/PREPARATION.md)
- [UI merge history and rollback](docs/ui3-merge-and-rollback.md)
- [Archived development history](docs/development-history.md) — historical records, not setup instructions
