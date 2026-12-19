import json
import os
import socket
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from datetime import date

from common import DEFAULT_CATALOG as STARTER, SATURDAY
from tidyturn import server as server_module


def free_port():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


class ApiCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.folder = tempfile.mkdtemp()
        cls.port = free_port()
        cls.httpd, cls.url = server_module.serve(cls.folder, port=cls.port)
        cls.thread = threading.Thread(target=cls.httpd.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown()
        cls.httpd.server_close()

    def call(self, path, body=None, headers=None, raw=None):
        data = raw if raw is not None else json.dumps(body if body is not None else {}).encode()
        request = urllib.request.Request(self.url.rstrip("/") + path, data=data, method="POST" if body is not None or raw is not None else "GET")
        request.add_header("Content-Type", "application/json")
        for key, value in (headers or {}).items():
            request.add_header(key, value)
        try:
            with urllib.request.urlopen(request, timeout=5) as response:
                return response.status, response.read()
        except urllib.error.HTTPError as error:
            return error.code, error.read()

    def json(self, path, body=None, **kwargs):
        status, payload = self.call(path, body, **kwargs)
        parsed = json.loads(payload)
        return status, parsed.get("result", parsed)

    # --- page -------------------------------------------------------------------
    def test_page_and_assets_are_served(self):
        for path, needle in (("/", b"<title>TidyTurn</title>"), ("/app.js", b"/api/open"), ("/style.css", b"min-width: 880px")):
            status, payload = self.call(path)
            self.assertEqual((status, needle in payload), (200, True), path)

    def test_other_files_are_not_served(self):
        for path in ("/../tidyturn/server.py", "/%2e%2e/tidyturn/server.py", "/..%2fdata/tidyturn-state.json",
                     "/tidyturn-state.json", "/nope.txt"):
            self.assertEqual(self.call(path)[0], 404, path)

    # --- interface --------------------------------------------------------------
    def test_open_tick_and_reopen(self):
        status, opened = self.json("/api/open", {"date": SATURDAY.isoformat()})
        self.assertEqual(status, 200)
        chore = opened["people"][0]["must"][0]["id"]
        status, ticked = self.json("/api/tick", {"date": SATURDAY.isoformat(), "taskId": chore, "done": True})
        self.assertTrue(next(t for p in ticked["people"] for t in p["must"] if t["id"] == chore)["done"])
        status, again = self.json("/api/open", {"date": SATURDAY.isoformat()})
        self.assertEqual([p["name"] for p in again["people"]], [p["name"] for p in opened["people"]])
        self.assertTrue(next(t for p in again["people"] for t in p["must"] if t["id"] == chore)["done"])
        with open(os.path.join(self.folder, "tidyturn-state.json"), encoding="utf-8") as handle:
            self.assertEqual(json.load(handle)["completion"][SATURDAY.isoformat()], {chore: True})

    def test_today_is_used_when_no_date_is_given(self):
        status, result = self.json("/api/open", {})
        self.assertEqual(status, 200)
        self.assertEqual(date.fromisoformat(result["saturday"]).weekday(), 5)

    def test_opening_five_weekends_writes_nothing(self):
        path = os.path.join(self.folder, "tidyturn-state.json")
        days = ["2026-11-28", "2026-12-05", "2026-12-12", "2026-12-19", "2026-12-26"]
        with open(path, "rb") as handle:
            before = handle.read()
        for day in days + days[::-1]:
            status, opened = self.json("/api/open", {"date": day})
            self.assertEqual(status, 200, day)
            for person in opened["people"]:
                self.assertEqual(person["carried"], [], day)
                self.assertFalse(any(t["missed_last_time"] for t in person["must"]), day)
        with open(path, "rb") as handle:
            self.assertEqual(handle.read(), before)          # byte for byte the same

    def test_tick_answers_with_backend_progress(self):
        day = "2026-12-12"
        chore = self.json("/api/open", {"date": day})[1]["people"][0]["must"][0]["id"]
        after = self.json("/api/tick", {"date": day, "taskId": chore, "done": True})[1]
        person = after["people"][0]
        self.assertEqual((person["progress"]["required_done"], person["progress"]["required_total"]), (1, len(person["must"]) + len(person["carried"])))
        back = self.json("/api/tick", {"date": day, "taskId": chore, "done": False})[1]["people"][0]["progress"]
        self.assertEqual(back["required_done"], 0)

    def test_bad_requests_are_refused_with_a_reason(self):
        for path, body, headers in (
            ("/api/tick", {"date": "2026-01-03", "taskId": "nope", "done": True}, {}),
            ("/api/tick", {"date": "yesterday", "taskId": "mop", "done": True}, {}),
            ("/api/settings", {"members": ["only one"]}, {}),
            ("/api/catalog", {"catalog": [{"id": "x"}]}, {}),
            ("/api/nope", {}, {}),
        ):
            status, payload = self.json(path, body, headers=headers)
            self.assertEqual(status, 404 if path == "/api/nope" else 400, (path, body))
            self.assertTrue(payload["error"])

    def test_empty_and_get_requests_are_refused(self):
        self.assertEqual(self.call("/api/tick", raw=b"")[0], 400)
        self.assertNotEqual(self.call("/api/tick")[0], 200)

    def test_bad_json_is_refused(self):
        status, payload = self.call("/api/tick", raw=b"{not json")
        self.assertEqual(status, 400)
        self.assertIn(b"error", payload)

    def test_requests_from_other_sites_are_refused(self):
        status, _ = self.call("/api/open", {"date": SATURDAY.isoformat()}, headers={"Origin": "https://evil.example"})
        self.assertEqual(status, 403)
        status, _ = self.call("/api/open", {"date": SATURDAY.isoformat()}, headers={"Host": "evil.example:%d" % self.port})
        self.assertEqual(status, 403)

    def test_settings_and_catalog_round_trip(self):
        self.assertEqual(self.json("/api/settings", {"members": ["Robin", "Jamie"], "budget": {"min": 60, "max": 120}})[0], 200)
        status, state = self.json("/api/state")
        self.assertEqual((status, state["members"]), (200, ["Robin", "Jamie"]))
        catalog = [dict(t) for t in STARTER]
        catalog[0]["name"] = "Edited chore"
        self.assertEqual(self.json("/api/catalog", {"catalog": catalog})[0], 200)
        self.assertEqual(self.json("/api/state")[1]["catalog"][0]["name"], "Edited chore")
        self.assertEqual(self.json("/api/catalog/reset", {})[0], 200)
        self.assertEqual(self.json("/api/state")[1]["catalog"], STARTER)
        status, result = self.json("/api/open", {})
        self.assertEqual(status, 200)


if __name__ == "__main__":
    unittest.main()
