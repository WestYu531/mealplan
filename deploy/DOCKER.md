# Docker deployment: Linux x86_64 + NVIDIA

> **Looking for the one-command demo?** A plain `docker build -t mealplan . && docker run --rm -p 8501:8501 mealplan` builds the `demo` stage, the last stage in the Dockerfile. It fetches and verifies the data at build time, needs no GPU, and serves on `0.0.0.0:8501` without the model. See the README quick start. Everything below is the separate GPU deployment (`compose.yaml`, stages `app` and `model`), and the demo stage does not change it.

This is an alternative to `bootstrap_linux.sh` + systemd. **Choose one stack per host.** They use the same private ports and must not run together.
This configuration targets the existing GCP L4 VM after explicit startup, not the Mac's local trial services. It does not create/start any cloud resources.
The host needs Docker Engine, Compose v2, a working NVIDIA driver and [NVIDIA Container Toolkit](https://docs.nvidia.com/datacenter/cloud-native/container-toolkit/latest/install-guide.html). Follow the official installation instructions and record installed versions. Verify host `nvidia-smi` first.

## Layout and boundaries

| Component | Implementation |
| --- | --- |
| App | Pinned Python 3.12.4 image digest, locked Python dependencies, non-root UID/GID 10001 |
| Model | Separate image with checksum-pinned Ollama 0.40.21, one NVIDIA GPU, frozen Qwen3-8B Q4_K_M weights |
| Networking | Linux host network so existing loopback-only LLM client remains unchanged; app binds 127.0.0.1:8501, model 127.0.0.1:11435 |
| Source data | Two separately transferred archives checked against `data-manifest.json` |
| Persistence | `runtime/data` for release, weights and user sessions; `runtime/indexes` for generated runtime DB |
| External access | Host HTTPS nginx reverse proxy; see `nginx-https.conf.example` and main deployment runbook |

The [host network](https://docs.docker.com/engine/network/drivers/host/) is intentional: a bridge-network `model` hostname would be rejected by the existing loopback-only client. No `ports:` publish rule is used. [Compose GPU reservations](https://docs.docker.com/compose/how-tos/gpu-support/) allocate one GPU to the model service. App/model share the host network, so host firewall/TLS checks remain required. Docker does not make an open host endpoint private by itself.
`.dockerignore` allows only code/configuration into the build context. No local `.env`, credentials, raw data, weights, user sessions or test outputs are sent to Docker build. No secrets are passed as image build arguments. Images do not contain recipe archives or model weights.

## On the explicitly started VM

1. Use a clean checkout at the deployment-preparation commit from West. Record `git rev-parse HEAD` and ensure `.env` / private Streamlit secrets are absent.
2. Transfer the two archives named in the main runbook to `data/delivery/`. Check at least **25 GB** free space for Docker layers, data, downloaded archives and model weights. The same VM's 100 GB disk is expected to suffice, subject to its existing usage.
3. Create dedicated empty bind directories. These are separate from your original local project's data. Do not point them at an unrelated project's files.

```bash
mkdir -p runtime/data/delivery runtime/indexes
sudo chown -R 10001:10001 runtime
docker compose --profile setup config --quiet
docker compose build app model
docker compose --profile setup run --rm --no-build init
docker compose up -d model app
docker compose ps
docker compose exec app python scripts/check_local_model.py --generate
docker compose exec model nvidia-smi
curl --fail http://127.0.0.1:8501/_stcore/health
docker compose logs --tail=150 model app
```

The initializer verifies both archive hashes, safely extracts the release/support catalog, downloads and verifies frozen model blobs, then builds the full 100k runtime DB. Model manifest SHA is pinned. No model training or cloud inference is performed. The app entrypoint refuses to start if initialization/version checks or the 100k recipe count fail; it does not silently fall back to the reviewed small catalog.
The initializer is for a fresh `runtime/`. If interrupted, preserve files and inspect the failed step; do not repeatedly delete runtime directories to retry, and never delete sessions. A completed setup does not need `init` again on ordinary restarts.

Use the SSH tunnel / host HTTPS configuration and the complete acceptance checklist in [README.md](README.md). `docker compose ps` being healthy does not prove model quality or GPU inference. The model healthcheck checks the runtime version and frozen model digest; actual generation and `nvidia-smi` must still pass. Record `docker image inspect mealplan-app:m5 mealplan-model:m5` image IDs with the deployed commit. Apt-installed system libraries are not bit-identical snapshots; preserve image IDs if exact image reuse is needed.

## Stop, rebuild and retain data

```bash
docker compose stop
# Later, on the running VM:
docker compose start
```

Stopping containers **does not stop GCP VM billing**. Stop the VM explicitly after the agreed window using the main runbook; retain its disk. Containers use restart policies and will come back after a VM restart if they were not explicitly stopped.
Do not run `docker compose down -v`, prune images indiscriminately, or remove `runtime/` as a troubleshooting step. Keep user data and original archives.
For a code update, back up sessions, stop the stack, checkout the selected commit, rebuild images and `docker compose up -d`. If the frozen data schema/version changed, build a separate new runtime directory and migrate deliberately instead of overwriting the old one.

## Preparation validation and outstanding acceptance

`docker compose --profile setup config --quiet`, Python compilation, asset hash verification and preparation unit tests were executed locally. A cross-platform pip dry-run also resolved all 69 locked packages for CPython 3.12 / Linux x86_64 wheels; it is not an installation or execution test. The Docker daemon on the Mac was not running; **no Docker image build, container execution, Linux dependency installation or L4 inference has been claimed as passed**. Those checks remain on the actual Linux VM. Public HTTPS/DNS credentials and a usable endpoint are also not provisioned by this change.
