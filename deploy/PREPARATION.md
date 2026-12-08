# M5 preparation status

> **Status, December 7, 2026:** the public demo is live at http://8.231.227.57:8501 on a GCP `g2-standard-8` VM with one NVIDIA L4. It runs the native systemd services (not the Compose stack). The checklist below is the original preparation record; item 4 is resolved for the demo, and the Compose GPU stack is still not accepted end to end.

Prepared for the next explicitly authorized VM startup.

## Completed

- Existing application code uploaded separately to West at `e020f085796c05eabe538b4a95cae74d746bcb68`.
- Linux native bootstrap and private systemd services; default invocations only print plans.
- Docker app/model images and Compose stack with separate persistent directories, non-root users, private endpoints, GPU reservation and health checks.
- Pinned Linux Ollama archive checksum, frozen model manifest and Python base image digest.
- Two existing data archives frozen by byte length and SHA256; a temporary isolated unpack confirmed exactly 100,000 recipe rows and both support catalogs. Original archives and active user sessions were not modified.
- Read-only GPU quota/VM snapshot in `readiness-snapshot.json`: global GPU 1/0 used; us-west1 L4 1/0 used. Both existing VMs were `TERMINATED`.
- Nine preparation unit tests and five local-service tests passed. Python compilation, bash syntax and Compose configuration validation passed.
- Linux x86_64 / CPython 3.12 binary dependency dry-run resolved all 69 locked packages. No Linux installation was performed.
- Existing local launchd model/web services remained healthy and running.
- No cloud create/start/resize/delete/API-enable/firewall/storage mutation performed. No scheduled startup installed.

## Still requires the running VM

1. Confirm cost and bounded usage window, refresh quotas and start the existing L4 VM when authorized. Capacity is not guaranteed by quota.
2. Validate NVIDIA driver, disk headroom and Docker/NVIDIA Container Toolkit (or choose native systemd installation).
3. Build images / install Linux dependencies; verify frozen model generation uses the GPU and core user flows work. Mac Docker daemon was unavailable during preparation, so Docker build/run is untested.
4. Configure real hostname, HTTPS certificate, demo authentication and restricted firewall; verify group/teacher access on another computer. *Resolved for the demo:* the app is served over HTTP on port 8501 at http://8.231.227.57:8501.
5. Collect Linux/GPU acceptance evidence and execute agreed demonstration queries. Stop the VM without deleting it after use.

Instructions: [GCP runbook](README.md), [Docker runbook](DOCKER.md). Retain data and model assets outside GitHub and container images. Optional static semantic assets are not included in the minimum deployment.
