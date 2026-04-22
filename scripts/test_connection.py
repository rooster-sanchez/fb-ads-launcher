#!/usr/bin/env python3
"""
Verify Meta API and (optionally) Google Drive connectivity before launching.

Usage:
    python3 scripts/test_connection.py                     # check Meta only
    python3 scripts/test_connection.py --client my_brand   # load client config
    python3 scripts/test_connection.py --drive <folder_url>  # also test a Drive URL
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPTS_DIR))

from config_loader import load_config, validate_config
from preflight import run_preflight, resolve_instagram


def test_drive(folder_url: str) -> bool:
    try:
        from drive_client import parse_id
    except ImportError as e:
        print(f"[FAIL] Drive client import failed: {e}")
        print("       Install: pip install google-api-python-client google-auth-oauthlib google-auth")
        return False

    try:
        from googleapiclient.discovery import build
        from google.oauth2.credentials import Credentials
        from drive_client import TOKEN_PATH, CLIENT_SECRET_PATH, SCOPES
        from google_auth_oauthlib.flow import InstalledAppFlow
        from google.auth.transport.requests import Request

        if not CLIENT_SECRET_PATH.exists():
            print(f"[FAIL] Missing {CLIENT_SECRET_PATH}")
            print("       Follow README 'Google Drive setup' to get one.")
            return False

        creds = None
        if TOKEN_PATH.exists():
            creds = Credentials.from_authorized_user_file(str(TOKEN_PATH), SCOPES)
        if not creds or not creds.valid:
            if creds and creds.expired and creds.refresh_token:
                creds.refresh(Request())
            else:
                flow = InstalledAppFlow.from_client_secrets_file(str(CLIENT_SECRET_PATH), SCOPES)
                creds = flow.run_local_server(port=0)
            TOKEN_PATH.parent.mkdir(parents=True, exist_ok=True)
            with open(TOKEN_PATH, "w") as f:
                f.write(creds.to_json())

        service = build("drive", "v3", credentials=creds)
        folder_id = parse_id(folder_url)
        meta = service.files().get(fileId=folder_id, fields="id,name,mimeType").execute()
        print(f"[OK] Drive folder: {meta['name']} ({meta['id']})")
        return True
    except Exception as e:
        print(f"[FAIL] Drive check failed: {e}")
        return False


def main():
    parser = argparse.ArgumentParser(description="Test Meta + Drive connectivity")
    parser.add_argument("--client", default=None, help="Client slug")
    parser.add_argument("--drive", default=None, help="Drive folder URL to test")
    args = parser.parse_args()

    print("Loading config...")
    try:
        config = load_config(client_slug=args.client)
    except FileNotFoundError as e:
        print(f"[FAIL] {e}")
        sys.exit(1)

    errors = validate_config(config)
    if errors:
        print("\nConfig errors:")
        for err in errors:
            print(f"  - {err}")
        sys.exit(1)

    print("\nRunning Meta pre-flight...")
    resolve_instagram(config)
    meta_errors = run_preflight(config)

    drive_ok = True
    if args.drive:
        print("\nTesting Drive folder access...")
        drive_ok = test_drive(args.drive)

    if meta_errors or not drive_ok:
        print("\nFAILED — fix errors above before launching")
        sys.exit(1)

    print("\nAll good. Ready to launch.")


if __name__ == "__main__":
    main()
