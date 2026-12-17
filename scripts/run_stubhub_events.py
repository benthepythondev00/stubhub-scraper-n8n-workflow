#!/usr/bin/env python3
"""Run the StubHub Event & Ticket Scraper Apify Actor and save new, updated or removed events.

Standard library only. Used by the GitHub Action and usable as a CLI.
"""
from __future__ import annotations

import argparse
import json
import os
import pathlib
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from datetime import date, datetime, timedelta, timezone

DEFAULT_ENDPOINT = (
    "https://api.apify.com/v2/acts/"
    "benthepythondev~stubhub-scraper/run-sync-get-dataset-items"
)
ACTOR_URL = "https://apify.com/benthepythondev/stubhub-scraper"
DEFAULT_CATEGORY = "mlb"
DEFAULT_MAX_ITEMS = 10
DEFAULT_MAX_PAGES = 1
CATEGORIES = (
    "mlb",
    "nba",
    "nfl",
    "nhl",
    "mls",
    "college_football",
    "college_basketball",
    "tennis",
    "golf",
    "boxing",
    "mma",
    "wrestling",
    "soccer",
    "formula1",
    "nascar",
    "concerts",
    "theater",
    "comedy",
    "broadway",
    "music_festivals",
)
TRACKED_FIELDS = (
    "event_name",
    "event_date",
    "time",
    "is_tba",
    "venue",
    "city",
    "state",
    "country",
)
SNAPSHOT_FIELDS = (
    "event_id",
    "event_name",
    "url",
    "event_date",
    "date_text",
    "time",
    "is_tba",
    "venue",
    "city",
    "state",
    "country",
    "category",
    "source",
    "scraped_at",
    "watch_key",
    "first_seen",
    "last_seen",
)
URL_DATE_RE = re.compile(r"-(\d{1,2})-(\d{1,2})-(\d{4})/event/\d+")
EVENT_ID_RE = re.compile(r"/event/(\d+)")
WEEKDAY_PREFIX_RE = re.compile(r"^(Mon|Tue|Wed|Thu|Fri|Sat|Sun)\s*\n+", re.IGNORECASE)


def clean(value: object) -> str:
    if value is None:
        return ""
    return str(value).strip()


def env_int(name: str, default: int) -> int:
    raw = os.environ.get(name)
    if raw is None or raw.strip() == "":
        return default
    try:
        return int(raw)
    except ValueError as exc:
        raise SystemExit(f"{name} must be an integer, got {raw!r}") from exc


def env_bool(name: str, default: bool) -> bool:
    raw = os.environ.get(name)
    if raw is None or raw.strip() == "":
        return default
    value = raw.strip().lower()
    if value in ("1", "true", "yes", "on"):
        return True
    if value in ("0", "false", "no", "off"):
        return False
    raise SystemExit(f"{name} must be true or false, got {raw!r}")


def split_filter(value: object, *, label: str, limit: int = 20, item_limit: int = 80) -> list[str]:
    if isinstance(value, (list, tuple)):
        parts = [clean(item) for item in value]
    else:
        parts = [part.strip() for part in str(value or "").split(",")]
    items: list[str] = []
    for part in parts:
        if not part:
            continue
        if len(part) > item_limit:
            raise ValueError(f"each {label} entry must be {item_limit} characters or fewer")
        if part.lower() not in [item.lower() for item in items]:
            items.append(part)
    if len(items) > limit:
        raise ValueError(f"{label} accepts at most {limit} entries per run")
    return items


def build_input(
    *,
    category: object = DEFAULT_CATEGORY,
    search_query: object = "",
    location: object = "",
    max_items: object = DEFAULT_MAX_ITEMS,
    max_pages: object = DEFAULT_MAX_PAGES,
    include_sold_out: object = False,
) -> dict:
    category_text = clean(category).lower()
    if category_text and category_text not in CATEGORIES:
        raise ValueError(f"category must be empty or one of: {', '.join(CATEGORIES)}")
    query_text = clean(search_query)
    if len(query_text) > 200:
        raise ValueError("search_query must be 200 characters or fewer")
    location_text = clean(location)
    if len(location_text) > 120:
        raise ValueError("location must be 120 characters or fewer")
    if isinstance(max_items, bool):
        raise ValueError("max_items must be an integer between 1 and 1000")
    try:
        item_limit = int(max_items)
    except (TypeError, ValueError) as exc:
        raise ValueError("max_items must be an integer between 1 and 1000") from exc
    if not 1 <= item_limit <= 1000:
        raise ValueError("max_items must be between 1 and 1000")
    if isinstance(max_pages, bool):
        raise ValueError("max_pages must be an integer between 1 and 20")
    try:
        page_limit = int(max_pages)
    except (TypeError, ValueError) as exc:
        raise ValueError("max_pages must be an integer between 1 and 20") from exc
    if not 1 <= page_limit <= 20:
        raise ValueError("max_pages must be between 1 and 20")
    if not isinstance(include_sold_out, bool):
        raise ValueError("include_sold_out must be true or false")
    return {
        "category": category_text,
        "searchQuery": query_text,
        "location": location_text,
        "maxItems": item_limit,
        "maxPages": page_limit,
        "includeSoldOut": include_sold_out,
    }


def build_filters(
    *,
    keyword_filter: object = "",
    exclude_keyword: object = "",
    within_days: object = 0,
) -> dict:
    keywords = split_filter(keyword_filter, label="keyword_filter")
    excludes = split_filter(exclude_keyword, label="exclude_keyword")
    if isinstance(within_days, bool):
        raise ValueError("within_days must be an integer between 0 and 3650")
    try:
        days = int(within_days)
    except (TypeError, ValueError) as exc:
        raise ValueError("within_days must be an integer between 0 and 3650") from exc
    if not 0 <= days <= 3650:
        raise ValueError("within_days must be between 0 and 3650")
    return {
        "keyword_filter": ", ".join(keywords),
        "exclude_keyword": ", ".join(excludes),
        "within_days": days,
    }


def watch_key(category: object, search_query: object, location: object) -> str:
    category_text = clean(category).lower()
    query_text = clean(search_query).lower()
    location_text = clean(location).lower()
    if query_text:
        scope = f"search:{query_text}"
    else:
        scope = f"category:{category_text or 'concerts'}"
    return f"{scope}|location:{location_text}"


def extract_rows(response: object) -> list[object]:
    rows: object = response
    if isinstance(response, dict) and isinstance(response.get("data"), list):
        rows = response["data"]
    if isinstance(response, dict) and isinstance(response.get("items"), list):
        rows = response["items"]
    if isinstance(rows, dict):
        rows = [rows]
    return list(rows) if isinstance(rows, list) else []


def valid_rows(response: object) -> list[dict]:
    out: list[dict] = []
    for row in extract_rows(response):
        if not isinstance(row, dict) or row.get("status") == "no_results":
            continue
        if (clean(row.get("event_name")) or clean(row.get("title"))) and clean(row.get("url")):
            out.append(row)
    return out


def canonical_url(raw_url: object) -> str:
    text = clean(raw_url)
    parts = urllib.parse.urlsplit(text)
    cleaned = urllib.parse.urlunsplit((parts.scheme, parts.netloc, parts.path, "", ""))
    return cleaned.rstrip("/") + "/"


def event_id_of(canonical: str, raw_url: object) -> str:
    match = EVENT_ID_RE.search(canonical)
    if match:
        return match.group(1)
    slug = re.sub(r"[^A-Za-z0-9]+", "-", re.sub(r"^https?://", "", canonical)).strip("-")[:120]
    return slug or clean(raw_url)


def parse_url_date(raw_url: object) -> str:
    text = clean(raw_url)
    parts = urllib.parse.urlsplit(text)
    match = URL_DATE_RE.search(parts.path)
    if not match:
        return ""
    month, day, year = int(match.group(1)), int(match.group(2)), int(match.group(3))
    if not (1 <= month <= 12 and 1 <= day <= 31 and 2000 <= year <= 2100):
        return ""
    return f"{year:04d}-{month:02d}-{day:02d}"


def date_from_parts(date_obj: dict) -> str:
    try:
        month = int(date_obj.get("month") or 0)
        day = int(date_obj.get("day") or 0)
        year = int(date_obj.get("year") or 0)
    except (TypeError, ValueError):
        return ""
    if not (1 <= month <= 12 and 1 <= day <= 31 and year):
        return ""
    return f"{year:04d}-{month:02d}-{day:02d}"


def clean_event_name(value: object) -> str:
    text = clean(value)
    text = WEEKDAY_PREFIX_RE.sub("", text)
    return re.sub(r"\s+", " ", text).strip()


def normalize_event(row: dict, key: str, active_category: str = "concerts") -> dict:
    raw_url = clean(row.get("url"))
    url = canonical_url(raw_url)
    date_obj = row.get("date")
    if not isinstance(date_obj, dict):
        date_obj = {
            "text": row.get("date_text"),
            "month": row.get("month"),
            "day": row.get("day"),
            "year": row.get("year"),
            "time": row.get("time"),
            "is_tba": row.get("is_tba"),
        }
    event_date = parse_url_date(raw_url) or parse_url_date(url) or date_from_parts(date_obj)
    date_text = clean(date_obj.get("text"))
    time_text = clean(date_obj.get("time"))
    is_tba = bool(date_obj.get("is_tba")) or "TBA" in f"{date_text} {time_text}".upper()
    return {
        "event_id": event_id_of(url, raw_url),
        "event_name": clean_event_name(row.get("event_name") or row.get("title")),
        "url": url,
        "event_date": event_date,
        "date_text": date_text,
        "time": time_text,
        "is_tba": is_tba,
        "venue": clean(row.get("venue")),
        "city": clean(row.get("city")),
        "state": clean(row.get("state")),
        "country": clean(row.get("country")),
        "category": clean(row.get("category")) or active_category,
        "source": clean(row.get("source")) or "stubhub",
        "scraped_at": clean(row.get("scraped_at")),
        "watch_key": key,
    }


def parse_events(response: object, key: str = "", active_category: str = "concerts") -> list[dict]:
    events: list[dict] = []
    seen: set[str] = set()
    for row in valid_rows(response):
        event = normalize_event(row, key, active_category)
        if not event["event_id"] or event["event_id"] in seen:
            continue
        seen.add(event["event_id"])
        events.append(event)
    events.sort(key=lambda row: (row["event_date"] or "9999-12-31", row["event_name"].lower(), row["event_id"]))
    return events


def filter_events(
    events: list[dict],
    *,
    keyword_filter: object = "",
    exclude_keyword: object = "",
    within_days: object = 0,
    today: date | None = None,
) -> list[dict]:
    keywords = [token.lower() for token in split_filter(keyword_filter, label="keyword_filter")]
    excludes = [token.lower() for token in split_filter(exclude_keyword, label="exclude_keyword")]
    days = int(within_days or 0)
    today_value = today or datetime.now(timezone.utc).date()
    end_date = (today_value + timedelta(days=days)).isoformat() if days > 0 else ""
    out: list[dict] = []
    for event in events:
        if keywords:
            haystack = " ".join(
                event.get(field, "") for field in ("event_name", "venue", "city", "state", "category")
            ).lower()
            if not any(token in haystack for token in keywords):
                continue
        if excludes:
            haystack = " ".join(
                event.get(field, "") for field in ("event_name", "venue", "city", "state")
            ).lower()
            if any(token in haystack for token in excludes):
                continue
        if days > 0:
            event_date = clean(event.get("event_date"))
            if not event_date or event_date < today_value.isoformat() or event_date > end_date:
                continue
        out.append(event)
    return out


def field_value(field: str, row: dict) -> str:
    if field == "is_tba":
        return "true" if bool(row.get(field)) else "false"
    return clean(row.get(field))


def load_state(path: object) -> dict:
    text = clean(path)
    if not text:
        return {"events": {}}
    state_path = pathlib.Path(text)
    if not state_path.is_file():
        return {"events": {}}
    try:
        data = json.loads(state_path.read_text(encoding="utf-8"))
    except (ValueError, OSError):
        return {"events": {}}
    events = data.get("events") if isinstance(data, dict) else None
    return {"events": dict(events)} if isinstance(events, dict) else {"events": {}}


def snapshot_of(row: dict, key: str = "") -> dict:
    snap: dict = {}
    for field in SNAPSHOT_FIELDS:
        if field in ("watch_key", "first_seen", "last_seen"):
            continue
        snap[field] = bool(row.get(field)) if field == "is_tba" else clean(row.get(field))
    snap["watch_key"] = clean(key) or clean(row.get("watch_key"))
    snap["first_seen"] = clean(row.get("first_seen")) or clean(row.get("scraped_at"))
    snap["last_seen"] = clean(row.get("last_seen")) or clean(row.get("scraped_at"))
    return snap


def sort_changes(changes: list[dict]) -> list[dict]:
    order = {"new": 0, "updated": 1, "removed": 2}
    return sorted(
        changes,
        key=lambda change: (
            order.get(change.get("change_type", ""), 9),
            clean(change.get("event_date")) or "9999-12-31",
            clean(change.get("event_name")).lower(),
            clean(change.get("event_id")),
        ),
    )


def detect_changes(
    candidates: list[dict],
    state: object,
    *,
    watch: str,
    raw_count: int,
    raw_ids: set[str],
    max_items: int,
) -> tuple[list[dict], dict]:
    previous = dict(state.get("events") or {}) if isinstance(state, dict) else {}
    next_events = dict(previous)
    changes: list[dict] = []
    candidate_ids: set[str] = set()
    for row in candidates:
        event_id = row["event_id"]
        candidate_ids.add(event_id)
        scraped = clean(row.get("scraped_at"))
        prev = previous.get(event_id)
        if not isinstance(prev, dict):
            change = dict(row)
            change.update({
                "change_type": "new",
                "changed_fields": [],
                "previous": {},
                "first_seen": scraped,
                "last_seen": scraped,
                "watch_key": watch,
            })
            changes.append(change)
            next_events[event_id] = snapshot_of({**row, "first_seen": scraped, "last_seen": scraped}, watch)
            continue
        changed: list[str] = []
        previous_values: dict[str, str] = {}
        for field in TRACKED_FIELDS:
            before = field_value(field, prev)
            after = field_value(field, row)
            if before != after:
                changed.append(field)
                previous_values[field] = before
        first_seen = clean(prev.get("first_seen")) or scraped
        if not changed:
            snap = snapshot_of(prev, clean(prev.get("watch_key")) or watch)
            snap["first_seen"] = first_seen
            snap["last_seen"] = scraped
            next_events[event_id] = snap
            continue
        change = dict(row)
        change.update({
            "change_type": "updated",
            "changed_fields": changed,
            "previous": previous_values,
            "first_seen": first_seen,
            "last_seen": scraped,
            "watch_key": watch,
        })
        changes.append(change)
        snap = snapshot_of(row, watch)
        snap["first_seen"] = first_seen
        snap["last_seen"] = scraped
        next_events[event_id] = snap
    complete_snapshot = raw_count > 0 and raw_count < max_items
    if complete_snapshot:
        for event_id in list(previous.keys()):
            if event_id in candidate_ids or event_id in raw_ids:
                continue
            prev = previous[event_id]
            if not isinstance(prev, dict):
                continue
            stored_watch = clean(prev.get("watch_key"))
            if stored_watch and stored_watch != watch:
                continue
            snap = snapshot_of(prev, stored_watch or watch)
            change = {field: snap.get(field, "") for field in (
                "event_id", "event_name", "url", "event_date", "date_text", "time", "is_tba",
                "venue", "city", "state", "country", "category", "source", "scraped_at", "watch_key",
            )}
            change.update({
                "change_type": "removed",
                "changed_fields": [],
                "previous": snap,
                "first_seen": clean(prev.get("first_seen")),
                "last_seen": clean(prev.get("last_seen")),
                "watch_key": watch,
            })
            changes.append(change)
            next_events.pop(event_id, None)
    return sort_changes(changes), {"events": next_events}


def save_state(path: object, state: dict) -> None:
    text = clean(path)
    if not text:
        return
    state_path = pathlib.Path(text)
    if state_path.parent and not state_path.parent.exists():
        state_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = state_path.with_name(state_path.name + ".tmp")
    tmp_path.write_text(json.dumps(state, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    os.replace(tmp_path, state_path)


def change_counts(changes: list[dict]) -> dict[str, int]:
    counts = {"new": 0, "updated": 0, "removed": 0}
    for change in changes:
        kind = change.get("change_type")
        if kind in counts:
            counts[kind] += 1
    return counts


def format_subject(changes: list[dict]) -> str:
    if not changes:
        return "StubHub events: 0 changes"
    counts = change_counts(changes)
    parts = [f"{counts[label]} {label}" for label in ("new", "updated", "removed") if counts[label]]
    return f"StubHub event update: {', '.join(parts)}"


def format_digest(changes: list[dict]) -> str:
    if not changes:
        return "StubHub events: 0 changes"
    subject = format_subject(changes)
    lines: list[str] = []
    for index, change in enumerate(changes, start=1):
        status = clean(change.get("change_type")) or "change"
        changed = change.get("changed_fields") or []
        previous = change.get("previous") if isinstance(change.get("previous"), dict) else {}
        if status == "updated" and changed:
            status = "updated: " + ", ".join(
                f"{field} {clean(previous.get(field)) or '(empty)'} -> {field_value(field, change) or '(empty)'}"
                for field in changed
            )
        when = " ".join(
            part for part in (
                clean(change.get("event_date")) or clean(change.get("date_text")) or "date TBA",
                clean(change.get("time")) or ("TBA" if change.get("is_tba") else ""),
            ) if part
        )
        where = ", ".join(
            part for part in (
                clean(change.get("venue")),
                clean(change.get("city")),
                clean(change.get("state")),
                clean(change.get("country")),
            ) if part
        ) or "location not listed"
        meta = [when, where, clean(change.get("category")) or "general", clean(change.get("event_id"))]
        block = [
            f"{index}. {clean(change.get('event_name')) or '?'} ({status})",
            " | ".join(part for part in meta if part),
        ]
        if clean(change.get("url")):
            block.append(f"Event page: {clean(change.get('url'))}")
        lines.append("\n".join(block))
    return f"{subject}\n\n" + "\n\n".join(lines) + f"\n\nPowered by {ACTOR_URL}"


def request_events(endpoint: str, payload: dict, token: str, *, probe: bool = False, timeout: int = 300) -> object:
    url = f"{endpoint}?timeout={timeout}&format=json&clean=true"
    headers = {
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json",
        "User-Agent": "stubhub-scraper-n8n-workflow/1.0",
    }
    if probe:
        headers["X-IE-Probe"] = "1"
    request = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers=headers,
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout + 30) as response:
            body = response.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", "replace")[:500]
        raise RuntimeError(f"Apify Actor request failed with HTTP {exc.code}: {detail}") from exc
    except urllib.error.URLError as exc:
        raise RuntimeError(f"Apify Actor request failed: {exc.reason}") from exc
    try:
        return json.loads(body) if body.strip() else []
    except json.JSONDecodeError as exc:
        raise RuntimeError(f"Apify Actor returned non-JSON output: {body[:200]}") from exc


def write_github_output(path: str, outputs: dict[str, str]) -> None:
    with open(path, "a", encoding="utf-8") as handle:
        for key, value in outputs.items():
            if "\n" in value:
                handle.write(f"{key}<<STUBHUB_EOF\n{value}\nSTUBHUB_EOF\n")
            else:
                handle.write(f"{key}={value}\n")


def parse_today(raw: str | None) -> date:
    if not raw:
        return datetime.now(timezone.utc).date()
    try:
        return date.fromisoformat(raw)
    except ValueError as exc:
        raise SystemExit(f"--today must use YYYY-MM-DD, got {raw!r}") from exc


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run the StubHub Event & Ticket Scraper Actor and save changed events.")
    parser.add_argument("--token", default=os.environ.get("APIFY_TOKEN") or os.environ.get("STUBHUB_APIFY_TOKEN"))
    parser.add_argument("--category", default=os.environ.get("STUBHUB_CATEGORY", DEFAULT_CATEGORY))
    parser.add_argument("--search-query", default=os.environ.get("STUBHUB_SEARCH_QUERY", ""))
    parser.add_argument("--location", default=os.environ.get("STUBHUB_LOCATION", ""))
    parser.add_argument("--max-items", type=int, default=env_int("STUBHUB_MAX_ITEMS", DEFAULT_MAX_ITEMS))
    parser.add_argument("--max-pages", type=int, default=env_int("STUBHUB_MAX_PAGES", DEFAULT_MAX_PAGES))
    parser.add_argument("--include-sold-out", action="store_true", default=env_bool("STUBHUB_INCLUDE_SOLD_OUT", False))
    parser.add_argument("--keyword-filter", default=os.environ.get("STUBHUB_KEYWORD_FILTER", ""))
    parser.add_argument("--exclude-keyword", default=os.environ.get("STUBHUB_EXCLUDE_KEYWORD", ""))
    parser.add_argument("--within-days", type=int, default=env_int("STUBHUB_WITHIN_DAYS", 0))
    parser.add_argument("--state-file", default=os.environ.get("STUBHUB_STATE_FILE", ""))
    parser.add_argument("--output", default=os.environ.get("STUBHUB_OUTPUT_PATH", "stubhub-events.json"))
    parser.add_argument("--github-output", default="")
    parser.add_argument("--endpoint", default=os.environ.get("STUBHUB_ENDPOINT", DEFAULT_ENDPOINT))
    parser.add_argument("--today", default=None, help="Override today's UTC date for tests (YYYY-MM-DD)")
    parser.add_argument("--probe", action="store_true", help="Add the X-IE-Probe header for live QA checks")
    parser.add_argument("--dry-run", action="store_true", help="Print the Actor input and filters without a request")
    args = parser.parse_args(argv)

    try:
        payload = build_input(
            category=args.category,
            search_query=args.search_query,
            location=args.location,
            max_items=args.max_items,
            max_pages=args.max_pages,
            include_sold_out=args.include_sold_out,
        )
        filters = build_filters(
            keyword_filter=args.keyword_filter,
            exclude_keyword=args.exclude_keyword,
            within_days=args.within_days,
        )
    except ValueError as exc:
        print(f"Invalid input: {exc}", file=sys.stderr)
        return 2

    key = watch_key(payload["category"], payload["searchQuery"], payload["location"])
    active_category = payload["category"] or "concerts"
    if args.dry_run:
        print(json.dumps(
            {
                "endpoint": args.endpoint,
                "input": payload,
                "watch_key": key,
                "state_file": args.state_file,
                "filters": filters,
            },
            indent=2,
        ))
        return 0

    if not args.token:
        print("Set APIFY_TOKEN or pass --token", file=sys.stderr)
        return 2

    today = parse_today(args.today)
    try:
        response = request_events(args.endpoint, payload, args.token, probe=args.probe)
    except RuntimeError as exc:
        print(str(exc), file=sys.stderr)
        return 1

    all_events = parse_events(response, key, active_category)
    events = filter_events(
        all_events,
        keyword_filter=filters["keyword_filter"],
        exclude_keyword=filters["exclude_keyword"],
        within_days=filters["within_days"],
        today=today,
    )
    if args.state_file:
        state = load_state(args.state_file)
        changes, next_state = detect_changes(
            events,
            state,
            watch=key,
            raw_count=len(valid_rows(response)),
            raw_ids={event["event_id"] for event in all_events},
            max_items=payload["maxItems"],
        )
        save_state(args.state_file, next_state)
    else:
        changes = []
        for event in events:
            scraped = clean(event.get("scraped_at"))
            change = dict(event)
            change.update({
                "change_type": "new",
                "changed_fields": [],
                "previous": {},
                "first_seen": scraped,
                "last_seen": scraped,
                "watch_key": key,
            })
            changes.append(change)
        changes = sort_changes(changes)

    digest = format_digest(changes)
    output_path = pathlib.Path(args.output)
    if output_path.parent and not output_path.parent.exists():
        output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(changes, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    counts = change_counts(changes)
    print(digest)
    print(f"\nSaved {len(changes)} changed event rows to {output_path}")
    if args.github_output:
        write_github_output(
            args.github_output,
            {
                "count": str(len(changes)),
                "new_count": str(counts["new"]),
                "updated_count": str(counts["updated"]),
                "removed_count": str(counts["removed"]),
                "digest": digest,
                "output_path": str(output_path),
            },
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
