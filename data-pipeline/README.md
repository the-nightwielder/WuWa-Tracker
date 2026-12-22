# WuWa Tracker data pipeline

This pipeline collects public Wuthering Waves news and schedule information, normalizes it, and writes `feed.json` for the Android app. It is an unofficial community project; source content can be incomplete or incorrect.

## Sources and labels

Sources are configured in [`sources.json`](sources.json). The pipeline does not require an X/Twitter API token and does not bypass site access controls.

An item is labeled `OFFICIAL` only when publisher metadata identifies an approved Kuro Games domain or the official Wuthering Waves X account; a source's configured category alone is not enough. Items from sources configured as `leak-community`, and other items whose title or summary contains leak-related terms, are labeled `LEAK`. This label does not confirm a claim.

The pipeline reads Google News RSS search results (with a 7-day time filter `when:7d` for X search queries), Prydwen and Game8 schedule snapshots, and Kuro Games' official news JSON index. Each remote response is limited to 10 MiB. Official and Leak X post caps are set to **6 posts each**, and news article sections are expanded up to **35 articles**. Source failures are recorded in `sourceHealth` where possible, and one failed source does not prevent other sources from being processed.

### Per-Server Banner Timer Synchronization

- **Hybrid Game8-Primary & Prydwen-Enrichment Hierarchy:** Game8 is the primary source of truth for **Active** and **Upcoming** 5★ character names, display order, and weapon order (accumulating secondary `5★ Limited Rate-Up` collab tables into the Active phase card). Prydwen supplies **Teased** (`TBA`) characters, explicit signature weapon prose (`"is <Character>'s signature Weapon"`), image fallbacks, and full roster fallback when Game8 is unavailable.
- **Per-Server Timer Extraction & Precedence:** The scraper extracts regional countdown attributes (`data-start-na`, `data-start-eu`, `data-start-asia`, and Game8 `js-saola-timer` timestamps) to compute start and end times for all regional servers (**AMERICA**, **EUROPE**, **ASIA**, **HMT**, and **SEA**). For Active and Upcoming schedules, timing prefers explicit Game8 article dates first, then Prydwen's explicit `data-banner-timer` schedule (when all 5 servers are present), and falls back to Game8 overview countdown math (`timingBasis`) only when neither explicit source is available. Game8 date-range parsing supports `until`, validates `1..60` day spans, and normalizes obvious past-year typos on Phase 2 start dates when month/day match Phase 1's end date.
- **Prydwen Slug Deduplication & Wildcard Teased Survival:** Character links are deduplicated by `/characters/<slug>` with visible-text priority (`banner-name` > visible text > `img alt` > `aria-label` > URL slug). `TEASED` rows with wildcard versions (e.g., `4.X` or any future `N.X`) are retained unless their major version is strictly older than `live_version`'s major version.
- **Cloud Weapon Registry & Safe Auto-Learning:** Loads a persistent repository registry (`weapon_registry.json`) and auto-learns **only** from explicit Prydwen signature prose pairs or clean same-length Game8 `(character, weapon)` lists (case-insensitive dedup; no blind positional `zip()`). The cumulative mapping is embedded directly into `feed.json` under `weaponDetails`.
- **Artwork Ingestion Hierarchy:** Primary image queries resolve through the Fandom Wiki MediaWiki API (`prop=pageimages`); Prydwen CDN (`cdn.prydwen.gg`) is used strictly as an automated fallback for unreleased weapons and teased resonators when wiki pages are pending.
- **5-Star Resonator Filtering:** Character links under 4-star secondary rate-ups and weapon rows inside shared Game8 tables are filtered out, ensuring clean 5-star banner titles for harmonization.
- **Dynamic Link Discovery & Overview Navigation:** Overview URLs navigate directly to primary banner guide pages while dynamically discovering new version banner guides to prevent Cloudflare challenge pages during automated GitHub Actions runs.

The live game version is taken only from a dated schedule snapshot marked as current and active at feed-generation time. Leak-community searches dynamically cover the next minor version, next major `.0` version, and any concrete future version discovered in live schedule snapshots (up to 3 candidates) so skipped patches like `3.8 → 4.0` (or any future `X.Y → (X+1).0` jump) are tracked automatically. Unversioned `TEASED` rows also prefer the lowest concrete future version discovered in snapshots before falling back to `minor + 1`. The app uses this metadata as part of its version-relevance filtering.

## Feed contents

The generated `feed.json` uses schema version 3 and includes:

- `news` — attributed articles and posts; eligible version targeting is included as `targetVersion`
- `versions`, `banners`, `activeBanners`, and `upcomingBanners` — version and banner information with source evidence
- `scheduleSnapshots` and `weaponDetails` — source-derived schedule snapshots and character-to-weapon details
- `resonators` and `upcomingResonators` — extracted character claims
- `events` — source-derived event and endgame dates
- `sourceHealth` and `policy` — source status and interpretation rules

Records retain source URLs and confidence information. Multiple sources can strengthen a claim, but community or leak claims are not automatically made official.

## Run locally

Run these commands from the repository root. Python 3.12 is used by the GitHub workflow.

```powershell
py -3.12 -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install --require-hashes -r data-pipeline/requirements.txt
python -m unittest discover -s tests -v
python data-pipeline/aggregator.py
```

The aggregator writes `data-pipeline/feed.json`. It makes requests to the configured public sources, so source availability and returned results can vary. The workflow runs the aggregator and publishes that run's generated feed to Pages.

### Update Python dependencies

Declare direct dependency ranges in `requirements.in`; commit both that file and the generated hash-locked `requirements.txt`. To regenerate the lock from the repository root:

```powershell
python -m pip install pip-tools
python -m piptools compile --generate-hashes --output-file=data-pipeline/requirements.txt --strip-extras data-pipeline/requirements.in
```

Review the resolved versions before committing. Install the resulting lock with `--require-hashes` as shown above.

## GitHub Actions and Pages

The `WuWa Intelligence Feed` workflow runs daily at 00:00 UTC, automatically triggers on repository pushes to `main`/`master`, and can also be started manually from the repository’s **Actions** tab. It installs the hash-locked dependencies, runs the security regression tests, builds the feed, and uploads **only** `feed.json` to GitHub Pages. A separate deployment job publishes that artifact with the Pages permissions it needs. The workflow does not commit the generated feed back to the repository.

After a successful Pages deployment, the Android app can retrieve the feed at:

```text
https://<github-user>.github.io/<repository>/feed.json
```

Do not commit credentials, signing keys, private data, or local build configuration. The published feed and its source links are public.

