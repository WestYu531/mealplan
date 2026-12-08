# M5 deployment preparation (not a deployment receipt)

Code checkpoint before this preparation: `e020f085796c05eabe538b4a95cae74d746bcb68`, branch `West`.
The subsequent deployment-preparation commit adds this directory. Deploy that exact commit, not a moving branch tip. Record its SHA in the execution log after checkout.

Two alternatives are prepared: [Docker Compose deployment](DOCKER.md), or the native Linux/systemd flow below. Choose one; both use the same private ports. The Docker route bundles Python 3.12.4 and its locked dependencies and avoids changing the Ubuntu system Python.

## Current target and cost boundary

Reuse the existing **stopped** VM `cs6120-lab71`, project `cs6120-fall-2026`, zone `us-west1-b`:
`g2-standard-4`, one NVIDIA L4, 100 GB Ubuntu 22.04 boot disk. No new machine is required by these scripts.
Read-only inspection on the preparation day found global GPU quota 1 / usage 0 and regional L4 quota 1 / usage 0. Refresh before starting:

```bash
python3 deploy/check_quota.py --plan
python3 deploy/check_quota.py --output data/processed/gcp-preparation/quota.json
```

This script only describes/lists resources. Quota does not reserve capacity, and we have NOT verified drivers or executed Linux inference on the stopped VM.
No cloud start/create/resize/enable/upload command is part of preparation. There is no scheduled startup.
Running GPU VMs accrue compute charges even when idle. Stopping the VM retains its disk; disk and any reserved external IP charges can remain.
The prior $20 model-call budget does not authorize indefinite GPU runtime. Review machine rates and a bounded running window before starting.

## Data checklist and sharing

Download the following two archives from the [read-only Google Drive release folder](https://drive.google.com/drive/folders/1-dOeC3xvSPZsosd-kP8-eXmII0IghZFV). No Google sign-in is required; both full-file anonymous downloads were SHA-256 verified on December 6, 2026. Only these two archives are required for the core planning runtime:

| File under `data/delivery/` | Purpose |
| --- | --- |
| `mealplan-100k-v1.tar.gz` | Frozen 100,000 standardized source recipes, provenance, processing resources and release report |
| `mealplan-runtime-support-v1.tar.gz` | Reviewed Western catalog and five-day meal-prep library |

Exact byte counts and SHA256 values are in `deploy/data-manifest.json`. Verify locally before sharing and again after transfer:

```bash
.venv-langgraph/bin/python deploy/data_assets.py
```

Share these archives separately from GitHub using the group's private shared drive or, **after VM startup**, `gcloud compute scp`. No cloud data upload has been performed during preparation.
Do not send the whole local project/data folder: exclude `.env`, ADC files, user sessions/profile information, logs, raw multi-GB datasets and test outputs. Model weights are not committed to GitHub. The bootstrap downloads the frozen, checksum-verified weights (~5.23 GB) and Linux runtime (~1.68 GB). Existing model blobs may instead be copied and will be verified.
Original RecipeNLG raw data is needed only for full raw-data reproduction, not to run the app. Follow the release README for full reconstruction.
Optional static semantic vectors/model are not part of this minimum transfer. The core lexical recipe repository remains available; do not claim semantic retrieval was deployed unless installed, rebuilt and verified separately using `requirements-semantic-lock.txt` and `scripts/build_planning_vectors.py`.
100k recipes are not 100k individually reviewed Western lunches. Source quality filtering and estimated ingredient/nutrition provenance still apply.

## Next authorized session: explicit startup, then install

The commands below are instructions for the next authorized execution, **not commands already run**.
First confirm expected cost/running window and current quota. Start the existing VM only when ready:

```bash
gcloud compute instances start cs6120-lab71 --zone=us-west1-b --project=cs6120-fall-2026
gcloud compute ssh cs6120-lab71 --zone=us-west1-b --project=cs6120-fall-2026
```

On the VM, inspect `df -h`, `nvidia-smi`, OS version and existing services before changing anything. Stop if this is the wrong VM or it contains another active project using the same ports.
Use a clean checkout as an unprivileged user at a path without spaces, e.g. `~/mealplan`. The repository is private: use your own SSH key or GitHub authentication; never paste access tokens into documentation or commit credentials.
Clone `WestYu531/mealplan`, checkout the exact deployment-preparation commit, and record `git rev-parse HEAD`.

Ubuntu 22.04's default Python is insufficient for the locked runtime. The bootstrap uses checksum-pinned uv to install project-local Python **3.12.4**; it does not change the system Python.
Prerequisites: working NVIDIA driver (`nvidia-smi` succeeds), `python3`, `curl`, `tar`, `zstd`, `git`. Install missing OS tools on the running VM, e.g. `sudo apt-get update` then `sudo apt-get install -y python3 curl zstd git`.
If the GPU driver is missing, follow [Google's supported driver installation instructions](https://docs.cloud.google.com/compute/docs/gpus/install-drivers-gpu), reboot if required and verify `nvidia-smi`. Driver installation is deliberately not run by an unchecked remote shell pipe.
Allow at least 20 GB free for archives, model, Python packages, extracted recipes and runtime index. Do not replace/delete the existing boot disk.

From your Mac, transfer the two archives after creating the destination `~/mealplan/data/delivery` on the VM:

```bash
gcloud compute scp data/delivery/mealplan-100k-v1.tar.gz data/delivery/mealplan-runtime-support-v1.tar.gz cs6120-lab71:~/mealplan/data/delivery/ --zone=us-west1-b --project=cs6120-fall-2026
```

On the VM in the clean checkout:

```bash
bash deploy/bootstrap_linux.sh                 # plan only
bash deploy/bootstrap_linux.sh --apply         # Linux installation, model downloads, data verification and DB build
.venv-langgraph/bin/python deploy/install_services.py          # print units only
.venv-langgraph/bin/python deploy/install_services.py --apply  # install and start systemd services
.venv-langgraph/bin/python scripts/check_local_model.py --generate
curl --fail http://127.0.0.1:8501/_stcore/health
sudo systemctl status mealplan-model mealplan-web
sudo journalctl -u mealplan-model -u mealplan-web --since '10 minutes ago' --no-pager
```

Bootstrap targets a fresh checkout. It refuses to overwrite an existing release/support dataset; do not rerun the entire script over an installed release. Diagnose failures and resume the failed step while retaining original data. Hash mismatch always blocks installation. An unavailable Linux pinned wheel blocks delivery; do not silently upgrade the lockfile to make installation pass.
The model runs natively through pinned Ollama 0.40.21 on `127.0.0.1:11435`; the application binds `127.0.0.1:8501`. No Gemini fallback is configured. Verify GPU utilization during actual generation and record runtime/model digest. A successful HTTP health check alone is insufficient.

## Access and acceptance

First operator smoke test over SSH tunnel (no public app firewall needed; use `--tunnel-through-iap` if that access method is configured):

```bash
gcloud compute ssh cs6120-lab71 --zone=us-west1-b --project=cs6120-fall-2026 -- -N -L 8502:127.0.0.1:8501
```

Open `http://127.0.0.1:8502` on the operator's computer. This private tunnel is **not** the teacher's final accessible endpoint.
**Course demo (current):** the demo is served at a plain public IP, http://8.231.227.57:8501, over HTTP on port 8501, with no DNS, TLS or password. This is a deliberate choice so graders can open it without credentials, and the course only requires an IP address. Keep the model port 11435 private in every setup; the app reaches the model only over loopback.

**Optional hardening (not configured on the demo VM):** for a longer-lived deployment, obtain a real hostname, DNS mapping and valid TLS certificate, configure `nginx-https.conf.example`, generate a local `htpasswd` file and validate `sudo nginx -t` before reload. Share the password privately, open only HTTPS port 443 to the intended audience, close 8501 to the public and preserve restricted SSH/IAP access. Do not install the placeholder nginx template unchanged.

Acceptance evidence to collect:

1. Linux dependency installation succeeds at the recorded commit and pinned model digest; `nvidia-smi` reports the expected L4 and generation uses it.
2. Data archive hashes match; `recipes.sqlite` has 100,000 recipe records. Source passages and citations open from the actual UI.
3. A new conversation accepts chicken/beef, potato/tomato/zucchini, resolves types and weights, then produces three lunches with stock priority. Repeated main swaps retain ingredient coverage when alternatives exist.
4. Profile-based fat-loss/maintenance/muscle-gain and eat-well flows work without asking users to invent nutrient bounds; quantities, nutrition, stock/shopping and downloads update consistently.
5. Five-day meal-prep page works within its reviewed subset; test saved-session restore, source links and actual model-generated changes. Run the four final demo questions after agreeing them with the team.
6. Group member opens HTTPS endpoint on another computer; a several-minute generation and browser refresh do not disconnect. Confirm unauthenticated access is blocked and model port is unreachable externally.

Write execution results under `data/processed/gcp-preparation/` with commit, dependency/model versions, quota timestamp, archive hashes, service logs (scrub private information), GPU evidence, timings and pass/fail screenshots. Today's Mac tests are not Linux/GCP acceptance.

## Stop without deleting

After the agreed usage window, from the operator computer:

```bash
gcloud compute instances stop cs6120-lab71 --zone=us-west1-b --project=cs6120-fall-2026
gcloud compute instances describe cs6120-lab71 --zone=us-west1-b --project=cs6120-fall-2026 --format='value(status)'
```

Expect `TERMINATED`; retain the disk. A normal stop is not a delete. An ephemeral IP may change at the next start, so recheck DNS/access.
For code rollback, preserve user data and stop the two services before switching to a known commit; rebuild a separate runtime index if its schema changed. Do not overwrite user sessions or delete source packages to roll back UI code.
