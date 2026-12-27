#!/usr/bin/env bash
# =============================================================================
# Launch SnapNoCap Photo Booth Native PyQt5 Desktop App on Raspberry Pi 3
# (Zero Chromium RAM overhead — runs background FastAPI strictly for QR downloads)
# =============================================================================
set -euo pipefail

PROJECT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$PROJECT_DIR"

# Prevent screen blanking
xset s off 2>/dev/null || true
xset -dpms 2>/dev/null || true
xset s noblank 2>/dev/null || true

# Stop standalone web service if running so port 8000 is free for background QR server
sudo systemctl stop photobooth.service 2>/dev/null || true

exec "${PROJECT_DIR}/.venv/bin/python" "${PROJECT_DIR}/run_desktop.py"
