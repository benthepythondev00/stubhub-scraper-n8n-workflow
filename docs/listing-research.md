# Listing research: StubHub Event Watch with n8n, Slack and Google Sheets (github)

Date: 2026-12-17
Store: github

## Search terms

- `stubhub`: our Actor `benthepythondev/stubhub-scraper` rank before: #7 of 34 (Apify Store API search 2026-12-17)
- `stubhub scraper`: our Actor rank before: #4 of 100 (Apify Store API search 2026-12-17)
- `stubhub events`: our Actor rank before: #22 of 100 (Apify Store API search 2026-12-17)
- `ticket scraper`: our Actor rank before: #7 of 100 (Apify Store API search 2026-12-17)
- `event scraper`: our Actor rank before: #97 of 100 (Apify Store API search 2026-12-17)
- `stubhub n8n`: rank before: not found of 0 (GitHub repository search 2026-12-17; n8n template search `https://api.n8n.io/api/templates/search?search=stubhub` returned `totalWorkflows: 0`)

## Rivals

- [StubHub Event Scraper](https://apify.com/parseforge/stubhub-scraper): "Scrapes StubHub event listings by search query or direct URL. Returns each ticket with price, section, row, quantity, and deal score."; from $2.00 per 1,000 results on the Store page (Free plan event $0.005 per result plus $0.1 start, 17 December 2026); 159 total users, 6 monthly users, 5.0 stars from 2 ratings with no written reviews; leads with ticket-level price, section, row, quantity and deal score from a search query or direct URL, with no n8n workflow or GitHub Action.
- [Stubhub Tickets Listings Scraper](https://apify.com/stealth_mode/stubhub-tickets-listings-scraper): "Scrape real-time ticket listings from StubHub with pricing, seat details, availability, and 75+ data fields."; from $2.00 per 1,000 results on the Store page (Free plan event $0.004 per result plus $0.005 start); 78 total users, 7 monthly users, no ratings; the Actor API reported 873 of 2,287 runs timed out in the last 30 days; leads with event URL inputs and seat-level ticket inventory, with no n8n workflow or GitHub Action.
- [StubHub Ticket Resale Scraper](https://apify.com/jungle_synthesizer/stubhub-ticket-resale-scraper): "Scrape StubHub seller-level ticket resale listings - concerts, sports and theater. Returns section, row, seat range, quantity, price, fees, face value and ticket class per listing, plus StubHub event listings with venue, date and lowest price."; from $2.40 per 1,000 records on the Store page (Free plan orbtop start $0.0001, $0.003 per record, $0.006 premium); 62 total users, 8 monthly users, no ratings; the Actor API reported 5 aborted and 2 failed runs out of 31 in the last 30 days; leads with seller listings, `Monitor changes` and `eventsOnly`, with no n8n workflow or GitHub Action.
- [StubHub Event Scraper](https://apify.com/shahidirfan/stubhub-event-scraper): "Instantly harvest StubHub event data. Extract real-time ticket prices, event details, venues & availability for concerts, sports, theater & live events."; from $1.49 per 1,000 results on the Store page (Free plan $0.0005 start plus $0.00149 per dataset item); 48 total users, 0 monthly users, 5.0 stars from 4 reviews (2 written visible); leads with explore URL inputs and event fields including min price, currency and active listing flags, with no n8n workflow or GitHub Action.
- [n8n template 9280](https://n8n.io/workflows/9280): "Event ticketing backend: auto QR tickets with Google Sheets & Gmail"; free template with 628 views; leads with QR ticket creation, Google Sheets and Gmail delivery, with no StubHub scraping, no event change detection and no GitHub Action.

## Applied

- Title: `StubHub Event Watch with n8n, Slack and Google Sheets`
- Repository: `benthepythondev00/stubhub-scraper-n8n-workflow` with tag `v1.0.0` so the GitHub Action is usable as `uses: benthepythondev00/stubhub-scraper-n8n-workflow@v1.0.0`
- Headline: Importable n8n workflow and GitHub Action that run the StubHub Event & Ticket Scraper Apify Actor, keep a snapshot of StubHub events by event ID, report new, updated and removed events, and send a digest to Slack with optional Google Sheets rows.
- Description: Leads with the concrete output (event_id, event_name, url, event_date, date_text, time, is_tba, venue, city, state, country, category, source, scraped_at, watch_key, change_type, changed_fields, first_seen, last_seen), both delivery paths (n8n and GitHub Action), static-data or state-file change detection, capped-run and empty-run protection, local keyword, exclude and date-window filters, event normalization from StubHub's URL slug and dated Apify cost facts. FAQ answers buyer questions about cost, dedupe, StubHub login, ticket prices, empty location fields, date year fallback, empty runs and multiple watches.
- Why: No n8n workflow or GitHub Action exists for `stubhub-scraper`. n8n template search for `stubhub` returned `totalWorkflows: 0` and GitHub repository search for `stubhub n8n` returned `total_count: 0` on 2026-12-17. The closest Apify StubHub Actors return ticket-level prices or need event URLs, but none ships a schedule-ready new, updated and removed event alert workflow. Our workflow calls the existing `benthepythondev/stubhub-scraper` Actor at $0.00005 start plus $0.003 per saved event on Free (Store from $2.40 per 1,000 results) and adds deterministic event change alerts with Slack and Sheets delivery.

## Feature baseline

- Scheduled execution: baseline (4 of 5 rivals: the four Apify Actors support schedules; the n8n template is a ticketing backend); ours: yes, tested by `test_workflow_shape` and the Action cron example in README
- Category, search query or URL targeting: baseline (4 of 5 rivals: the four Apify Actors target StubHub by query or URL); ours: yes, tested by `test_http_node_maps_inputs_to_actor`, `test_runner_build_and_parse` and `test_cli_dry_run`
- Result caps (`maxItems`, `maxPages`, `maxItemsPerUrl` or equivalent): baseline (4 of 5 rivals); ours: yes, tested by `test_runner_build_and_parse` and the workflow Code node harness
- Structured event fields (event name, date, time, location, URL): baseline (4 of 5 rivals); ours: yes for event ID, name, canonical URL, date, time, TBA flag and category; venue, city and state are copied when the Actor exposes them (empty in the 17 December 2026 live run), tested by `test_committed_real_run_and_snapshot` and `test_runner_build_and_parse`
- Numeric ticket price values: baseline (4 of 5 rivals); ours: missing (the Actor returns event listings only; README states this plainly)
- Seat or seller listing rows: baseline (3 of 5 rivals: parseforge, stealth_mode, jungle_synthesizer); ours: missing (event-level rows only)
- Change monitoring across runs: baseline (1 of 5 rivals: jungle_synthesizer `Monitor changes` for ticket listings); ours: yes for new, updated and removed events, tested by `test_code_node_harness` and `test_runner_change_detection`
- Importable n8n workflow JSON: differentiator (0 of 5 rivals); ours: yes, tested by `test_workflow_shape` and `test_code_node_harness`
- GitHub Action with state file and release in the same package: differentiator (0 of 5 rivals); ours: yes, tested by `test_cli_against_mock_apify_endpoint` and published as tag `v1.0.0`
- No external database required: baseline (4 of 5 rivals: the Apify Actors return datasets without a database; ours keeps state in n8n static data or a JSON state file); ours: yes, tested by `test_code_node_harness` and `test_runner_change_detection`
- No LLM provider key required: baseline (5 of 5 rivals); ours: yes, no LLM key or provider appears in the bundle, checked by `test_docs_and_metadata`
- Event name, URL tracking parameter and year normalization from the StubHub URL slug: differentiator (0 of 5 rivals mention it); ours: yes, tested by `test_code_node_harness` and `test_runner_build_and_parse`
- Slack digest: differentiator (0 of 5 rivals); ours: yes, configured in the workflow JSON and digest format tested by `test_code_node_harness` and `test_runner_format_digest`
- Google Sheets append: baseline (1 of 5 rivals: n8n template 9280 writes Google Sheets); ours: yes, configured in the workflow JSON and covered by `test_docs_and_metadata`
- Capped-run and empty-run protection against false removals: differentiator (0 of 5 rivals); ours: yes, tested by `test_code_node_harness` and `test_runner_change_detection`

## AI search (GEO/AEO)

- "Is there an n8n workflow for the StubHub Event & Ticket Scraper?": answered by the README intro, README FAQ entry "Is there an n8n workflow for the StubHub Event & Ticket Scraper?" and `workflows/stubhub-event-watch.json`.
- "How do I get alerts for new StubHub events?": answered by README "How the change detection works" and the workflow sticky notes.
- "Can I run the StubHub Event & Ticket Scraper from GitHub Actions?": answered by README "GitHub Action" and `action.yml`.
- "How much does the StubHub Event & Ticket Scraper cost per run?": answered by README "Cost" with dated Free plan prices.
- "Does the StubHub Event Scraper return ticket prices?": answered by README FAQ "Does it return ticket prices, sections or seats?".
- "Why does the StubHub event date show 2026 for a 2027 event?": answered by README "How event normalization works" and FAQ "Why does the Actor date show 2026 for an event in 2027?".
- "Can I filter StubHub events by keyword or date window?": answered by README "Watch settings" for `keywordFilter`, `excludeKeyword` and `withinDays`.
- "Does the StubHub Actor need a StubHub login or API key?": answered by README FAQ "Does it need a StubHub account or API key?".

## Rank after live

(day 7 and day 30 reads are appended here by the engine)
