#!/usr/bin/env python3
from __future__ import annotations
"""
FB Ads Launcher — Main Orchestrator (Drive / local folder edition)

Reads a manifest.json from a Google Drive folder or a local folder,
uploads creatives to Meta, and creates campaign / ad sets / ads — all PAUSED.

Usage:
    # Drive folder
    python3 scripts/main.py --source drive --folder "https://drive.google.com/drive/folders/ABC123"

    # Local folder
    python3 scripts/main.py --source local --folder ./example-campaign

    # Dry run (no Meta API writes)
    python3 scripts/main.py --source local --folder ./example-campaign --dry-run

    # Multi-client setup: load clients/<slug>/fb_ads_config.json
    python3 scripts/main.py --source local --folder ./example-campaign --client my_brand

Objects are created PAUSED. Use activate_ads.py to go live.
"""

import argparse
import json
import sys
from datetime import datetime
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPTS_DIR))

from config_loader import load_config, validate_config
from drive_reader import load_batch_brief
from meta_api import (
    MetaApiError,
    create_ad,
    create_ad_creative,
    create_adset,
    create_campaign,
    delete_object,
    detect_media_type,
    upload_image,
    upload_video,
)
from preflight import resolve_instagram, run_preflight

try:
    from notifier import notify_failure, notify_success
except ImportError:
    notify_success = None
    notify_failure = None


def validate_brief(brief: dict) -> list[str]:
    errors = []
    if not brief.get("campaign_name"):
        errors.append("Missing campaign.name in manifest")
    if not brief.get("ad_sets"):
        errors.append("Manifest has no ad_sets")
    for i, adset in enumerate(brief.get("ad_sets", [])):
        aname = adset.get("name", f"adset_{i+1}")
        if not adset.get("ads"):
            errors.append(f"Ad set '{aname}' has no ads")
        for j, ad in enumerate(adset.get("ads", [])):
            adname = ad.get("name", f"ad_{j+1}")
            if not ad.get("creative_path"):
                errors.append(f"Ad '{adname}' missing creative_path")
            if not ad.get("headline"):
                errors.append(f"Ad '{adname}' missing headline")
            if not ad.get("primary_text"):
                errors.append(f"Ad '{adname}' missing primary_text")
            if not ad.get("landing_url"):
                errors.append(f"Ad '{adname}' missing landing_url")
    return errors


def _upload_creative(config: dict, creative_path: str) -> dict:
    """Upload a local file to Meta. Returns {'type': 'image'|'video', 'ref': hash_or_id}."""
    media_type = detect_media_type(creative_path)
    if media_type == "image":
        ref = upload_image(config, creative_path)
    else:
        ref = upload_video(config, creative_path)
    return {"type": media_type, "ref": ref}


def _build_url_with_utms(url: str, utm_defaults: dict, campaign_name: str) -> str:
    if not utm_defaults:
        return url
    resolved = {}
    for k, v in utm_defaults.items():
        if isinstance(v, str) and "{" in v and "{{" not in v:
            try:
                resolved[k] = v.format(campaign_name=campaign_name)
            except KeyError:
                resolved[k] = v
        else:
            resolved[k] = v
    sep = "&" if "?" in url else "?"
    params = "&".join(f"{k}={v}" for k, v in resolved.items())
    return f"{url}{sep}{params}" if params else url


def _write_results_json(folder: str, results: dict) -> Path:
    """Write a results.json alongside the source folder (or in /tmp for Drive)."""
    folder_path = Path(folder)
    if not folder_path.exists() or not folder_path.is_dir():
        folder_path = Path("/tmp")
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    out = folder_path / f"results_{ts}.json"
    with open(out, "w") as f:
        json.dump(results, f, indent=2, default=str)
    print(f"\n  Results written to: {out}")
    return out


def run_launcher(source: str, folder: str, client_slug: str | None,
                 dry_run: bool = False) -> dict:
    header = f"FB Ads Launcher — {source}:{folder}"
    print(f"\n{'='*60}\n{header}\nMode: {'DRY RUN' if dry_run else 'LIVE'}\n{'='*60}")

    print("\n1. Loading configuration...")
    config = load_config(client_slug=client_slug)
    config_errors = validate_config(config)
    if config_errors:
        if dry_run:
            print("  [DRY RUN] Config has missing fields (ignored for dry-run):")
            for err in config_errors:
                print(f"    - {err}")
        else:
            raise ValueError(f"Configuration errors: {'; '.join(config_errors)}")
    else:
        print("  Config loaded")

    print("\n2. Reading manifest...")
    brief = load_batch_brief(source, folder, config)
    print(f"  Campaign: {brief['campaign_name']}")
    print(f"  Objective: {brief['objective']}")
    print(f"  Ad sets: {len(brief['ad_sets'])}")

    print("\n3. Validating brief...")
    brief_errors = validate_brief(brief)
    if brief_errors:
        raise ValueError(f"Brief validation errors: {'; '.join(brief_errors)}")
    print("  Brief is valid")

    if not dry_run:
        print("\n4. Resolving Instagram account...")
        resolve_instagram(config)

        print("\n5. Pre-flight checks...")
        preflight_errors = run_preflight(config)
        if preflight_errors:
            raise ValueError(f"Pre-flight failed: {'; '.join(preflight_errors)}")
        print("  All pre-flight checks passed")
    else:
        print("\n4. Skipping Instagram resolution + pre-flight (dry run)")

    created_objects: list[tuple[str, str, bool]] = []
    campaign_id = None
    ad_results: list[dict] = []

    try:
        # Campaign
        print(f"\n6. Creating campaign: {brief['campaign_name']}...")
        if dry_run:
            campaign_id = "DRY_RUN_CAMPAIGN"
            print(f"  [DRY RUN] Would create campaign '{brief['campaign_name']}' "
                  f"(objective={brief['objective']}, budget=${brief['daily_budget_cents']/100}/day)")
        else:
            campaign_id = create_campaign(
                config,
                name=brief["campaign_name"],
                objective=brief["objective"],
                status="PAUSED",
            )
            created_objects.append(("campaign", campaign_id, True))

        utm_defaults = config.get("utm_defaults", {})

        # Ad sets + ads
        for i, adset in enumerate(brief["ad_sets"]):
            print(f"\n7.{i+1}. Ad set: {adset['name']}")
            budget_cents = adset.get("daily_budget_cents") or brief["daily_budget_cents"]

            if dry_run:
                adset_id = f"DRY_RUN_ADSET_{i+1}"
                print(f"  [DRY RUN] Would create ad set (${budget_cents/100}/day)")
                print(f"  [DRY RUN] Targeting: {json.dumps(adset['targeting_spec'], indent=2)}")
            else:
                adset_id = create_adset(
                    config,
                    campaign_id=campaign_id,
                    name=adset["name"],
                    targeting=adset["targeting_spec"],
                    daily_budget_cents=budget_cents,
                    optimization_goal=adset["optimization_goal"],
                    billing_event=adset["billing_event"],
                    status="PAUSED",
                )
                created_objects.append(("adset", adset_id, True))

            for j, ad in enumerate(adset["ads"]):
                print(f"\n  Ad {j+1}: {ad['name']}")
                print(f"    Creative: {Path(ad['creative_path']).name}")
                print(f"    Headline: {ad['headline']}")
                print(f"    Primary text: {ad['primary_text'][:80]}...")
                print(f"    CTA: {ad['cta']}")
                print(f"    URL: {ad['landing_url']}")

                final_url = _build_url_with_utms(
                    ad["landing_url"], utm_defaults, brief["campaign_name"]
                )

                if dry_run:
                    ad_results.append({
                        "ad_name": ad["name"],
                        "ad_id": "DRY_RUN",
                        "creative_id": "DRY_RUN",
                        "creative_file": ad["creative_path"],
                    })
                    continue

                media = _upload_creative(config, ad["creative_path"])
                print(f"    Uploaded {media['type']}: {media['ref']}")

                creative_id = create_ad_creative(
                    config,
                    name=f"{ad['name']}_creative",
                    media_type=media["type"],
                    media_ref=media["ref"],
                    headline=ad["headline"],
                    primary_text=ad["primary_text"],
                    description=ad["description"],
                    destination_url=final_url,
                    cta=ad["cta"],
                )

                ad_id = create_ad(config, ad["name"], adset_id, creative_id)
                created_objects.append(("ad", ad_id, True))

                ad_results.append({
                    "ad_name": ad["name"],
                    "ad_id": ad_id,
                    "creative_id": creative_id,
                    "creative_file": ad["creative_path"],
                    "media_type": media["type"],
                })

    except (MetaApiError, ValueError, RuntimeError) as e:
        print(f"\nERROR: {e}")
        if not dry_run and created_objects:
            print("Rolling back newly created objects...")
            for obj_type, obj_id, _ in reversed(created_objects):
                try:
                    delete_object(config, obj_id)
                    print(f"  Rolled back {obj_type}: {obj_id}")
                except Exception as rollback_err:
                    print(f"  Rollback FAILED for {obj_type} {obj_id}: {rollback_err}")

        if notify_failure and config.get("slack_webhook_url"):
            try:
                notify_failure(
                    config["slack_webhook_url"],
                    client_slug=client_slug or "unknown",
                    error=str(e),
                    created_objects=created_objects,
                    task_url=brief.get("source_ref", ""),
                )
            except Exception:
                pass
        raise

    adset_ids = [i for t, i, _ in created_objects if t == "adset"] or [
        f"DRY_RUN_ADSET_{i+1}" for i in range(len(brief["ad_sets"]))
    ]
    ads_manager_url = (
        f"https://adsmanager.facebook.com/adsmanager/manage/campaigns"
        f"?act={config.get('fb_ad_account_id', '')}"
    )

    summary = {
        "campaign_name": brief["campaign_name"],
        "campaign_id": campaign_id,
        "adset_ids": adset_ids,
        "ad_results": ad_results,
        "ads_manager_url": ads_manager_url,
        "source": source,
        "source_ref": brief["source_ref"],
        "dry_run": dry_run,
        "launched_at": datetime.now().isoformat(),
    }

    print(f"\n{'='*60}\nSUMMARY\n{'='*60}")
    print(f"Campaign ID: {campaign_id}")
    print(f"Ad set(s): {', '.join(adset_ids)}")
    print(f"Ads created: {len(ad_results)}")
    for r in ad_results:
        print(f"  - {r['ad_name']} (ID: {r.get('ad_id', 'N/A')})")
    print(f"Status: ALL PAUSED")

    if not dry_run:
        print(f"\nView in Ads Manager: {ads_manager_url}")
        print(f"\nTo activate:")
        print(f"  python3 scripts/activate_ads.py {campaign_id}")
        _write_results_json(brief.get("local_folder", "/tmp"), summary)

        if notify_success and config.get("slack_webhook_url"):
            try:
                notify_success(
                    config["slack_webhook_url"],
                    client_slug=client_slug or "",
                    campaign_name=brief["campaign_name"],
                    campaign_id=campaign_id,
                    adset_id=", ".join(adset_ids),
                    num_ads=len(ad_results),
                    daily_budget=brief["daily_budget_cents"] / 100,
                    ads_manager_url=ads_manager_url,
                )
            except Exception as e:
                print(f"  Warning: Slack notification failed: {e}")

    print("\nDone.")
    return summary


def main():
    parser = argparse.ArgumentParser(
        description="Launch Facebook/Meta ads from a Drive folder or local folder with manifest.json"
    )
    parser.add_argument("--source", choices=["drive", "local"], required=True,
                        help="Where the folder lives")
    parser.add_argument("--folder", required=True,
                        help="Drive folder URL, or local folder path")
    parser.add_argument("--client", default=None,
                        help="Optional client slug — loads clients/<slug>/fb_ads_config.json")
    parser.add_argument("--dry-run", action="store_true",
                        help="Print the plan without calling Meta API")
    args = parser.parse_args()

    try:
        run_launcher(args.source, args.folder, args.client, dry_run=args.dry_run)
    except Exception as e:
        print(f"\nFATAL: {e}")
        sys.exit(1)


if __name__ == "__main__":
    main()
