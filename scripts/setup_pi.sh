#!/usr/bin/env bash
# =============================================================================
# Raspberry Pi 3 Setup Script for SnapNoCap Photo Booth (Native PyQt5 + ZV-E10)
# Run on Raspberry Pi OS (32-bit or 64-bit):
#   bash scripts/setup_pi.sh
# =============================================================================
set -euo pipefail

PROJECT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
echo "=== [1/5] Installing system packages (gphoto2, PyQt5 ARM binaries, fonts) ==="
sudo apt-get update
sudo apt-get install -y \
  gphoto2 \
  libgphoto2-dev \
  python3-venv \
  python3-pip \
  python3-pyqt5 \
  python3-pyqt5.qtsvg \
  qtwayland5 \
  libjpeg-dev \
  zlib1g-dev \
  fonts-thai-tlwg \
  fonts-dejavu-core

echo "=== [2/5] Disabling GVfs gphoto2 auto-mount conflict ==="
for svc in gvfs-gphoto2-volume-monitor.service gvfs-mtp-volume-monitor.service; do
  systemctl --user stop "$svc" 2>/dev/null || true
  systemctl --user mask "$svc" 2>/dev/null || true
done
sudo chmod -x /usr/lib/gvfs/gvfs-gphoto2-volume-monitor 2>/dev/null || true
sudo chmod -x /usr/libexec/gvfs-gphoto2-volume-monitor 2>/dev/null || true
pkill -f gvfs-gphoto2-volume-monitor 2>/dev/null || true

echo "=== [3/5] Creating Python venv (--system-site-packages for fast ARM PyQt5) ==="
cd "$PROJECT_DIR"
python3 -m venv --system-site-packages .venv
source .venv/bin/activate
pip install --upgrade pip
pip install -r requirements.txt

echo "=== [4/5] Verifying 10 digital frames & Sony ZV-E10 ==="
ls -1 app/web/static/frames/*.png 2>/dev/null | wc -l || true
gphoto2 --auto-detect || true

echo "=== [5/5] Setup complete! ==="
echo ""
echo "==================================================================="
echo "SnapNoCap Native PyQt5 Setup Complete!"
echo "  Launch Native App (recommended on Pi 3): bash scripts/start_kiosk.sh"
echo "  Or run Web Mode                        : .venv/bin/python run.py"
echo "==================================================================="
