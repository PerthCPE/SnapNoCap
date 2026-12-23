#!/usr/bin/env bash
# =============================================================================
# Launch Pastel Pop Photo Booth in Chromium Fullscreen Kiosk Mode on Pi 3
# =============================================================================
set -euo pipefail

PROJECT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
URL="http://127.0.0.1:8000"

# Start backend if not already running on port 8000
if ! curl -s "${URL}/api/config" >/dev/null 2>&1; then
  echo "Starting Photo Booth backend..."
  cd "$PROJECT_DIR"
  source .venv/bin/activate
  python run.py &
  SERVER_PID=$!
  trap "kill $SERVER_PID 2>/dev/null || true" EXIT

  for _ in $(seq 1 30); do
    if curl -s "${URL}/api/config" >/dev/null 2>&1; then
      break
    fi
    sleep 0.5
  done
fi

BROWSER="$(command -v chromium-browser || command -v chromium || true)"
if [ -z "$BROWSER" ]; then
  echo "Chromium not found! Open ${URL} manually in your browser."
  wait
  exit 0
fi

# Prevent screen blanking
xset s off 2>/dev/null || true
xset -dpms 2>/dev/null || true
xset s noblank 2>/dev/null || true

# Launch Chromium in lightweight Kiosk Mode (mouse cursor stays visible for mouse-first UX)
exec "$BROWSER" \
  --kiosk \
  --noerrdialogs \
  --disable-infobars \
  --disable-session-crashed-bubble \
  --check-for-update-interval=31536000 \
  --autoplay-policy=no-user-gesture-required \
  "$URL"
