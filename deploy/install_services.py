"""Print systemd units by default. --apply installs/starts services on a running Linux VM."""
import argparse
import getpass
import os
import platform
import re
import subprocess
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def units(root, user):
    if not re.fullmatch(r"[A-Za-z0-9_./-]+", str(root)) or not root.is_absolute():
        raise ValueError("Deploy under an absolute path without spaces or systemd escape characters")
    if not re.fullmatch(r"[a-z_][a-z0-9_-]*", user) or user == "root":
        raise ValueError("Use an unprivileged deployment user")
    shared = f"""User={user}
WorkingDirectory={root}
Environment=LLM_PROVIDER=ollama
Environment=PYTHONUNBUFFERED=1
Environment=PYTHONDONTWRITEBYTECODE=1
Restart=on-failure
RestartSec=5
TimeoutStopSec=45
UMask=0077
NoNewPrivileges=true
PrivateTmp=true
ProtectSystem=full
"""
    return {
        "mealplan-model.service": f"""[Unit]
Description=MealPlan pinned native model (loopback only)
After=network-online.target
Wants=network-online.target
[Service]
{shared}ExecStart={root}/.venv-langgraph/bin/python {root}/deploy/serve_model_linux.py
[Install]
WantedBy=multi-user.target
""",
        "mealplan-web.service": f"""[Unit]
Description=MealPlan Streamlit app (loopback only)
After=network-online.target mealplan-model.service
Wants=mealplan-model.service
[Service]
{shared}ExecStart={root}/.venv-langgraph/bin/python -m streamlit run {root}/app.py --server.address=127.0.0.1 --server.port=8501 --server.headless=true
[Install]
WantedBy=multi-user.target
"""}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    content = units(ROOT, getpass.getuser())
    if not args.apply:
        for name, text in content.items(): print(name + "\n" + text)
        print("Plan only; no files installed and no service started.")
        return
    if platform.system() != "Linux" or os.geteuid() == 0:
        raise SystemExit("Run as the unprivileged Linux deployment user; sudo is used only for service installation")
    for asset in [".venv-langgraph/bin/python", "data/models/ollama-runtime/v0.40.21-linux/bin/ollama", "indexes/planning-v1/recipes.sqlite"]:
        if not (ROOT / asset).exists(): raise SystemExit("Bootstrap prerequisite missing: " + asset)
    if (ROOT / ".env").exists() or (ROOT / ".streamlit/secrets.toml").exists():
        raise SystemExit("Deployment checkout must not contain private cloud credentials or environment overrides")
    with tempfile.TemporaryDirectory() as stage:
        for name, text in content.items():
            path = Path(stage) / name; path.write_text(text)
        subprocess.run(["systemd-analyze", "verify", *[str(Path(stage) / name) for name in content]], check=True)
        for name in content:
            subprocess.run(["sudo", "install", "-m", "644", str(Path(stage) / name), "/etc/systemd/system/" + name], check=True)
    subprocess.run(["sudo", "systemctl", "daemon-reload"], check=True)
    subprocess.run(["sudo", "systemctl", "enable", "--now", *content], check=True)
    print("Services started on loopback. Run check_local_model.py --generate and inspect journalctl before external access.")


if __name__ == "__main__":
    main()
