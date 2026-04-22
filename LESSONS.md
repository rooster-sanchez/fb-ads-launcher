# Lessons Learned — Meta Marketing API v25.0

Things I learned the hard way building this. Most of these aren't in Meta's docs. If you extend the launcher, hit any of these cases, or port the code to a newer API version, read this first.

## Campaign + ad set creation

- `special_ad_categories` must be sent as the **string `"[]"`**, not an empty array. Serialization quirk.
- ABO campaigns need `is_adset_budget_sharing_enabled: false`.
- Ad sets need `bid_strategy: "LOWEST_COST_WITHOUT_CAP"` and `targeting_automation: {advantage_audience: 0}` inside the targeting spec. Without the `targeting_automation` flag, Meta silently overrides your targeting with "Advantage Audience" broad-signals mode.
- **API version stays current.** Meta deprecates endpoints aggressively. Currently on v25.0 (`meta_api.py:API_VERSION`). Symptoms of stale version: PAC creatives break, old error subcodes, silently-dropped fields.

## `excluded_custom_audiences` — hidden trap

On v25.0, Meta will accept three different ways of sending exclusion audiences, but **only one actually works**:

| Where you put it | What happens |
|---|---|
| Top-level `excluded_custom_audiences` param | `{success: true}` but audiences are never stored. Silent failure. |
| `targeting.exclusions.custom_audiences` | Rejected with subcode 1870221. |
| `targeting.excluded_custom_audiences` (inside the targeting JSON) | ✅ Persists correctly. |

`create_adset()` always injects into the targeting dict before `json.dumps`.

## Instagram placements

- Use `instagram_user_id`, not `instagram_actor_id` — the latter is deprecated.
- Error 36106 means the Instagram ID is from a legacy endpoint. Resolve a current one via `GET /{page_id}?fields=instagram_business_account,connected_instagram_account` or `/instagram_accounts` edge.
- If no IG is available, pre-flight passes with a warning and `create_adset()` auto-restricts to Facebook-only placements. Launching a creative that references IG into an FB-only ad set fails with subcode 1772103 ("Falta la cuenta de Instagram").
- Some pages have no IG connected — that's fine. Facebook-only ads work.

## Video uploads

- Files > 50 MB must use Meta's chunked upload protocol (`upload_phase=start/transfer/finish`). A single-request upload returns HTTP 413 with an empty body — the CDN/proxy rejects it before Meta's API sees it. Threshold in `meta_api.py:CHUNKED_UPLOAD_THRESHOLD`.
- Video ad creatives need a thumbnail (`image_url` in `video_data`). Fetch via `GET /{video_id}/thumbnails`.

## Paragraph breaks in primary text

Meta's renderer collapses single `\n` in ad body copy — you need `\n\n` for a visible paragraph break. The `drive_reader.py` normalizer (`_normalize_line_breaks`) converts any run of newlines to `\n\n` before the text ever reaches Meta.

## Rollback safety

- Rollback only deletes **NEWLY CREATED** objects (tracked via `is_new=True` in `created_objects`). Never deletes anything the user already had.
- `DELETE /{campaign_id}` is a **hard delete** — cannot restore by setting `status=PAUSED`. If you want soft-delete, use `status=ARCHIVED` instead.
- Cannot fetch DELETED objects via list endpoints — `GET /act_{id}/campaigns?effective_status=["DELETED"]` returns error 100 subcode 1815001. Exclude `DELETED` from status filters.

## PAC (Placement Asset Customization)

- On v25.0, PAC creatives require `ad_formats: ["SINGLE_IMAGE"]` or `["SINGLE_VIDEO"]` in `asset_feed_spec`. Do NOT include `optimization_type` — that triggers deprecated Segment Asset Customization.
- PAC customization rules must combine FB+IG placements in the same rule, not split them per-platform — otherwise Meta returns "duplicate ad asset values".
- If two media slots share the same hash or video_id, merge their placement labels onto one media entry. Duplicate asset values are rejected.
- Customization rules must only reference placements that are actually enabled on the ad set. Facebook-only ad sets must not include `instagram_positions` in any rule.

## Flexible (dynamic creative) ads

- An ad set with `is_dynamic_creative=true` allows only **one ad**. Mixing a dynamic creative with other ads in the same ad set fails with subcode 1885553.
- Flex creatives cannot mix images and videos. `asset_feed_spec` must use either `images` + `ad_formats: ["SINGLE_IMAGE"]` or `videos` + `ad_formats: ["SINGLE_VIDEO"]`, never both. When both types are present, drop videos and use images only.

## Pre-flight

- Pre-flight checks must run **before** any Meta object creation. Otherwise a failure at creative-creation time leaves orphaned campaigns/ad sets in the account.
- `preflight.py` and `meta_api.py` must stay on the same API version. Mismatches cause inconsistent behavior from the same token.
