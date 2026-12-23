#!/usr/bin/env bash
# =============================================================================
# Raspberry Pi 3 Setup Script for Sony ZV-E10 Pastel Pop Photo Booth
# Run on Raspberry Pi OS (32-bit or 64-bit):
#   bash scripts/setup_pi.sh
# =============================================================================
set -euo pipefail

PROJECT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
echo "=== [1/6] Installing system packages (gphoto2, Python, Chromium) ==="
sudo apt-get update
sudo apt-get install -y \
  gphoto2 \
  libgphoto2-dev \
  python3-venv \
  python3-pip \
  libjpeg-dev \
  zlib1g-dev \
  fonts-thai-tlwg \
  fonts-dejavu-core

# Install Chromium (package name varies between Debian Bookworm/Bullseye)
if ! command -v chromium-browser >/dev/null 2>&1 && ! command -v chromium >/dev/null 2>&1; then
  sudo apt-get install -y chromium-browser || sudo apt-get install -y chromium || true
fi

echo "=== [2/6] Disabling GVfs gphoto2 auto-mount conflict ==="
# GVfs grabs Sony ZV-E10 over USB and blocks gphoto2 with 'Could not claim USB device'
for svc in gvfs-gphoto2-volume-monitor.service gvfs-mtp-volume-monitor.service; do
  systemctl --user stop "$svc" 2>/dev/null || true
  systemctl --user mask "$svc" 2>/dev/null || true
done
sudo chmod -x /usr/lib/gvfs/gvfs-gphoto2-volume-monitor 2>/dev/null || true
sudo chmod -x /usr/libexec/gvfs-gphoto2-volume-monitor 2>/dev/null || true
pkill -f gvfs-gphoto2-volume-monitor 2>/dev/null || true

echo "=== [3/6] Creating Python virtual environment & installing requirements ==="
cd "$PROJECT_DIR"
python3 -m venv .venv
source .venv/bin/activate
pip install --upgrade pip
pip install -r requirements.txt

echo "=== [4/6] Generating default Pastel Pop digital frames ==="
python scripts/generate_default_frames.py

echo "=== [5/6] Checking Sony ZV-E10 USB connection (054c:0d97) ==="
echo "gphoto2 version:"
gphoto2 --version | head -n 3 || true
echo "Detected cameras:"
gphoto2 --auto-detect || true

echo "=== [6/6] Creating systemd service (photobooth.service) ==="
SERVICE_FILE="/etc/systemd/system/photobooth.service"
sudo tee "$SERVICE_FILE" >/dev/null <<EOF
[Unit]
Description=Pastel Pop Photo Booth (Sony ZV-E10 + Pi 3)
After=network-online.target
Wants=network-online.target

[Service]
Type=simple
User=${USER}
WorkingDirectory=${PROJECT_DIR}
ExecStart=${PROJECT_DIR}/.venv/bin/python ${PROJECT_DIR}/run.py
Restart=always
RestartSec=3
Environment=PYTHONUNBUFFERED=1

[Install]
WantedBy=multi-user.target
EOF

sudo systemctl daemon-reload
sudo systemctl enable photobooth.service

echo ""
echo "==================================================================="
echo "Setup complete!"
echo "  1. Start server now : sudo systemctl start photobooth.service"
echo "  2. Open Kiosk UI    : bash scripts/start_kiosk.sh"
echo "  3. Check logs       : journalctl -u photobooth.service -f"
echo "==================================================================="
