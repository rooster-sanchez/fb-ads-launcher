# Example campaign

This folder is a ready-to-run reference campaign. It's what the launcher expects to find when you point it at a folder.

## Structure

```
example-campaign/
├── manifest.json          ← campaign + ad set + ad definitions
└── creatives/             ← image/video files referenced by filename
    ├── static_01.jpg
    └── static_02.jpg
```

## Run it (dry run — no Meta writes)

From the repo root:

```bash
python3 scripts/main.py --source local --folder example-campaign --dry-run
```

You should see the launcher parse the manifest, validate it, and print the plan.

## Run it for real

```bash
python3 scripts/main.py --source local --folder example-campaign
```

This creates **one campaign**, **one ad set**, and **two ads** in your Meta ad account — all **PAUSED**. Nothing spends money until you explicitly activate.

To activate after reviewing:

```bash
python3 scripts/activate_ads.py <campaign_id_from_output>
```

## manifest.json field reference

### `campaign`
| Field | Required | Notes |
|---|---|---|
| `name` | yes | Campaign name shown in Ads Manager |
| `objective` | yes | `OUTCOME_TRAFFIC`, `OUTCOME_SALES`, `OUTCOME_LEADS`, `OUTCOME_AWARENESS`, `OUTCOME_ENGAGEMENT`, `OUTCOME_APP_PROMOTION` |
| `daily_budget_usd` | yes | Default budget for ad sets that don't specify their own |
| `buying_type` | no | `AUCTION` (default) or `RESERVED` |
| `special_ad_categories` | no | Empty list for regular ads; `["CREDIT"]`, `["EMPLOYMENT"]`, `["HOUSING"]`, `["FINANCIAL_PRODUCTS_SERVICES"]`, or `["ISSUES_ELECTIONS_POLITICS"]` as required by Meta |

### `ad_sets[].targeting`
| Field | Required | Notes |
|---|---|---|
| `type` | yes | `broad`, `lookalike`, or `interest` |
| `geo` | yes | Array of ISO country codes, e.g. `["US"]`, `["US", "CA"]` |
| `age_min` / `age_max` | yes | 18–65 |
| `genders` | no | `["all"]` (default), `["male"]`, or `["female"]` |
| `custom_audience_ids` | for lookalike | List of Meta audience IDs — use `python3 scripts/list_custom_audiences.py` to find them |
| `interest_keywords` | for interest | List of search terms; top 3 interests per keyword get used |

### `ad_sets[].ads[]`
| Field | Required | Notes |
|---|---|---|
| `name` | yes | Ad name shown in Ads Manager |
| `creative_file` | yes | Path relative to the folder root (e.g. `creatives/hook.mp4`) |
| `primary_text` | yes | Main body copy |
| `headline` | yes | Short headline shown under image |
| `description` | no | Subheadline, shown on desktop feed only |
| `cta` | yes | `SHOP_NOW`, `LEARN_MORE`, `SIGN_UP`, `SUBSCRIBE`, etc. |
| `landing_url` | yes | Full destination URL, e.g. `https://example.com/product` |

## Using with Drive

Upload this folder (with your real creatives + edited `manifest.json`) to Google Drive. Right-click → Share → **Anyone with the link** → **Viewer**. Copy the folder URL.

```bash
python3 scripts/main.py --source drive --folder "https://drive.google.com/drive/folders/YOUR_FOLDER_ID"
```

First run opens a browser for OAuth consent (Drive API read-only). Subsequent runs reuse the saved token.
