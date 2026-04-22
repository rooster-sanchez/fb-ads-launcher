#!/usr/bin/env python3
"""
Drive (or local) folder reader for FB Ads Launcher.

Reads a `manifest.json` from a Google Drive folder or a local folder,
resolves creative file paths to local disk, and returns a normalized
`batch_brief` dict that `main.py` consumes.
"""

from __future__ import annotations

import json
import tempfile
from pathlib import Path

from targeting import build_targeting_spec


CTA_WHITELIST = {
    "SHOP_NOW", "LEARN_MORE", "SIGN_UP", "DOWNLOAD", "GET_OFFER",
    "BOOK_NOW", "SUBSCRIBE", "CONTACT_US", "APPLY_NOW", "GET_QUOTE",
    "ORDER_NOW", "SEE_MENU", "LISTEN_NOW", "WATCH_MORE", "DONATE_NOW",
    "NO_BUTTON",
}


def _load_manifest(folder_path: Path) -> dict:
    manifest_path = folder_path / "manifest.json"
    if not manifest_path.exists():
        raise FileNotFoundError(
            f"No manifest.json found in {folder_path}. "
            f"See example-campaign/manifest.json for the expected schema."
        )
    with open(manifest_path) as f:
        return json.load(f)


def _resolve_drive_folder(folder_url: str) -> Path:
    """Download a Drive folder to a temp dir and return the local path."""
    from drive_client import download_folder  # local import; Drive deps optional

    dest = Path(tempfile.mkdtemp(prefix="fb-ads-launcher-drive-"))
    print(f"  Downloading Drive folder to {dest}...")
    download_folder(folder_url, dest_dir=str(dest))
    print(f"  Downloaded.")
    return dest


def _resolve_local_folder(folder_path: str) -> Path:
    p = Path(folder_path).expanduser().resolve()
    if not p.exists():
        raise FileNotFoundError(f"Local folder does not exist: {p}")
    if not p.is_dir():
        raise NotADirectoryError(f"Path is not a directory: {p}")
    return p


def _manifest_targeting_to_batch_fields(targeting: dict) -> dict:
    """Translate the manifest targeting shape into the batch_fields shape
    that targeting.build_targeting_spec() expects.
    """
    t_type = str(targeting.get("type", "broad")).lower()
    age_min = targeting.get("age_min", 18)
    age_max = targeting.get("age_max", 65)

    genders = targeting.get("genders", ["all"])
    if isinstance(genders, str):
        genders = [genders]
    gender = genders[0] if genders else "all"

    return {
        "targeting": t_type,
        "age_range": f"{age_min}-{age_max}",
        "gender": gender,
        "custom_audience_ids": targeting.get("custom_audience_ids", []),
        "interest_keywords": ",".join(targeting.get("interest_keywords", [])),
    }


def _normalize_ad(ad: dict, folder_root: Path) -> dict:
    name = str(ad.get("name", "")).strip()
    if not name:
        raise ValueError(f"Ad is missing 'name': {ad}")

    creative_file = str(ad.get("creative_file", "")).strip()
    if not creative_file:
        raise ValueError(f"Ad '{name}' is missing 'creative_file'")

    creative_path = (folder_root / creative_file).resolve()
    if not creative_path.exists():
        raise FileNotFoundError(
            f"Ad '{name}' references '{creative_file}' but "
            f"{creative_path} does not exist."
        )

    cta = str(ad.get("cta", "LEARN_MORE")).strip().upper()
    if cta not in CTA_WHITELIST:
        print(f"  Warning: CTA '{cta}' is not in the known set {sorted(CTA_WHITELIST)}")

    return {
        "name": name,
        "creative_path": str(creative_path),
        "primary_text": str(ad.get("primary_text", "")).strip(),
        "headline": str(ad.get("headline", "")).strip(),
        "description": str(ad.get("description", "")).strip(),
        "cta": cta,
        "landing_url": str(ad.get("landing_url", "")).strip(),
    }


def _normalize_adset(adset: dict, config: dict, folder_root: Path) -> dict:
    name = str(adset.get("name", "")).strip()
    if not name:
        raise ValueError("Ad set is missing 'name'")

    targeting_manifest = adset.get("targeting", {})
    targeting_batch = _manifest_targeting_to_batch_fields(targeting_manifest)

    geo = targeting_manifest.get("geo")
    if geo:
        config = {**config, "default_geo_locations": {"countries": geo}}

    targeting_spec = build_targeting_spec(config, targeting_batch)

    ads_raw = adset.get("ads", [])
    if not ads_raw:
        raise ValueError(f"Ad set '{name}' has no ads")
    ads = [_normalize_ad(a, folder_root) for a in ads_raw]

    daily_budget_cents = None
    if "daily_budget_usd" in adset:
        daily_budget_cents = int(float(adset["daily_budget_usd"]) * 100)

    return {
        "name": name,
        "targeting_spec": targeting_spec,
        "optimization_goal": adset.get(
            "optimization_goal",
            config.get("default_optimization_goal", "OFFSITE_CONVERSIONS"),
        ),
        "billing_event": adset.get(
            "billing_event",
            config.get("default_billing_event", "IMPRESSIONS"),
        ),
        "daily_budget_cents": daily_budget_cents,
        "ads": ads,
    }


def load_batch_brief(source: str, folder: str, config: dict) -> dict:
    """Main entry point. Download/resolve the folder, parse manifest.json,
    return a normalized batch_brief dict ready for main.py orchestration.
    """
    if source == "drive":
        folder_root = _resolve_drive_folder(folder)
    elif source == "local":
        folder_root = _resolve_local_folder(folder)
    else:
        raise ValueError(f"Unknown source '{source}' — expected 'drive' or 'local'")

    manifest = _load_manifest(folder_root)

    campaign = manifest.get("campaign", {})
    campaign_name = str(campaign.get("name", "")).strip()
    if not campaign_name:
        raise ValueError("manifest.json is missing campaign.name")

    daily_budget_usd = campaign.get("daily_budget_usd")
    daily_budget_cents = (
        int(float(daily_budget_usd) * 100) if daily_budget_usd is not None else 0
    )

    adsets_raw = manifest.get("ad_sets", [])
    if not adsets_raw:
        raise ValueError("manifest.json has no ad_sets")

    adsets = [_normalize_adset(a, config, folder_root) for a in adsets_raw]

    return {
        "campaign_name": campaign_name,
        "objective": str(campaign.get("objective", "OUTCOME_TRAFFIC")).upper(),
        "daily_budget_cents": daily_budget_cents,
        "buying_type": str(campaign.get("buying_type", "AUCTION")).upper(),
        "special_ad_categories": campaign.get("special_ad_categories", []),
        "local_folder": str(folder_root),
        "source": source,
        "source_ref": folder,
        "ad_sets": adsets,
    }


if __name__ == "__main__":
    import sys
    from config_loader import load_config

    if len(sys.argv) < 3:
        print("Usage: python3 drive_reader.py <drive|local> <url_or_path>")
        sys.exit(1)

    source = sys.argv[1]
    folder = sys.argv[2]
    cfg = load_config(client_slug=None)
    brief = load_batch_brief(source, folder, cfg)
    print(json.dumps(brief, indent=2, default=str))
