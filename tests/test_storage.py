import datetime as dt
import json
import os
import tempfile
import unittest

from common import MEMBERS, SATURDAY, STARTER
from tidyturn.engine import CatalogError
from tidyturn.storage import Store

NEXT = SATURDAY + dt.timedelta(days=7)


def must_ids(person):
    return {t["id"] for t in person["must"]}


class StoreCase(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.mkdtemp()
        self.path = os.path.join(self.folder, "state", "tidyturn-state.json")
        self.store = Store(self.path, STARTER)
        self.store.update_settings(members=MEMBERS)

    def reopen(self):
        self.store = Store(self.path, STARTER)
        return self.store

    def person(self, weekend, name):
        return next(p for p in weekend["people"] if p["name"] == name)

    def test_profiles_are_optional_validated_and_persistent(self):
        original = self.reopen().settings()["profiles"]
        self.assertEqual([p["icon"] for p in original], ["flower", "sun"])
        chosen = [{"icon": "cat", "color": "#4055aa"}, {"icon": "heart", "color": "#ffaa99"}]
        self.store.update_settings(appearance=chosen)
        self.reopen().update_settings(members=MEMBERS)
        for bad in [[], [None, None], [dict(chosen[0], icon="unknown"), chosen[1]],
                    [chosen[0], dict(chosen[1], color="red;")]]:
            with self.assertRaises(CatalogError):
                self.store.update_settings(appearance=bad)
        self.assertEqual(self.reopen().settings()["profiles"], chosen)

    def test_tick_survives_closing_and_reopening(self):
        first = self.store.weekend(SATURDAY)
        chore = next(iter(must_ids(first["people"][0])))
        self.store.toggle(SATURDAY, chore, True)
        store = self.reopen()
        after = store.weekend(SATURDAY + dt.timedelta(days=1))   # Sunday of the same weekend
        self.assertTrue(next(t for t in after["people"][0]["must"] if t["id"] == chore)["done"])
        store.toggle(SATURDAY, chore, False)
        after = self.reopen().weekend(SATURDAY)
        self.assertFalse(next(t for t in after["people"][0]["must"] if t["id"] == chore)["done"])

    def test_ticks_are_per_weekend_and_per_chore(self):
        first = self.store.weekend(SATURDAY)
        chore = sorted(must_ids(first["people"][0]))[0]
        self.store.toggle(SATURDAY, chore, True)
        second = self.store.weekend(NEXT)
        owner = next(p for p in second["people"] if chore in {t["id"] for t in p["must"]})
        self.assertFalse(next(t["done"] for t in owner["must"] if t["id"] == chore))
        self.assertTrue(next(t["done"] for t in self.store.weekend(SATURDAY)["people"][0]["must"]
                             if t["id"] == chore))

    def test_cannot_tick_a_chore_that_is_not_due(self):
        self.store.weekend(SATURDAY)
        with self.assertRaises(CatalogError):
            self.store.toggle(SATURDAY, "not-a-chore", True)
        with self.assertRaises(CatalogError):
            self.store.toggle(SATURDAY, "mop", "yes")
        self.assertFalse(self.store.settings().get("completion"))

    def test_weekly_chores_missed_last_time_are_badged_not_duplicated(self):
        first = self.store.weekend(SATURDAY)
        # Each person ticks one chore, so the rest count as missed for them.
        for person in first["people"]:
            self.store.toggle(SATURDAY, person["must"][0]["id"], True)
        first = self.store.weekend(SATURDAY)
        second = self.store.weekend(NEXT)
        for person in first["people"]:
            weekly = {t["id"] for t in STARTER if t["frequency"]["type"] == "weekly"}
            for chore in person["must"]:
                if chore["id"] not in weekly or chore["done"]:
                    continue   # rarer chores and the ticked one are covered separately
                somewhere = [t for p in second["people"] for t in p["must"] if t["id"] == chore["id"]]
                self.assertEqual(len(somewhere), 1, chore["id"])
                self.assertTrue(somewhere[0]["missed_last_time"])
        self.assertTrue(all(t["id"] not in weekly for p in second["people"] for t in p["carried"]))

    def test_monthly_and_rare_must_do_chores_carry_once(self):
        deep = [t for t in STARTER if t["id"] == "oven"][0]
        store = self.store
        start = None
        for i in range(8):
            day = SATURDAY + dt.timedelta(days=7 * i)
            weekend = store.weekend(day)
            if "oven" in {t["id"] for p in weekend["people"] for t in p["must"]}:
                start = day
                break
        weekend = store.weekend(start)
        owner = next(p for p in weekend["people"] if "oven" in must_ids(p))
        other = next(p for p in weekend["people"] if p is not owner)
        # The owner ticks one other chore; the oven itself stays unticked.
        self.store.toggle(start, next(c["id"] for c in owner["must"] if c["id"] != "oven"), True)
        following = store.weekend(start + dt.timedelta(days=7))
        carried = next(p for p in following["people"] if p["name"] == owner["name"])["carried"]
        self.assertEqual([t["id"] for t in carried], ["oven"])
        self.assertEqual(carried[0]["carried_from"], start.isoformat())
        self.assertTrue(all(not p["carried"] for p in following["people"] if p["name"] != owner["name"]))
        # It follows the same person for one more weekend, then drops off.
        second_after = store.weekend(start + dt.timedelta(days=14))
        again = next(p for p in second_after["people"] if p["name"] == owner["name"])["carried"]
        self.assertEqual([(t["id"], t["carry_count"]) for t in again], [("oven", 2)])
        self.assertEqual([len(p["carried"]) for p in store.weekend(start + dt.timedelta(days=21))["people"]], [0, 0])
        store.toggle(start + dt.timedelta(days=7), "oven", True)
        # A ticked carry-over stays on screen as ticked, so it can be unticked.
        self.assertEqual([(t["id"], t["done"]) for t in next(p for p in store.weekend(start + dt.timedelta(days=7))["people"]
                                                           if p["name"] == owner["name"])["carried"]], [("oven", True)])
        store.toggle(start + dt.timedelta(days=7), "oven", False)
        store.dismiss(start + dt.timedelta(days=7), "oven")
        self.assertEqual(next(p for p in store.weekend(start + dt.timedelta(days=7))["people"]
                              if p["name"] == owner["name"])["carried"], [])

    def test_optional_chores_never_carry(self):
        store = self.store
        start = None
        for i in range(8):
            day = SATURDAY + dt.timedelta(days=7 * i)
            weekend = store.weekend(day)
            if any(t["id"] == "windows" for p in weekend["people"] for t in p["optional"]):
                start = day
                break
        # Nobody ticked anything, so only must-do chores can be waiting.
        for day in (start, start + dt.timedelta(days=7), start + dt.timedelta(days=14)):
            self.assertTrue(all(t["priority"] == "must" for p in store.weekend(day)["people"] for t in p["carried"]))

    def test_nothing_carries_from_a_weekend_nobody_opened(self):
        self.store.weekend(NEXT)
        self.assertEqual([len(p["carried"]) for p in self.store.weekend(NEXT)["people"]], [0, 0])

    def test_catalog_edits_keep_ticks_and_rename_safely(self):
        self.store.weekend(SATURDAY)
        self.store.toggle(SATURDAY, "mop", True)
        edited = [dict(t) for t in STARTER]
        for task in edited:
            if task["id"] == "mop":
                task["name"] = "Mop everything"
        self.store.update_catalog(edited + [{"id": "new", "name": "New chore", "area": "Hall", "minutes": 5,
                                             "priority": "optional", "frequency": {"type": "weekly"}}])
        weekend = self.store.weekend(SATURDAY)
        mop = next(t for p in weekend["people"] for t in p["must"] if t["id"] == "mop")
        self.assertEqual((mop["name"], mop["done"]), ("Mop everything", True))
        self.store.update_settings(members=["Jamie", "Robin"])
        self.assertEqual([p["name"] for p in self.store.weekend(SATURDAY)["people"]], ["Jamie", "Robin"])

    def test_bad_edits_change_nothing(self):
        before = open(self.path, encoding="utf-8").read()
        for catalog in ([{"id": "x"}], "nope", [STARTER[0], STARTER[0]]):
            with self.assertRaises(CatalogError):
                self.store.update_catalog(catalog)
        with self.assertRaises(CatalogError):
            self.store.update_settings(members=["same", "same"])
        with self.assertRaises(CatalogError):
            self.store.update_settings(budget={"min": 130, "max": 120})
        self.assertEqual(open(self.path, encoding="utf-8").read(), before)
        self.assertEqual(self.store.reset_catalog(), None)
        self.assertEqual(len(self.store.settings()["catalog"]), len(STARTER))

    def test_damaged_file_is_reported_and_left_alone(self):
        for content in ("{not json", json.dumps({"version": 99}), json.dumps({"version": 1, "members": ["a"]}),
                        json.dumps({"version": 1, "members": ["a", "b"], "budget": {"min": 60, "max": 120},
                                    "catalog": [{"id": "x"}], "completion": {}, "dismissed": {}, "seen": []})):
            with open(self.path, "w", encoding="utf-8") as handle:
                handle.write(content)
            with self.assertRaises(RuntimeError):
                Store(self.path, STARTER)
            self.assertEqual(open(self.path, encoding="utf-8").read(), content)

    def test_saves_leave_no_temp_files(self):
        self.store.weekend(SATURDAY)
        self.store.toggle(SATURDAY, "mop", True)
        self.assertEqual(os.listdir(os.path.dirname(self.path)), ["tidyturn-state.json"])


if __name__ == "__main__":
    unittest.main()
