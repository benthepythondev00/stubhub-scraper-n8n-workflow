#!/usr/bin/env python3
"""Offline tests for the n8n workflow, GitHub Action runner and published bundle."""
from __future__ import annotations

import importlib.util
import json
import os
import pathlib
import subprocess
import sys
import tempfile
import threading
import unittest
from datetime import date, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

ROOT = pathlib.Path(__file__).resolve().parent.parent
WORKFLOW_PATH = ROOT / "workflows" / "stubhub-event-watch.json"
ACTOR_URL = "https://apify.com/benthepythondev/stubhub-scraper"
RUNNER_PATH = ROOT / "scripts" / "run_stubhub_events.py"


def load_runner():
    spec = importlib.util.spec_from_file_location("run_stubhub_events", RUNNER_PATH)
    module = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    spec.loader.exec_module(module)
    return module


class WorkflowBundleTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.workflow = json.loads(WORKFLOW_PATH.read_text(encoding="utf-8"))
        cls.nodes = {node["name"]: node for node in cls.workflow["nodes"]}
        cls.runner = load_runner()

    def test_workflow_shape(self):
        self.assertEqual(
            self.workflow["name"],
            "Watch StubHub events with Slack and Google Sheets",
        )
        self.assertFalse(self.workflow["active"])
        self.assertEqual(self.workflow["settings"]["executionOrder"], "v1")
        self.assertEqual(self.workflow["versionId"], "stubhub-event-watch-v1")
        expected = {
            "Daily schedule",
            "Set watch settings",
            "Run StubHub Event Scraper",
            "Compare event snapshot",
            "Send Slack digest",
            "Split event rows",
            "Append to Google Sheets",
        }
        self.assertTrue(expected.issubset(self.nodes))
        self.assertEqual(
            self.workflow["connections"]["Daily schedule"]["main"][0][0]["node"],
            "Set watch settings",
        )
        self.assertEqual(
            self.workflow["connections"]["Run StubHub Event Scraper"]["main"][0][0]["node"],
            "Compare event snapshot",
        )
        targets = [
            row["node"]
            for row in self.workflow["connections"]["Compare event snapshot"]["main"][0]
        ]
        self.assertEqual(targets, ["Send Slack digest", "Split event rows"])
        self.assertEqual(
            self.workflow["connections"]["Split event rows"]["main"][0][0]["node"],
            "Append to Google Sheets",
        )

    def test_notes_and_no_embedded_credentials(self):
        notes = [node for node in self.workflow["nodes"] if node["type"] == "n8n-nodes-base.stickyNote"]
        self.assertGreaterEqual(len(notes), 4)
        all_text = json.dumps(self.workflow)
        self.assertIn(ACTOR_URL, all_text)
        self.assertNotIn('"credentials"', all_text)
        self.assertNotIn("apify_api_", all_text)
        self.assertIn("Authorization: Bearer YOUR_APIFY_TOKEN", all_text)
        self.assertIn("stubhubEventsSeen", all_text)
        for node in self.workflow["nodes"]:
            self.assertIn("position", node)
            self.assertIn("typeVersion", node)

    def test_set_node_matches_actor_inputs(self):
        assignments = {
            row["name"]: row
            for row in self.nodes["Set watch settings"]["parameters"]["assignments"]["assignments"]
        }
        expected = {
            "category": "string",
            "searchQuery": "string",
            "location": "string",
            "maxItems": "number",
            "maxPages": "number",
            "includeSoldOut": "boolean",
            "keywordFilter": "string",
            "excludeKeyword": "string",
            "withinDays": "number",
            "slackWebhookUrl": "string",
        }
        for name, value_type in expected.items():
            self.assertIn(name, assignments)
            self.assertEqual(assignments[name]["type"], value_type)
        self.assertEqual(assignments["category"]["value"], "mlb")
        self.assertEqual(assignments["searchQuery"]["value"], "")
        self.assertEqual(assignments["location"]["value"], "")
        self.assertEqual(assignments["maxItems"]["value"], 10)
        self.assertEqual(assignments["maxPages"]["value"], 1)
        self.assertEqual(assignments["includeSoldOut"]["value"], False)
        self.assertEqual(assignments["keywordFilter"]["value"], "")
        self.assertEqual(assignments["excludeKeyword"]["value"], "")
        self.assertEqual(assignments["withinDays"]["value"], 0)

    def test_http_node_maps_inputs_to_actor(self):
        params = self.nodes["Run StubHub Event Scraper"]["parameters"]
        self.assertEqual(
            params["url"],
            "https://api.apify.com/v2/acts/benthepythondev~stubhub-scraper/run-sync-get-dataset-items",
        )
        self.assertEqual(params["method"], "POST")
        self.assertEqual(params["authentication"], "genericCredentialType")
        self.assertEqual(params["genericAuthType"], "httpHeaderAuth")
        body = params["body"]
        self.assertTrue(body.startswith("={{ JSON.stringify("))
        for field in ("category", "searchQuery", "location", "maxItems", "maxPages", "includeSoldOut"):
            self.assertIn(field, body)

    def test_code_node_harness(self):
        proc = subprocess.run(
            ["node", str(ROOT / "tests" / "workflow_code_harness.mjs")],
            cwd=ROOT,
            text=True,
            capture_output=True,
            timeout=60,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr or proc.stdout)
        self.assertIn("all checks passed", proc.stdout)

    def test_runner_build_and_parse(self):
        payload = self.runner.build_input(category="NBA", search_query="Lakers", max_items=5, max_pages=2)
        self.assertEqual(payload, {
            "category": "nba",
            "searchQuery": "Lakers",
            "location": "",
            "maxItems": 5,
            "maxPages": 2,
            "includeSoldOut": False,
        })
        self.assertEqual(self.runner.build_input(), {
            "category": "mlb",
            "searchQuery": "",
            "location": "",
            "maxItems": 10,
            "maxPages": 1,
            "includeSoldOut": False,
        })
        for bad in (
            {"category": "soccer_wrong"},
            {"search_query": "x" * 201},
            {"location": "x" * 121},
            {"max_items": 0},
            {"max_items": 1001},
            {"max_items": "abc"},
            {"max_items": True},
            {"max_pages": 0},
            {"max_pages": 21},
            {"max_pages": False},
            {"include_sold_out": "true"},
        ):
            with self.assertRaises(ValueError):
                self.runner.build_input(**bad)
        filters = self.runner.build_filters(
            keyword_filter="Lakers, Clippers, lakers",
            exclude_keyword="Parking, VIP",
            within_days=30,
        )
        self.assertEqual(filters, {
            "keyword_filter": "Lakers, Clippers",
            "exclude_keyword": "Parking, VIP",
            "within_days": 30,
        })
        with self.assertRaises(ValueError):
            self.runner.build_filters(keyword_filter=",".join(f"k{i}" for i in range(21)))
        with self.assertRaises(ValueError):
            self.runner.build_filters(keyword_filter="a" * 81)
        for bad in ({"within_days": -1}, {"within_days": 3651}, {"within_days": "abc"}, {"within_days": True}):
            with self.assertRaises(ValueError):
                self.runner.build_filters(**bad)
        key = self.runner.watch_key("MLB", "", "")
        self.assertEqual(key, "category:mlb|location:")
        self.assertEqual(self.runner.watch_key("nba", " Lakers ", " Los Angeles "), "search:lakers|location:los angeles")
        self.assertEqual(self.runner.watch_key("", "", ""), "category:concerts|location:")

        rows = json.loads((ROOT / "examples" / "real-run.json").read_text(encoding="utf-8"))
        parsed = self.runner.parse_events(
            rows + [
                {"status": "no_results"},
                {"event_name": "", "url": "https://www.stubhub.com/a/event/1/"},
                {"event_name": "No url", "url": ""},
                dict(rows[0], event_name="Duplicate", url=rows[0]["url"]),
            ],
            "category:mlb|location:",
            "mlb",
        )
        self.assertEqual(len(parsed), 5)
        self.assertEqual(
            [row["event_id"] for row in parsed],
            ["161965326", "161965343", "161965329", "161965362", "161818832"],
        )
        first = parsed[0]
        self.assertEqual(first["event_name"], "Philadelphia Phillies at Washington Nationals (Home Opener)")
        self.assertEqual(
            first["url"],
            "https://www.stubhub.com/washington-nationals-washington-tickets-3-25-2027/event/161965326/",
        )
        self.assertEqual(first["event_date"], "2027-03-25")
        self.assertEqual(first["date_text"], "Mar 25")
        self.assertEqual(first["time"], "4:05 PM")
        self.assertFalse(first["is_tba"])
        self.assertEqual(first["venue"], "")
        self.assertEqual(first["city"], "")
        self.assertEqual(first["state"], "")
        self.assertEqual(first["country"], "USA")
        self.assertEqual(first["category"], "mlb")
        self.assertEqual(first["source"], "stubhub")
        self.assertEqual(first["watch_key"], "category:mlb|location:")
        self.assertEqual(len(self.runner.parse_events({"data": [rows[0]]}, "k")), 1)
        self.assertEqual(len(self.runner.parse_events({"items": [rows[0]]}, "k")), 1)
        self.assertEqual(
            [row["event_id"] for row in self.runner.filter_events(parsed, keyword_filter="phillies")],
            ["161965326", "161965343", "161965329"],
        )
        self.assertEqual(
            [row["event_id"] for row in self.runner.filter_events(parsed, keyword_filter="orioles")],
            ["161818832"],
        )
        self.assertEqual(
            [row["event_id"] for row in self.runner.filter_events(parsed, exclude_keyword="nationals")],
            ["161818832"],
        )
        self.assertEqual(self.runner.filter_events(parsed, keyword_filter="yankees"), [])
        self.assertEqual(len(self.runner.filter_events(parsed, within_days=120, today=date(2026, 12, 17))), 5)
        self.assertEqual(self.runner.filter_events(parsed, within_days=30, today=date(2026, 12, 17)), [])
        self.assertEqual(
            [row["event_id"] for row in self.runner.filter_events(parsed, within_days=10, today=date(2027, 3, 26))],
            ["161965343", "161965329", "161965362", "161818832"],
        )
        near = dict(rows[0], event_name="Near Event", url="https://www.stubhub.com/x-tickets-4-20-2027/event/999101/")
        undated = dict(rows[0], event_name="Undated Event", url="https://www.stubhub.com/x-tickets/event/999103/", date={})
        self.assertEqual(self.runner.parse_events([near], "k")[0]["event_date"], "2027-04-20")
        self.assertEqual(self.runner.parse_events([undated], "k")[0]["event_date"], "")
        self.assertEqual(
            [row["event_id"] for row in self.runner.filter_events(
                self.runner.parse_events([near, undated], "k"), within_days=30, today=date(2027, 4, 1)
            )],
            ["999101"],
        )

    def test_runner_change_detection(self):
        rows = json.loads((ROOT / "examples" / "real-run.json").read_text(encoding="utf-8"))
        events = self.runner.parse_events(rows, "category:mlb|location:", "mlb")
        raw_ids = {event["event_id"] for event in events}
        changes, state = self.runner.detect_changes(
            events,
            {"events": {}},
            watch="category:mlb|location:",
            raw_count=5,
            raw_ids=raw_ids,
            max_items=10,
        )
        self.assertEqual(len(changes), 5)
        self.assertTrue(all(change["change_type"] == "new" for change in changes))
        self.assertEqual(len(state["events"]), 5)
        self.assertEqual(state["events"]["161965326"]["watch_key"], "category:mlb|location:")
        again, state2 = self.runner.detect_changes(
            events, state, watch="category:mlb|location:", raw_count=5, raw_ids=raw_ids, max_items=10
        )
        self.assertEqual(again, [])
        self.assertEqual(state2["events"], state["events"])

        new_row = dict(rows[0], event_name="Wed\nTest New Event", url="https://www.stubhub.com/test-tickets-4-15-2027/event/999001/?qid=1")
        extended = self.runner.parse_events(rows + [new_row], "category:mlb|location:", "mlb")
        changes, state = self.runner.detect_changes(
            extended,
            state,
            watch="category:mlb|location:",
            raw_count=6,
            raw_ids={event["event_id"] for event in extended},
            max_items=10,
        )
        self.assertEqual([change["event_id"] for change in changes], ["999001"])
        self.assertEqual(changes[0]["change_type"], "new")
        self.assertEqual(changes[0]["event_name"], "Test New Event")
        self.assertEqual(changes[0]["url"], "https://www.stubhub.com/test-tickets-4-15-2027/event/999001/")

        updated_rows = [
            dict(row, date={**row["date"], "time": "7:10 PM"}) if row["url"] == rows[0]["url"] else row
            for row in rows
        ] + [new_row]
        updated_events = self.runner.parse_events(updated_rows, "category:mlb|location:", "mlb")
        changes, state = self.runner.detect_changes(
            updated_events,
            state,
            watch="category:mlb|location:",
            raw_count=6,
            raw_ids={event["event_id"] for event in updated_events},
            max_items=10,
        )
        self.assertEqual(len(changes), 1)
        self.assertEqual(changes[0]["change_type"], "updated")
        self.assertEqual(changes[0]["changed_fields"], ["time"])
        self.assertEqual(changes[0]["previous"]["time"], "4:05 PM")
        self.assertEqual(state["events"]["161965326"]["time"], "7:10 PM")

        pair = self.runner.parse_events([rows[0], rows[1]], "category:mlb|location:", "mlb")
        pair_changes, removal_state = self.runner.detect_changes(
            pair,
            {"events": {}},
            watch="category:mlb|location:",
            raw_count=2,
            raw_ids={"161965326", "161965343"},
            max_items=10,
        )
        self.assertEqual(len(pair_changes), 2)
        single = self.runner.parse_events([rows[0]], "category:mlb|location:", "mlb")
        changes, removal_state = self.runner.detect_changes(
            single,
            removal_state,
            watch="category:mlb|location:",
            raw_count=1,
            raw_ids={"161965326"},
            max_items=10,
        )
        self.assertEqual([change["event_id"] for change in changes], ["161965343"])
        self.assertEqual(changes[0]["change_type"], "removed")
        self.assertNotIn("161965343", removal_state["events"])
        changes, removal_state = self.runner.detect_changes(
            pair,
            removal_state,
            watch="category:mlb|location:",
            raw_count=2,
            raw_ids={"161965326", "161965343"},
            max_items=10,
        )
        self.assertEqual(changes[0]["event_id"], "161965343")
        self.assertEqual(changes[0]["change_type"], "new")

        _, capped_state = self.runner.detect_changes(
            pair, {"events": {}}, watch="category:mlb|location:",
            raw_count=2, raw_ids={"161965326", "161965343"}, max_items=10,
        )
        capped, capped_state = self.runner.detect_changes(
            single, capped_state, watch="category:mlb|location:",
            raw_count=1, raw_ids={"161965326"}, max_items=1,
        )
        self.assertEqual(capped, [])
        self.assertIn("161965343", capped_state["events"])
        empty, capped_state = self.runner.detect_changes(
            [], capped_state, watch="category:mlb|location:",
            raw_count=0, raw_ids=set(), max_items=10,
        )
        self.assertEqual(empty, [])
        self.assertIn("161965343", capped_state["events"])

        _, scope_state = self.runner.detect_changes(
            pair, {"events": {}}, watch="category:mlb|location:",
            raw_count=2, raw_ids={"161965326", "161965343"}, max_items=10,
        )
        scoped, scope_state = self.runner.detect_changes(
            single, scope_state, watch="category:nba|location:",
            raw_count=1, raw_ids={"161965326"}, max_items=10,
        )
        self.assertEqual(scoped, [])
        self.assertIn("161965343", scope_state["events"])

        _, filter_state = self.runner.detect_changes(
            pair, {"events": {}}, watch="category:mlb|location:",
            raw_count=2, raw_ids={"161965326", "161965343"}, max_items=10,
        )
        filtered, filter_state = self.runner.detect_changes(
            single, filter_state, watch="category:mlb|location:",
            raw_count=2, raw_ids={"161965326", "161965343"}, max_items=10,
        )
        self.assertEqual(filtered, [])
        self.assertIn("161965343", filter_state["events"])

        with tempfile.TemporaryDirectory() as tmp:
            state_path = pathlib.Path(tmp) / "nested" / "state.json"
            self.runner.save_state(state_path, state)
            roundtrip = self.runner.load_state(state_path)
            self.assertEqual(roundtrip, state)
            self.assertEqual(self.runner.load_state(pathlib.Path(tmp) / "missing.json"), {"events": {}})
            bad = pathlib.Path(tmp) / "bad.json"
            bad.write_text("{not json", encoding="utf-8")
            self.assertEqual(self.runner.load_state(bad), {"events": {}})

    def test_runner_format_digest(self):
        rows = json.loads((ROOT / "examples" / "real-run.json").read_text(encoding="utf-8"))
        events = self.runner.parse_events(rows, "category:mlb|location:", "mlb")
        changes, state = self.runner.detect_changes(
            events,
            {"events": {}},
            watch="category:mlb|location:",
            raw_count=5,
            raw_ids={event["event_id"] for event in events},
            max_items=10,
        )
        digest = self.runner.format_digest(changes)
        self.assertEqual(self.runner.format_subject(changes), "StubHub event update: 5 new")
        self.assertIn("StubHub event update: 5 new", digest)
        self.assertIn("Philadelphia Phillies at Washington Nationals (Home Opener) (new)", digest)
        self.assertIn("2027-03-25 4:05 PM | USA | mlb | 161965326", digest)
        self.assertIn(
            "Event page: https://www.stubhub.com/washington-nationals-washington-tickets-3-25-2027/event/161965326/",
            digest,
        )
        self.assertIn(ACTOR_URL, digest)
        self.assertEqual(self.runner.format_digest([]), "StubHub events: 0 changes")
        self.assertEqual(self.runner.change_counts(changes), {"new": 5, "updated": 0, "removed": 0})
        updated_payload = self.runner.parse_events(
            [dict(row, date={**row["date"], "time": "7:10 PM"}) if row["url"] == rows[0]["url"] else row for row in rows],
            "category:mlb|location:",
            "mlb",
        )
        updated_changes, _ = self.runner.detect_changes(
            updated_payload,
            state,
            watch="category:mlb|location:",
            raw_count=5,
            raw_ids={event["event_id"] for event in updated_payload},
            max_items=10,
        )
        updated_digest = self.runner.format_digest(updated_changes)
        self.assertIn("StubHub event update: 1 updated", updated_digest)
        self.assertIn("updated: time 4:05 PM -> 7:10 PM", updated_digest)
        removed_digest = self.runner.format_digest([
            {
                "event_id": "161965326",
                "event_name": "Philadelphia Phillies at Washington Nationals (Home Opener)",
                "event_date": "2027-03-25",
                "time": "4:05 PM",
                "country": "USA",
                "category": "mlb",
                "url": "https://www.stubhub.com/washington-nationals-washington-tickets-3-25-2027/event/161965326/",
                "change_type": "removed",
                "changed_fields": [],
                "previous": {},
            }
        ])
        self.assertIn("StubHub event update: 1 removed", removed_digest)
        self.assertIn("Philadelphia Phillies at Washington Nationals (Home Opener) (removed)", removed_digest)

    def test_cli_dry_run(self):
        proc = subprocess.run(
            [
                sys.executable, str(RUNNER_PATH), "--dry-run",
                "--category", "nba",
                "--search-query", "Lakers",
                "--location", "Los Angeles",
                "--max-items", "25",
                "--max-pages", "2",
                "--keyword-filter", "Lakers, Clippers",
                "--exclude-keyword", "Parking",
                "--within-days", "30",
                "--state-file", "state.json",
            ],
            cwd=ROOT,
            text=True,
            capture_output=True,
            timeout=60,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        data = json.loads(proc.stdout)
        self.assertEqual(data["input"], {
            "category": "nba",
            "searchQuery": "Lakers",
            "location": "Los Angeles",
            "maxItems": 25,
            "maxPages": 2,
            "includeSoldOut": False,
        })
        self.assertEqual(data["watch_key"], "search:lakers|location:los angeles")
        self.assertEqual(data["state_file"], "state.json")
        self.assertEqual(data["filters"], {
            "keyword_filter": "Lakers, Clippers",
            "exclude_keyword": "Parking",
            "within_days": 30,
        })

    def _serve(self, handler_cls):
        server = ThreadingHTTPServer(("127.0.0.1", 0), handler_cls)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        return server

    def test_cli_against_mock_apify_endpoint(self):
        captured = {}
        rows = json.loads((ROOT / "examples" / "real-run.json").read_text(encoding="utf-8"))

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                length = int(self.headers.get("Content-Length", "0"))
                captured["path"] = self.path
                captured["auth"] = self.headers.get("Authorization")
                captured["probe"] = self.headers.get("X-IE-Probe")
                captured["body"] = json.loads(self.rfile.read(length).decode("utf-8"))
                payload = json.dumps(rows).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(payload)))
                self.end_headers()
                self.wfile.write(payload)

            def log_message(self, *args):
                pass

        server = self._serve(Handler)
        try:
            with tempfile.TemporaryDirectory() as tmp:
                out_path = pathlib.Path(tmp) / "events.json"
                gh_path = pathlib.Path(tmp) / "github-output.txt"
                state_path = pathlib.Path(tmp) / "state.json"
                env = {k: v for k, v in os.environ.items() if k != "APIFY_TOKEN"}
                args = [
                    sys.executable, str(RUNNER_PATH),
                    "--token", "test-token",
                    "--endpoint", f"http://127.0.0.1:{server.server_port}/run-sync-get-dataset-items",
                    "--category", "mlb",
                    "--max-items", "10",
                    "--keyword-filter", "phillies",
                    "--state-file", str(state_path),
                    "--output", str(out_path),
                    "--github-output", str(gh_path),
                    "--probe",
                ]
                proc = subprocess.run(args, cwd=ROOT, text=True, capture_output=True, timeout=60, env=env)
                self.assertEqual(proc.returncode, 0, proc.stderr)
                self.assertEqual(captured["auth"], "Bearer test-token")
                self.assertEqual(captured["probe"], "1")
                self.assertIn("timeout=300", captured["path"])
                self.assertEqual(captured["body"], {
                    "category": "mlb",
                    "searchQuery": "",
                    "location": "",
                    "maxItems": 10,
                    "maxPages": 1,
                    "includeSoldOut": False,
                })
                written = json.loads(out_path.read_text(encoding="utf-8"))
                self.assertEqual([row["event_id"] for row in written], ["161965326", "161965343", "161965329"])
                self.assertTrue(all(row["change_type"] == "new" for row in written))
                gh_text = gh_path.read_text(encoding="utf-8")
                self.assertIn("count=3", gh_text)
                self.assertIn("new_count=3", gh_text)
                self.assertIn("updated_count=0", gh_text)
                self.assertIn("removed_count=0", gh_text)
                self.assertIn("output_path=", gh_text)
                self.assertIn("STUBHUB_EOF", gh_text)
                saved_state = json.loads(state_path.read_text(encoding="utf-8"))
                self.assertEqual(len(saved_state["events"]), 3)
                proc2 = subprocess.run(args, cwd=ROOT, text=True, capture_output=True, timeout=60, env=env)
                self.assertEqual(proc2.returncode, 0, proc2.stderr)
                self.assertEqual(json.loads(out_path.read_text(encoding="utf-8")), [])
                self.assertIn("StubHub events: 0 changes", proc2.stdout)
                self.assertEqual(len(json.loads(state_path.read_text(encoding="utf-8"))["events"]), 3)
        finally:
            server.shutdown()
            server.server_close()

    def test_cli_reports_http_failure(self):
        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                payload = b'{"error":{"message":"actor failed"}}'
                self.send_response(500)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(payload)))
                self.end_headers()
                self.wfile.write(payload)

            def log_message(self, *args):
                pass

        server = self._serve(Handler)
        try:
            with tempfile.TemporaryDirectory() as tmp:
                state_path = pathlib.Path(tmp) / "state.json"
                original = json.dumps({"events": {"keep": {"event_name": "Keep"}}})
                state_path.write_text(original, encoding="utf-8")
                proc = subprocess.run(
                    [
                        sys.executable, str(RUNNER_PATH),
                        "--token", "test-token",
                        "--endpoint", f"http://127.0.0.1:{server.server_port}/run-sync-get-dataset-items",
                        "--state-file", str(state_path),
                        "--output", str(pathlib.Path(tmp) / "events.json"),
                    ],
                    cwd=ROOT,
                    text=True,
                    capture_output=True,
                    timeout=60,
                )
                self.assertEqual(proc.returncode, 1)
                self.assertIn("HTTP 500", proc.stderr)
                self.assertEqual(state_path.read_text(encoding="utf-8"), original)
        finally:
            server.shutdown()
            server.server_close()

    def test_cli_without_state_marks_every_event_new(self):
        rows = json.loads((ROOT / "examples" / "real-run.json").read_text(encoding="utf-8"))

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                length = int(self.headers.get("Content-Length", "0"))
                self.rfile.read(length)
                payload = json.dumps(rows).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(payload)))
                self.end_headers()
                self.wfile.write(payload)

            def log_message(self, *args):
                pass

        server = self._serve(Handler)
        try:
            with tempfile.TemporaryDirectory() as tmp:
                out_path = pathlib.Path(tmp) / "events.json"
                proc = subprocess.run(
                    [
                        sys.executable, str(RUNNER_PATH),
                        "--token", "test-token",
                        "--endpoint", f"http://127.0.0.1:{server.server_port}/run-sync-get-dataset-items",
                        "--output", str(out_path),
                    ],
                    cwd=ROOT,
                    text=True,
                    capture_output=True,
                    timeout=60,
                )
                self.assertEqual(proc.returncode, 0, proc.stderr)
                written = json.loads(out_path.read_text(encoding="utf-8"))
                self.assertEqual(len(written), 5)
                self.assertTrue(all(row["change_type"] == "new" for row in written))
                self.assertIn("StubHub event update: 5 new", proc.stdout)
        finally:
            server.shutdown()
            server.server_close()

    def test_committed_real_run_and_snapshot(self):
        rows = json.loads((ROOT / "examples" / "real-run.json").read_text(encoding="utf-8"))
        self.assertEqual(len(rows), 5)
        required = {
            "event_name", "url", "date", "venue", "city", "state", "country", "category", "source", "scraped_at",
        }
        for row in rows:
            self.assertTrue(required.issubset(row), required - set(row))
            self.assertNotEqual(row.get("status"), "no_results")
            self.assertIn("/event/", row["url"])
        names = {row["event_name"] for row in rows}
        self.assertTrue(any("Philadelphia Phillies at Washington Nationals" in name for name in names))
        self.assertTrue(any("Toronto Blue Jays at Baltimore Orioles" in name for name in names))
        input_data = json.loads((ROOT / "examples" / "input-real-run.json").read_text(encoding="utf-8"))
        self.assertEqual(input_data, {"category": "mlb", "maxItems": 5, "maxPages": 1})
        snapshot = json.loads((ROOT / "data" / "actor.json").read_text(encoding="utf-8"))
        self.assertEqual(snapshot["actor"], "benthepythondev/stubhub-scraper")
        self.assertEqual(snapshot["actor_id"], "m1y5r3vTuVeoUf2nJ")
        self.assertEqual(snapshot["store_url"], ACTOR_URL)
        prices = {event["event"]: event["price_usd"] for event in snapshot["pricing_events"]}
        self.assertIn("apify-actor-start", prices)
        self.assertIn("apify-default-dataset-item", prices)
        self.assertEqual(prices["apify-actor-start"], 0.00005)
        self.assertEqual(prices["apify-default-dataset-item"], 0.003)

    def test_docs_and_metadata(self):
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        self.assertIn("n8n", readme)
        self.assertIn(ACTOR_URL, readme)
        self.assertIn("Import from File", readme)
        self.assertIn("Authorization: Bearer", readme)
        self.assertIn("GitHub Action", readme)
        self.assertIn("FAQ", readme)
        self.assertIn("User Agreement", readme)
        self.assertIn("robots.txt", readme)
        self.assertNotIn("OPENAI_API_KEY", readme)
        self.assertNotIn("ANTHROPIC_API_KEY", readme)
        llms = (ROOT / "llms.txt").read_text(encoding="utf-8")
        self.assertIn("n8n", llms)
        self.assertIn(ACTOR_URL, llms)
        self.assertIn("stubhub-event-watch.json", llms)
        action = (ROOT / "action.yml").read_text(encoding="utf-8")
        self.assertIn("using: composite", action)
        self.assertIn("apify_token", action)
        self.assertIn("github.action_path", action)
        self.assertIn("output_path", action)
        self.assertIn("state_file", action)
        self.assertIn("category", action)
        listing = (ROOT / "docs" / "listing-research.md").read_text(encoding="utf-8")
        for heading in (
            "# Listing research:", "## Search terms", "## Rivals", "## Applied",
            "## Feature baseline", "## AI search",
        ):
            self.assertIn(heading, listing)
        launch = (ROOT / "docs" / "launch-plan.md").read_text(encoding="utf-8")
        for heading in ("# Launch week:", "## Day 1", "## Day 2-3", "## Day 4-7", "## Measure"):
            self.assertIn(heading, launch)
        for path in ROOT.rglob("*"):
            if not path.is_file() or ".git" in path.parts or "tests" in path.parts:
                continue
            text = path.read_text(encoding="utf-8", errors="ignore")
            for bad in (
                "github.io", "stripe.com", "gumroad.com", "rapidapi.com",
                "paypal.com", "lemonsqueezy", "apify_api_",
            ):
                self.assertNotIn(bad, text.lower(), f"{bad} in {path.relative_to(ROOT)}")
            if path.suffix != ".json":
                self.assertNotIn("\u2014", text, f"em dash in {path.relative_to(ROOT)}")
                self.assertNotIn("\u2013", text, f"en dash in {path.relative_to(ROOT)}")


if __name__ == "__main__":
    unittest.main()
