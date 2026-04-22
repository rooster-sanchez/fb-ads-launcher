#!/usr/bin/env python3
"""
List Custom Audiences — all custom/lookalike audiences in an ad account.
Use this to find audience IDs for your manifest's lookalike targeting.

Usage:
    python3 scripts/list_custom_audiences.py
    python3 scripts/list_custom_audiences.py --client my_brand
    python3 scripts/list_custom_audiences.py --filter lookalike
"""

import argparse
import sys
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPTS_DIR))

from config_loader import load_config
from meta_api import get_custom_audiences


def main():
    parser = argparse.ArgumentParser(
        description="List custom/lookalike audiences in a Meta ad account"
    )
    parser.add_argument("--client", default=None, help="Optional client slug")
    parser.add_argument("--filter", default="",
                        help="Filter by subtype (e.g., 'lookalike', 'custom')")
    args = parser.parse_args()

    config = load_config(client_slug=args.client)
    print(f"\nAd account: {config['fb_ad_account_id']}\n")

    audiences = get_custom_audiences(config)

    if args.filter:
        audiences = [
            a for a in audiences
            if args.filter.lower() in (a.get("subtype", "") or "").lower()
        ]

    if not audiences:
        print("No audiences found.")
        return

    print(f"{'ID':<25} {'Subtype':<15} {'Size':<12} Name")
    print("-" * 80)
    for aud in audiences:
        size = aud.get("approximate_count", 0)
        size_str = f"{size:,}" if size else "N/A"
        print(f"{aud['id']:<25} {aud.get('subtype', 'N/A'):<15} {size_str:<12} {aud['name']}")

    print(f"\nTotal: {len(audiences)} audience(s)")
    print("\nPaste these IDs into your manifest's targeting.custom_audience_ids array.")


if __name__ == "__main__":
    main()
