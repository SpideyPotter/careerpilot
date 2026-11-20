#!/usr/bin/env bash
# Run from the project root on Ubuntu 24.04 EC2, as the SSH user.
set -euo pipefail
cd "$(dirname "$0")/../.."
sudo apt-get update
sudo apt-get install -y python3.12-venv python3-pip
python3.12 -m venv .venv-control
.venv-control/bin/python -m pip install -r requirements-control.lock
.venv-control/bin/python -m pip install --no-deps -e .
.venv-control/bin/python -m pip install 'python-jobspy==1.4.1' 'playwright==1.64.1'
python3.12 -m venv .venv-crew
.venv-crew/bin/python -m pip install -r requirements-research.lock
.venv-crew/bin/python -m pip install --no-deps -e .
PLAYWRIGHT_BROWSERS_PATH="$PWD/data/playwright" .venv-control/bin/python -m playwright install --with-deps chromium
if [[ ! -f .env ]]; then
    .venv-control/bin/python scripts/configure.py
fi
chmod 600 .env
mkdir -p "$HOME/.config/systemd/user"
# Quote paths for systemd; ordinary Ubuntu SSH usernames/paths are expected.
cat > "$HOME/.config/systemd/user/careerpilot.service" <<UNIT
[Unit]
Description=CareerPilot
After=network.target

[Service]
WorkingDirectory="$PWD"
ExecStart="$PWD/.venv-control/bin/python" scripts/dev.py --host 127.0.0.1 --research-python "$PWD/.venv-crew/bin/python"
Restart=on-failure
RestartSec=5
KillMode=control-group
TimeoutStopSec=30
UMask=0077

[Install]
WantedBy=default.target
UNIT
sudo loginctl enable-linger "$(id -un)"
systemctl --user daemon-reload
systemctl --user enable --now careerpilot
systemctl --user status careerpilot --no-pager
