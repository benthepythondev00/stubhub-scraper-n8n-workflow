# StubHub Event Watch with n8n, Slack and Google Sheets

This repository contains an importable **n8n workflow** and a matching **GitHub Action** that run the [StubHub Event & Ticket Scraper](https://apify.com/benthepythondev/stubhub-scraper) Apify Actor on a schedule. Each run cleans the returned StubHub event records, compares them with the previous snapshot, reports new events, changed dates, times or venues, and events missing from a complete result, and sends a digest to Slack with optional Google Sheets rows. It is built for event aggregators, ticket resellers, team and venue marketers, and fans watching newly announced shows or schedule changes.

The workflow needs one Apify API token and n8n workflow static data. It needs no database, LLM key or separate scraping code. The Actor reads public StubHub event pages without a StubHub login or API key.

## What is in this repository

- `workflows/stubhub-event-watch.json`: importable n8n workflow with sticky notes, a Set node for every watch setting, event normalization, snapshot change detection, a Slack digest and Google Sheets append.
- `action.yml` and `scripts/run_stubhub_events.py`: composite GitHub Action and standard-library Python CLI that run the same Actor, write a JSON array of changed event rows plus a plain-text digest, and keep state in an optional JSON file.
- `examples/real-run.json`: five real event rows from the live Actor run on 17 December 2026 (run `Ida6luztxEfB7Ygnj`, dataset `slXtft8fErlKwSlDN`). Rows include `Philadelphia Phillies at Washington Nationals (Home Opener)` on 25 March 2027 and `Toronto Blue Jays at Baltimore Orioles (Home Opener)`.
- `examples/input-real-run.json`: the input used for the live run (`category: "mlb"`, `maxItems: 5`, `maxPages: 1`).
- `data/actor.json`: snapshot of the public Apify Store metadata and pricing events.
- `tests/`: offline tests for the workflow JSON, the Code node logic, the runner CLI and the published bundle.
- `docs/listing-research.md` and `docs/launch-plan.md`: listing research and launch notes.

## Quick start in n8n

1. Create an n8n **HTTP Request** credential of type **Header Auth**. Set the header name to `Authorization` and the value to `Bearer YOUR_APIFY_TOKEN` (the full header looks like `Authorization: Bearer YOUR_APIFY_TOKEN`). Never put a token in the workflow JSON.
2. In n8n, create a new workflow, choose **Import from File** and select `workflows/stubhub-event-watch.json`.
3. Open **Set watch settings** and edit the watch values. The default watches the `mlb` category with `maxItems` 10 and `maxPages` 1, and leaves the Slack webhook placeholder to replace.
4. Select your Header Auth credential on **Run StubHub Event Scraper**.
5. Replace the Slack webhook URL in **Set watch settings** and the Google Sheet ID on **Append to Google Sheets**. Disable either destination node if you only need one.
6. Click **Execute workflow** once to seed the snapshot, then activate **Daily schedule**. The first run reports every returned event as new. Later runs report only new events, changed event fields and events missing from a complete result.

If the Actor returns no rows, or every returned event matches the stored snapshot, the Code node returns no items and the Slack and Sheets nodes are skipped.

## Watch settings

| Setting | Default | What it does |
|---|---|---|
| `category` | `mlb` | StubHub category passed to the Actor. One of `mlb`, `nba`, `nfl`, `nhl`, `mls`, `college_football`, `college_basketball`, `tennis`, `golf`, `boxing`, `mma`, `wrestling`, `soccer`, `formula1`, `nascar`, `concerts`, `theater`, `comedy`, `broadway` or `music_festivals`. |
| `searchQuery` | empty | Team, artist or event search, such as `New York Yankees` or `Coldplay`. Takes priority over `category`. The Actor sends this to StubHub's `/secure/search` endpoint, which StubHub's robots.txt disallows; prefer category browsing when that matters to you. |
| `location` | empty | Optional city or region filter passed to the Actor, such as `New York`. |
| `maxItems` | `10` | Maximum events returned by the Actor. Accepts 1 to 1000. |
| `maxPages` | `1` | Maximum StubHub pages the Actor crawls. Accepts 1 to 20. |
| `includeSoldOut` | `false` | Keep events with no available tickets. |
| `keywordFilter` | empty | Comma-separated local include filter matched against event name, venue, city, state and category, such as `Yankees, Mets`. Case-insensitive. |
| `excludeKeyword` | empty | Comma-separated local exclude filter matched against event name, venue, city and state, such as `parking`. Case-insensitive. |
| `withinDays` | `0` | Local date window in days from today. `0` keeps every returned event. A positive number keeps events on or after today and on or before today plus the number of days; rows without a parseable date are excluded. |
| `slackWebhookUrl` | placeholder | Slack incoming webhook used by **Send Slack digest**. |

The HTTP Request node sends the Actor input schema fields `category`, `searchQuery`, `location`, `maxItems`, `maxPages` and `includeSoldOut`. `keywordFilter`, `excludeKeyword` and `withinDays` are applied locally in the Code node after the Actor returns rows.

## How event normalization works

Live StubHub rows need three cleanups before they are reliable in a schedule watch. The workflow and runner apply the same rules:

- **Event name:** strips the leading weekday line the Actor includes, so `Thu\nPhiladelphia Phillies at Washington Nationals (Home Opener)` becomes `Philadelphia Phillies at Washington Nationals (Home Opener)`.
- **Canonical URL:** drops tracking query parameters such as `qid`, `ut`, `lt`, `lg` and `backUrl`, keeping `https://www.stubhub.com/.../event/<id>/`. A changing tracking string between runs does not create an update.
- **Event date:** takes the date from the StubHub event URL slug such as `-3-25-2027/event/161965326/` when present, then falls back to the Actor's `date.month`, `date.day` and `date.year`. The live Actor defaulted `date.year` to 2026 for March 2027 events, so the URL slug keeps the year correct on those rows.
- **Event ID:** the numeric StubHub event ID from `/event/<id>/` in the URL, with a URL slug fallback when an event URL does not contain one.

The location fields `venue`, `city`, `state` and `country` are copied from the Actor. On 17 December 2026 four of the five sampled live rows returned empty `venue`, `city` and `state` values while `country` was `USA`, so the workflow does not invent them. They populate when the Actor's page parser finds the location block.

## How the change detection works

The Code node keeps a snapshot of every event it has seen in n8n workflow static data under `stubhubEventsSeen`, keyed by the event ID.

- **new:** the event ID is not in the snapshot. The first run reports every returned event as new.
- **updated:** the event ID is in the snapshot and a tracked field differs (`event_name`, `event_date`, `time`, `is_tba`, `venue`, `city`, `state`, `country`).
- **removed:** the event ID was in the snapshot for the same watch scope and is missing from a complete result. A run is complete when it returned more than 0 rows and fewer than `maxItems` rows. Capped runs and empty runs never report removals, so a truncated result or a temporary upstream failure does not look like a cancellation.
- **filtered rows:** an event returned by the Actor but excluded by a local filter stays in the snapshot and is not reported as removed.
- **watch scope changes:** the watch key combines `searchQuery` (or `category` when no search query is set) and `location`. Removal checks only apply to snapshot entries stored with the same watch key, so changing the category or search query does not mark the old scope's events as removed.

## Output fields

Each changed event becomes one row with these fields:

| Field | Example from the live run |
|---|---|
| `event_id` | `161965326` |
| `event_name` | `Philadelphia Phillies at Washington Nationals (Home Opener)` |
| `url` | `https://www.stubhub.com/washington-nationals-washington-tickets-3-25-2027/event/161965326/` |
| `event_date` | `2027-03-25` |
| `date_text` | `Mar 25` |
| `time` | `4:05 PM` |
| `is_tba` | `false` |
| `venue` | empty in the 17 December 2026 live run |
| `city` | empty in the 17 December 2026 live run |
| `state` | empty in the 17 December 2026 live run |
| `country` | `USA` |
| `category` | `mlb` |
| `source` | `stubhub` |
| `scraped_at` | `2026-12-17T19:14:31.201220` |
| `watch_key` | `category:mlb|location:` |
| `change_type` | `new`, `updated` or `removed` |
| `changed_fields` | `["time"]` for an updated event, empty for new or removed |
| `first_seen` | first run timestamp for this event ID |
| `last_seen` | current run timestamp |

The Actor returns event metadata and a link to each StubHub event page. It does not return numeric ticket prices, seat rows or seller listings; those live in other StubHub Actors listed in the comparison below. The workflow does not invent prices, seats or locations.

## GitHub Action

The same repository ships a composite GitHub Action for scheduled or CI runs without n8n:

```yaml
name: StubHub event digest

on:
  schedule:
    - cron: "0 8 * * *"
  workflow_dispatch:

jobs:
  stubhub-events:
    runs-on: ubuntu-latest
    steps:
      - uses: benthepythondev00/stubhub-scraper-n8n-workflow@v1.0.0
        with:
          apify_token: ${{ secrets.APIFY_TOKEN }}
          category: "mlb"
          search_query: ""
          location: ""
          max_items: "10"
          max_pages: "1"
          include_sold_out: "false"
          keyword_filter: ""
          exclude_keyword: ""
          within_days: "0"
          state_file: "stubhub-events-state.json"
          output_path: "stubhub-events.json"
```

The Action writes the JSON array to `output_path`, updates the optional `state_file` so later runs report only new, updated or removed event IDs, and exposes six outputs: `count`, `new_count`, `updated_count`, `removed_count`, `digest` and `output_path`. Use the digest in a Slack or email step. Commit or cache the state file if you want change detection across workflow runs. Leave `state_file` empty to report every returned event as new.

Run the same runner locally with Python 3.9 or newer:

```bash
APIFY_TOKEN=your_token python3 scripts/run_stubhub_events.py \
  --category "mlb" \
  --max-items 10 \
  --max-pages 1 \
  --keyword-filter "Phillies, Yankees" \
  --exclude-keyword "parking" \
  --within-days 60 \
  --state-file stubhub-events-state.json \
  --output stubhub-events.json
```

Add `--dry-run` to print the Actor input, watch key and filters without making a request.

## Cost

The workflow and runner code are MIT licensed and free. Apify bills the Actor separately under pay-per-event pricing. Every run charges a start event plus the per-result event for each event the Actor saves to its dataset.

As of 17 December 2026, the Apify Store page listed the Actor from $2.40 per 1,000 results, and the Free plan event prices were $0.00005 per run start and $0.003 per saved event (about $3.00 per 1,000 events plus the start event). Bronze is $0.000045 per start and $0.0027 per event, Silver $0.0000425 and $0.00255, Gold $0.00004 and $0.0024. A run saving 10 events costs about $0.03 in event charges plus the start event and platform usage; a 100-event run costs about $0.30. The live sample run on 17 December 2026 saved 5 events in 25.9 seconds and reported $0.0018 in platform usage, with about $0.015 in event charges on the Free plan. Check the [Actor page](https://apify.com/benthepythondev/stubhub-scraper) for current rates before your first paid run.

The local event normalization, filters and snapshot comparison run after the Actor returns rows, so a scheduled run still pays for every event the Actor saves, including events from earlier runs. Keep `maxItems` small, choose the category or search query you actually watch, and use a weekly schedule if the daily default costs more than the watch is worth.

## Data source, terms and responsible use

The Actor reads public event pages from StubHub at `https://www.stubhub.com`. StubHub's [User Agreement](https://www.stubhub.com/legal?section=ua) states that users may not "use any robot, spider, scraper or other automated means to access our Site or Services for any purpose without our express written permission" and may not "bypass our robot exclusion headers, robots.txt rules or any other measures we may use to prevent or restrict access to our Site or Services". StubHub's [robots.txt](https://www.stubhub.com/robots.txt) disallows `/secure/`, which the Actor's `searchQuery` path uses (`https://www.stubhub.com/secure/search?q=...`), while the category listing paths are outside that disallow.

This repository wraps the already-listed Apify Actor and adds no new scraping code. Review StubHub's User Agreement and robots.txt for your own use case, and obtain permission where it is required. Event names, dates, venues, URLs and marks belong to StubHub, the teams, artists and venues. This repository is an independent automation package and is not affiliated with or endorsed by StubHub or Apify.

## Compared with other StubHub tools

| Option | What it offers | How this repository differs |
|---|---|---|
| [StubHub Event Scraper](https://apify.com/parseforge/stubhub-scraper) | Ticket-level price, section, row, quantity and deal score by search query or direct URL; from $2.00 per 1,000 results on the Store page (Free plan event $0.005 per result plus $0.1 start, 17 December 2026); 159 total users, 6 monthly users, 5.0 stars from 2 ratings with no written reviews; no n8n workflow or GitHub Action. | Ships an importable n8n workflow, GitHub Action, event snapshot comparison and Slack plus Sheets delivery around an event-level Actor; parseforge returns ticket-level prices and seats that ours does not. |
| [Stubhub Tickets Listings Scraper](https://apify.com/stealth_mode/stubhub-tickets-listings-scraper) | Ticket listings with pricing, seat details, availability and 75+ fields from event URLs; from $2.00 per 1,000 results on the Store page (Free plan event $0.004 per result plus $0.005 start); 78 total users, 7 monthly users, no ratings; 873 of 2,287 runs in the last 30 days timed out per the Actor API; no n8n workflow or GitHub Action. | Uses a faster event-listing Actor (25.9 seconds for the 5-event sample run), adds deterministic new, updated and removed event alerts, and ships no ticket-level seat inventory. |
| [StubHub Ticket Resale Scraper](https://apify.com/jungle_synthesizer/stubhub-ticket-resale-scraper) | Seller-level listings with section, row, seat range, price, fees and face value, plus `Monitor changes` and `eventsOnly` modes; from $2.40 per 1,000 records on the Store page (Free plan orbtop start $0.0001, $0.003 per record, $0.006 premium); 62 total users, 8 monthly users, no ratings; 5 of 31 runs in the last 30 days aborted and 2 failed per the Actor API; no n8n workflow or GitHub Action. | Focuses on scheduled event announcements and schedule changes with n8n static data or a JSON state file, capped-run and empty-run protection, and Slack plus Google Sheets rows; jungle_synthesizer tracks ticket listing price changes and seat inventory that ours does not. |
| [StubHub Event Scraper](https://apify.com/shahidirfan/stubhub-event-scraper) | Event metadata from an explore URL including event ID, title, date, time, venue, min price, currency and active listing flags; from $1.49 per 1,000 results (Free plan $0.0005 start plus $0.00149 per result); 48 total users, 0 monthly users, 5.0 stars from 4 reviews; no n8n workflow or GitHub Action. | Watches a category or search query on a schedule, compares runs and alerts on new, changed or removed events; shahidirfan accepts one explore URL and returns min price and currency, which ours does not. |
| [n8n template 9280](https://n8n.io/workflows/9280) | "Event ticketing backend: auto QR tickets with Google Sheets & Gmail", free template with 628 views; builds QR tickets for an event backend. | Watches StubHub event listings and sends change alerts; it is not an event ticketing backend and does not create QR tickets. |

## FAQ

### What does the workflow return?
One row per new, updated or removed StubHub event with event ID, cleaned event name, canonical release page URL, normalized event date, raw date text, start time, TBA flag, venue, city, state, country, category, source, scrape timestamp, change type, changed fields, first-seen, last-seen and the watch key.

### Is there an n8n workflow for the StubHub Event & Ticket Scraper?
Yes. `workflows/stubhub-event-watch.json` is an importable n8n workflow built around the `benthepythondev/stubhub-scraper` Apify Actor. Import it with **Import from File**, attach one Header Auth credential with `Authorization: Bearer YOUR_APIFY_TOKEN`, and edit the watch settings. There is also a composite GitHub Action for scheduled runs without n8n.

### How much does a StubHub event watch run cost?
The workflow and runner are free under the MIT license. Apify bills the Actor at $0.00005 per run start plus $0.003 per saved event on the Free plan as of 17 December 2026. A 10-event daily run costs about $0.03 in event charges per day, or roughly $0.90 over 30 days, plus the start event and platform usage. That is the Free plan price; Paid plans are lower and the [Actor page](https://apify.com/benthepythondev/stubhub-scraper) lists current rates.

### Does it need a StubHub account or API key?
No. The Actor reads public StubHub event pages without a StubHub login or API key. Only your Apify API token is needed to run the Actor. Review StubHub's User Agreement and robots.txt for your use case before scheduling runs.

### Does it return ticket prices, sections or seats?
No. This workflow wraps an event-listing Actor and returns event names, dates, times, URLs and location fields when StubHub exposes them. It does not return numeric ticket prices, seat rows, fees or seller listings. The [StubHub Event Scraper](https://apify.com/parseforge/stubhub-scraper), [Stubhub Tickets Listings Scraper](https://apify.com/stealth_mode/stubhub-tickets-listings-scraper) and [StubHub Ticket Resale Scraper](https://apify.com/jungle_synthesizer/stubhub-ticket-resale-scraper) return ticket-level price fields that this event-level watch does not.

### Why do venue, city and state come back empty on some rows?
The live Actor run on 17 December 2026 returned empty `venue`, `city` and `state` fields on four of five rows while `country` was `USA`. The Actor parses those fields from StubHub's page layout and does not always find the location block. The workflow copies whatever the Actor returns and does not guess a venue from the URL.

### Why does the Actor date show 2026 for an event in 2027?
The Actor defaults `date.year` to 2026 when the visible date text has no year. The workflow derives `event_date` from the `-M-D-YYYY` slug in the StubHub event URL when one is present, then falls back to the Actor's month, day and year fields. On the live sample rows the URL slug gives 2027 dates while the Actor `date.year` field says 2026.

### What happens when a run returns no rows or fails?
The Actor returns a dataset with one `{"status": "no_results"}` marker row when it finds nothing. The Code node and runner ignore that marker, treat the result as empty, report no removals and keep the saved state intact. An HTTP request error stops the GitHub Action with a non-zero exit code and keeps the previous state file. In n8n, a failed HTTP Request node marks the execution failed and stops before the digest nodes.

### How does change detection avoid false removals?
Removed events are reported only when the Actor returned at least one valid row and fewer than `maxItems` rows. A capped result (`rows == maxItems`) or a zero-row response never reports removals. Locally filtered events stay in the state and only the same watch key's stored rows are checked for removals.

### Can I monitor several categories or teams?
The n8n workflow and the GitHub Action run one watch per execution. Duplicate the workflow or add the Action step again with another `category` or `searchQuery` if you need several watches; each copy keeps its own workflow static data or state file.

### Can I run it without n8n?
Yes. The composite GitHub Action or `scripts/run_stubhub_events.py` runs the same Actor from any GitHub Actions workflow or Python 3.9+ environment and writes the changed rows plus a digest.

### Does it send a Slack message when nothing changed?
No. When the snapshot has no new, updated or removed events, the Code node returns no items, so the Slack and Google Sheets nodes are skipped.

## Development

```bash
python3 -m unittest discover -s tests -v
node tests/workflow_code_harness.mjs
python3 scripts/generate_snapshot.py --check
```

The test suite validates the workflow structure, input mapping, empty-result and HTTP-failure handling, event normalization, snapshot change detection, capped-run and empty-run protection, local keyword, exclude and date-window filters, digest format, mock HTTP requests, the committed real run and the live Actor snapshot.

## Attribution

Built on the **StubHub Event & Ticket Scraper** Actor by benthepythondev on Apify: [https://apify.com/benthepythondev/stubhub-scraper](https://apify.com/benthepythondev/stubhub-scraper). Use the Actor page for the live input schema, output schema and pricing. Every digest ends with `Powered by https://apify.com/benthepythondev/stubhub-scraper`.
