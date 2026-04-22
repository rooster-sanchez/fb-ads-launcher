# FB Ads Launcher

Launch Facebook / Meta ads from a **Google Drive folder** (or a **local folder**) + one `manifest.json`. No Ads Manager clicking, no clipboard juggling, no Airtable required.

Drop your creatives in a folder, describe the campaign in a manifest, run one command. Ads appear **paused** in your Meta ad account.

```bash
python3 scripts/main.py --source local --folder example-campaign
```

Zero magic. The [example-campaign/](example-campaign/) folder is a working reference you can actually run.

## Why this exists

Every DTC brand I work with hits the same wall: someone (me, the client, a VA) has to sit in Ads Manager and manually click through the same 30-step workflow every time a new batch of creatives lands. This is a tool for skipping that.

Companion YouTube video walking through a real launch end-to-end: **[coming soon]**.

## What it does (and doesn't)

✅ Creates a campaign, an ad set, and multiple ads in one Meta API flow
✅ Reads from a Drive folder OR a local folder
✅ Uploads images and videos (handles chunked upload for large videos)
✅ Broad, lookalike, and interest targeting
✅ Creates everything **PAUSED** by default (zero risk of accidental spend)
✅ Dry-run mode (`--dry-run`) — see the plan before any API call
✅ Automatic rollback if anything fails mid-launch
✅ Optional Slack notifications on success/failure

❌ Doesn't schedule posts — this is ads, not content
❌ Doesn't create audiences — use Meta's Audience Manager, then reference IDs in the manifest
❌ Doesn't support Advantage+ Shopping Campaigns (yet)

## Setup

### 1. Install dependencies

```bash
python3 -m pip install -r requirements.txt
```

### 2. Meta API token

Create a **system user** in [Meta Business Manager](https://business.facebook.com/), assign it to your ad account with **Admin** access, and generate a long-lived token with these scopes:

- `ads_management`
- `business_management`
- `pages_show_list`
- `pages_read_engagement`

Put the token in `.env`:

```bash
cp .env.example .env
# then edit .env
```

```
FB_ACCESS_TOKEN=EAAxxxxxxxxxxxxxxxxxxxx
FB_AD_ACCOUNT_ID=1234567890          # without the "act_" prefix
FB_PAGE_ID=1234567890
INSTAGRAM_USER_ID=1234567890         # optional, auto-resolved from page if empty
DEFAULT_PIXEL_ID=1234567890          # optional, required for conversion campaigns
SLACK_WEBHOOK_URL=                   # optional
```

### 3. (Optional) Google Drive setup

Only needed if you want `--source drive`. Skip this if you'll always use local folders.

1. Go to [Google Cloud Console](https://console.cloud.google.com/) → create a project (or pick one).
2. Enable the **Google Drive API**.
3. Create **OAuth 2.0 Client ID** → Application type: **Desktop app**.
4. Download the JSON, save it as `.credentials/drive/client_secret.json`.
5. First run of `--source drive` opens a browser for consent. After that, it's silent.

### 4. Verify connectivity

```bash
python3 scripts/test_connection.py                            # Meta only
python3 scripts/test_connection.py --drive "<folder_url>"     # + Drive
```

## Usage

### Quickest smoke test

```bash
python3 scripts/main.py --source local --folder example-campaign --dry-run
```

Edit `example-campaign/manifest.json` and `example-campaign/creatives/` with your own copy and images, then drop `--dry-run` to launch for real.

### Drive folder

Put your manifest + creatives in a Google Drive folder, share it as **Anyone with the link → Viewer**, copy the folder URL, and:

```bash
python3 scripts/main.py --source drive --folder "https://drive.google.com/drive/folders/YOUR_ID"
```

### Activate after review

Every launch is PAUSED by default — nothing spends. After you verify the campaign looks right in Ads Manager:

```bash
python3 scripts/activate_ads.py <campaign_id>
```

### Agency / multi-client mode

If you run ads for multiple brands and want per-brand defaults (ad account ID, page ID, naming conventions, UTM defaults), create a client folder:

```
clients/my_brand/fb_ads_config.json
```

Copy [clients/_example/fb_ads_config.json](clients/_example/fb_ads_config.json) and fill in. Then:

```bash
python3 scripts/main.py --source local --folder ./campaigns/today --client my_brand
```

## Manifest schema

See [example-campaign/README.md](example-campaign/README.md) for the full field reference. At a glance:

```json
{
  "campaign": {
    "name": "2026-04-22_Demo_BroadTest_US",
    "objective": "OUTCOME_TRAFFIC",
    "daily_budget_usd": 20
  },
  "ad_sets": [
    {
      "name": "Broad_US_18-65",
      "targeting": { "type": "broad", "geo": ["US"], "age_min": 18, "age_max": 65 },
      "ads": [
        {
          "name": "Ad_01",
          "creative_file": "creatives/hook.jpg",
          "primary_text": "Your body copy.",
          "headline": "Your headline.",
          "cta": "SHOP_NOW",
          "landing_url": "https://example.com"
        }
      ]
    }
  ]
}
```

## Safety

This tool follows three rules I won't let slip:

1. **Everything is created PAUSED.** Activation is a separate command. No surprise spend.
2. **Rollback on failure.** If ad creation fails halfway, newly-created campaigns/ad sets/ads get deleted automatically. Existing objects are never touched.
3. **Never deletes existing Meta objects.** If it didn't create it during this run, it won't delete it.

Credentials never leave your machine — this is a CLI, not a SaaS.

## Project layout

```
scripts/
  main.py                  # orchestrator — the entry point
  drive_reader.py          # manifest.json parser (Drive or local)
  drive_client.py          # Google Drive folder downloader
  meta_api.py              # Meta Marketing API wrapper
  targeting.py             # Broad / lookalike / interest targeting builder
  preflight.py             # API connectivity checks
  config_loader.py         # env + client config loader
  activate_ads.py          # move PAUSED → ACTIVE
  test_connection.py       # sanity check Meta + Drive access
  notifier.py              # Slack notifications
  list_custom_audiences.py # list audience IDs for the manifest
example-campaign/          # working reference campaign (run with --dry-run)
clients/_example/          # template for multi-client setups
LESSONS.md                 # gotchas from building this against Meta API v25
```

## Troubleshooting

See [LESSONS.md](LESSONS.md) for the hard-won edge cases — things like Meta deprecating `excluded_custom_audiences` at the top level, Instagram ID 36106 errors, chunked video upload thresholds, and PAC vs. dynamic creative rules.

## License

MIT. Use it, fork it, adapt it. If the video helped you, a shoutout is appreciated.
