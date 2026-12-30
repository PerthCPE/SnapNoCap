"""Helper script to push Google Drive + HMAC secrets to Cloudflare Workers and configure SnapNoCap.

Prerequisites:
    1. Run `.\.venv\Scripts\python.exe scripts/auth_gdrive.py` first so `secrets/gdrive_token.json` exists.
    2. Have Node.js installed and sign in once:
           cd cloudflare_worker
           npx wrangler login
    3. Run this helper from project root:
           .\.venv\Scripts\python.exe scripts/setup_cloudflare_gallery.py
"""

from __future__ import annotations

import json
import secrets
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.config import load_config
from app.storage.gdrive import resolve_secret_path

WORKER_DIR = ROOT / "cloudflare_worker"
HMAC_FILE = ROOT / "secrets" / "gallery_hmac_secret.txt"


def _load_or_create_hmac(existing_cfg_secret: str) -> str:
    if existing_cfg_secret.strip():
        return existing_cfg_secret.strip()
    if HMAC_FILE.exists():
        val = HMAC_FILE.read_text(encoding="utf-8").strip()
        if val:
            return val
    val = secrets.token_hex(32)
    HMAC_FILE.parent.mkdir(parents=True, exist_ok=True)
    HMAC_FILE.write_text(val, encoding="utf-8")
    return val


def _push_wrangler_secret(name: str, value: str) -> bool:
    npx = shutil.which("npx") or "npx"
    proc = subprocess.run(
        [npx, "wrangler", "secret", "put", name],
        input=value,
        text=True,
        cwd=str(WORKER_DIR),
        capture_output=True,
    )
    if proc.returncode != 0:
        print(f"[ERROR] Failed to push secret {name}:\n{proc.stderr or proc.stdout}")
        return False
    print(f"[OK] Pushed Cloudflare secret: {name}")
    return True


def main() -> None:
    cfg = load_config()
    token_path = resolve_secret_path(cfg.cloud.gdrive_token_file)
    if not token_path.exists():
        print(f"[ERROR] Token file not found: {token_path}")
        print("Run `.\\.venv\\Scripts\\python.exe scripts/auth_gdrive.py` first.")
        sys.exit(1)

    token_data = json.loads(token_path.read_text(encoding="utf-8"))
    client_id = token_data.get("client_id", "")
    client_secret = token_data.get("client_secret", "")
    refresh_token = token_data.get("refresh_token", "")
    if not (client_id and client_secret and refresh_token):
        print("[ERROR] gdrive_token.json is missing client_id, client_secret, or refresh_token.")
        sys.exit(1)

    hmac_secret = _load_or_create_hmac(cfg.cloud.gallery_hmac_secret)
    print(f"[OK] HMAC secret ready (saved in {HMAC_FILE})")

    print("\n=== Step 1: Deploying Cloudflare Worker ===")
    npx = shutil.which("npx") or "npx"
    deploy = subprocess.run([npx, "wrangler", "deploy"], cwd=str(WORKER_DIR))
    if deploy.returncode != 0:
        print("\n[INFO] Run `cd cloudflare_worker && npx wrangler login` first, then re-run this script.")
        sys.exit(1)

    print("\n=== Step 2: Uploading Secrets to Cloudflare Worker ===")
    ok = all(
        _push_wrangler_secret(k, v)
        for k, v in (
            ("GDRIVE_CLIENT_ID", client_id),
            ("GDRIVE_CLIENT_SECRET", client_secret),
            ("GDRIVE_REFRESH_TOKEN", refresh_token),
            ("HMAC_SECRET", hmac_secret),
        )
    )
    if not ok:
        sys.exit(1)

    print("\n=== Done! ===")
    print("Now copy your deployed Worker URL (e.g. https://snapnocap-gallery.<you>.workers.dev)")
    print("into config.yaml:")
    print(f'  gallery_web_url: "https://snapnocap-gallery.<you>.workers.dev"')
    print(f'  gallery_hmac_secret: "{hmac_secret}"')
    print("  gdrive_share_anyone: false")


if __name__ == "__main__":
    main()
