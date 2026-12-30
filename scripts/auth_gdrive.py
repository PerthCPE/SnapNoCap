"""One-time Google Drive authentication helper for SnapNoCap Photo Booth.

Usage:
    1. Download OAuth 2.0 Desktop App credentials from Google Cloud Console
       and save as `secrets/client_secret.json` (or your configured path in config.yaml).
    2. Set `cloud.provider: "gdrive"` in `config.yaml`.
    3. Run once:
           .\\.venv\\Scripts\\python.exe scripts/auth_gdrive.py
       Sign in with your Google account in the browser; the refresh token will be
       saved to `secrets/gdrive_token.json` for unattended kiosk uploads.
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.config import load_config
from app.storage.gdrive import GDRIVE_SCOPES, build_drive_service, resolve_secret_path


def main() -> None:
    cfg = load_config()
    c = cfg.cloud

    if c.gdrive_auth_mode == "service_account":
        cred_path = resolve_secret_path(c.gdrive_credentials_file)
        if not cred_path.exists():
            print(f"[ERROR] Service Account JSON not found: {cred_path}")
            sys.exit(1)
        service = build_drive_service(c)
        about = service.about().get(fields="user(emailAddress)").execute()
        print(f"[OK] Service Account authenticated as: {about['user']['emailAddress']}")
        return

    # OAuth 2.0 interactive login (saves refresh token to gdrive_token_file)
    from google_auth_oauthlib.flow import InstalledAppFlow

    cred_path = resolve_secret_path(c.gdrive_credentials_file)
    token_path = resolve_secret_path(c.gdrive_token_file)
    if not cred_path.exists():
        print(f"[ERROR] OAuth client secret not found: {cred_path}")
        print("Place your downloaded Google Cloud OAuth Desktop JSON there and re-run.")
        sys.exit(1)

    flow = InstalledAppFlow.from_client_secrets_file(str(cred_path), GDRIVE_SCOPES)
    creds = flow.run_local_server(port=0)
    token_path.parent.mkdir(parents=True, exist_ok=True)
    token_path.write_text(creds.to_json(), encoding="utf-8")
    print(f"[OK] Saved Google Drive token -> {token_path}")

    service = build_drive_service(c)
    about = service.about().get(fields="user(displayName,emailAddress)").execute()
    user = about.get("user", {})
    print(f"[OK] Connected to Google Drive as: {user.get('displayName', '')} ({user.get('emailAddress', '')})")
    if c.gdrive_parent_folder_id:
        print(f"[OK] Target parent folder ID: {c.gdrive_parent_folder_id}")


if __name__ == "__main__":
    main()
