"""One-time chores use the existing catalog, budget, tick and save paths."""
import datetime as dt
import os
import tempfile
import unittest

from common import DEFAULT_CATALOG, SATURDAY
from tidyturn.engine import CatalogError
from tidyturn.storage import Store

ONCE = {"type": "once", "owner": 1, "date": SATURDAY.isoformat()}
TASK = dict(DEFAULT_CATALOG[0], id="one-time", minutes=150, frequency=ONCE)


class OneTimeCase(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = os.path.join(folder.name, "state.json")
        self.store = Store(self.path, DEFAULT_CATALOG)

    def test_only_selected_weekend_without_changing_rotation(self):
        week = dt.timedelta(days=7)
        days = [SATURDAY + n * week for n in (-1, 0, 1, 2, 3)]
        original = [self.store.weekend(day) for day in days]
        self.store.update_catalog(DEFAULT_CATALOG + [TASK])
        for day, before in zip(days, original):
            plan = self.store.weekend(day)
            if day != SATURDAY:
                self.assertEqual(plan, before)
                continue
            self.assertEqual(plan["people"][0], before["people"][0])
            p = plan["people"][1]
            self.assertEqual(p["must"][:-1], before["people"][1]["must"])
            self.assertEqual(p["must"][-1]["id"], TASK["id"])
            self.assertEqual(p["status"], "over")
        self.store.toggle(SATURDAY, TASK["id"], True)
        reopened = Store(self.path, DEFAULT_CATALOG)
        person = reopened.weekend(SATURDAY + dt.timedelta(days=1))["people"][1]
        self.assertTrue(person["must"][-1]["done"])
        self.assertEqual(person["progress"]["remaining_minutes"],
                         original[1]["people"][1]["progress"]["remaining_minutes"])
        with self.assertRaises(CatalogError):
            reopened.toggle(SATURDAY + week, TASK["id"], True)

    def test_missed_one_time_chore_never_carries(self):
        self.store.update_catalog(DEFAULT_CATALOG + [TASK])
        weekly = self.store.weekend(SATURDAY)["people"][1]["must"][0]
        self.store.toggle(SATURDAY, weekly["id"], True)
        for days in (7, 14):
            for p in self.store.weekend(SATURDAY + dt.timedelta(days=days))["people"]:
                self.assertNotIn(TASK["id"], [t["id"] for t in p["carried"]])

    def test_invalid_schedule_leaves_catalog_unchanged(self):
        for change in ({"date": None}, {"date": "2022-12-03"}, {"date": "2026-01-04"},
                       {"owner": -1}, {"owner": True}, {"owner": 2}):
            with self.subTest(change=change), self.assertRaises(CatalogError):
                self.store.update_catalog([dict(TASK, frequency=dict(ONCE, **change))])
        self.assertEqual(self.store.settings()["catalog"], DEFAULT_CATALOG)
