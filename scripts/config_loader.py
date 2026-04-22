#!/usr/bin/env python3
from __future__ import annotations
"""
Config Loader for FB Ads Launcher (public Drive edition).

Loads Meta credentials and per-client ad-account config from either:
  - `clients/<slug>/fb_ads_config.json` + env vars  (agency-style, multi-client)
  - env vars only                                   (single-brand mode)

Usage:
    from config_loader import load_config
    config = load_config(client_slug="ts_twelve_south")  # or None
"""

import json
import os
from pathlib import Path

from dotenv import load_dotenv

WORKSPACE_ROOT = Path(__file__).resolve().parents[1]


def load_config(client_slug: str | None = None) -> dict:
    """Load Meta credentials + ad account settings.

    Resolution order for each field:
      1. Env var (from .env or shell)
      2. clients/<slug>/fb_ads_config.json (if client_slug given and file exists)
      3. Default
    """
    root_env = WORKSPACE_ROOT / ".env"
    if root_env.exists():
        load_dotenv(root_env)

    ads_config: dict = {}
    if client_slug:
        config_path = WORKSPACE_ROOT / "clients" / client_slug / "fb_ads_config.json"
        if config_path.exists():
            with open(config_path) as f:
                ads_config = json.load(f)
        else:
            raise FileNotFoundError(
                f"No config file at {config_path}. "
                f"Copy clients/_example/fb_ads_config.json and fill in your Meta IDs, "
                f"or omit --client to use env vars only."
            )

    return {
        "fb_access_token": os.getenv("FB_ACCESS_TOKEN", ""),
        "fb_ad_account_id": os.getenv("FB_AD_ACCOUNT_ID", "") or ads_config.get("fb_ad_account_id", ""),
        "fb_page_id": os.getenv("FB_PAGE_ID", "") or ads_config.get("fb_page_id", ""),
        "instagram_user_id": os.getenv("INSTAGRAM_USER_ID", "") or ads_config.get("instagram_user_id", ""),
        "default_pixel_id": os.getenv("DEFAULT_PIXEL_ID", "") or ads_config.get("default_pixel_id", ""),
        "default_optimization_goal": ads_config.get("default_optimization_goal", "OFFSITE_CONVERSIONS"),
        "default_billing_event": ads_config.get("default_billing_event", "IMPRESSIONS"),
        "default_geo_locations": ads_config.get("default_geo_locations", {"countries": ["US"]}),
        "naming_convention": ads_config.get("naming_convention", {}),
        "utm_defaults": ads_config.get("utm_defaults", {}),
        "slack_webhook_url": os.getenv("SLACK_WEBHOOK_URL", ""),
        "client_slug": client_slug or "",
    }


def validate_config(config: dict) -> list[str]:
    """Return a list of error messages. Empty = valid."""
    errors = []
    if not config["fb_access_token"]:
        errors.append("FB_ACCESS_TOKEN is missing — set in .env")
    if not config["fb_ad_account_id"]:
        errors.append("FB_AD_ACCOUNT_ID is missing — set in .env or client config")
    if not config["fb_page_id"]:
        errors.append("FB_PAGE_ID is missing — set in .env or client config")

    if not config.get("instagram_user_id"):
        print("  [WARN] instagram_user_id is empty — ads will be Facebook-only (can be auto-resolved from the page)")
    opt_goal = config.get("default_optimization_goal", "")
    if "CONVERSION" in opt_goal.upper() and not config.get("default_pixel_id"):
        print("  [WARN] default_pixel_id is empty but optimization goal uses conversions — tracking may not work")

    return errors


def build_name(template: str, **kwargs) -> str:
    """Render a naming-convention template with values."""
    try:
        return template.format(**kwargs)
    except KeyError as e:
        raise ValueError(f"Naming template requires {e} but it was not provided")
