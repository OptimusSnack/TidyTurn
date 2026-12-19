"""Checks for the second TidyTurn revision.

Covers read-only browsing, person-specific misses, backend progress, chore
instructions and the starter-title upgrade. All names here are fictional.
"""
import copy
import datetime as dt
import hashlib
import json
import os
import tempfile
import unittest

from common import DEFAULT_CATALOG, MEMBERS, ROOT, STARTER as FIXTURE
from tidyturn import engine
from tidyturn.engine import CatalogError, normalize_task, normalize_catalog
from tidyturn.storage import Store

WEEKENDS = [dt.date(2026, 11, 28) + dt.timedelta(days=7 * i) for i in range(5)]   # Nov 28 to Dec 26
FIRST, SECOND, THIRD, FOURTH = WEEKENDS[:4]
with open(os.path.join(ROOT, "tests", "legacy_starters.json"), encoding="utf-8") as _handle:
    LEGACY_STARTERS = json.load(_handle)      # the unmodified starter list, frozen before any edit


def digest(path):
    with open(path, "rb") as handle:
        return hashlib.sha256(handle.read()).hexdigest()


def flat(weekend, group):
    return [t for p in weekend["people"] for t in p[group]]


class RevisionCase(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.mkdtemp()
        self.path = os.path.join(self.folder, "tidyturn-state.json")
        self.store = Store(self.path, DEFAULT_CATALOG)
        self.store.update_settings(members=MEMBERS)

    def read_state(self):
        with open(self.path, encoding="utf-8") as handle:
            return json.load(handle)

    def write_state(self, state):
        with open(self.path, "w", encoding="utf-8") as handle:
            json.dump(state, handle, indent=2, ensure_ascii=False)

    def person(self, weekend, name):
        return next(p for p in weekend["people"] if p["name"] == name)

    def plan_must(self, day, name):
        """Must-do chores the plain schedule gives a person on a weekend."""
        return {t["id"] for p in self.store.schedule().weekend(day)["people"] if p["name"] == name
                for t in p["tasks"] if t["priority"] == engine.MUST}

    def tick_one(self, day, name=MEMBERS[1]):
        """Tick one weekly chore of a person, leaving the rest of their work undone."""
        weekly = {t["id"] for t in DEFAULT_CATALOG if t["frequency"]["type"] == "weekly"}
        chore = sorted(self.plan_must(day, name) & weekly)[0]
        self.store.toggle(day, chore, True)
        return chore



class ReadOnlyBrowsing(RevisionCase):
    def test_browsing_five_weekends_changes_nothing(self):
        before = digest(self.path)
        for day in WEEKENDS + WEEKENDS[::-1] + [d + dt.timedelta(days=1) for d in WEEKENDS]:
            weekend = self.store.weekend(day)
            self.assertEqual(flat(weekend, "carried"), [], day)
            self.assertFalse([t for t in flat(weekend, "must") + flat(weekend, "optional") if t["missed_last_time"]], day)
        self.assertEqual(digest(self.path), before)
        self.assertEqual(self.read_state()["seen"], [])

    def test_legacy_seen_list_is_ignored_and_kept(self):
        state = self.read_state()
        state["seen"] = [d.isoformat() for d in WEEKENDS]
        self.write_state(state)
        before = digest(self.path)
        store = Store(self.path, DEFAULT_CATALOG)
        for day in WEEKENDS:
            self.assertEqual(flat(store.weekend(day), "carried"), [])
        self.assertEqual(digest(self.path), before)

    def test_values_other_than_true_are_not_ticks(self):
        state = self.read_state()
        state["completion"][FIRST.isoformat()] = {sorted(self.plan_must(FIRST, MEMBERS[0]))[0]: "yes"}
        self.write_state(state)
        store = Store(self.path, DEFAULT_CATALOG)
        self.assertEqual(flat(store.weekend(SECOND), "carried"), [])
        self.assertFalse(flat(store.weekend(FIRST), "must")[0]["done"])


class PersonSpecificMisses(RevisionCase):
    def test_only_the_person_who_ticked_gets_misses(self):
        ticked = self.tick_one(FIRST)
        weekend = self.store.weekend(SECOND)
        due_again = self.plan_must(SECOND, MEMBERS[0]) | self.plan_must(SECOND, MEMBERS[1])
        missed = {t["id"] for t in flat(weekend, "must") if t["missed_last_time"]}
        undone = self.plan_must(FIRST, MEMBERS[1]) - {ticked}
        self.assertEqual(undone & (self.plan_must(FIRST, MEMBERS[1]) - self.plan_must(SECOND, MEMBERS[1]) - self.plan_must(SECOND, MEMBERS[0])), {"mo-vacuum-furniture-edges"})
        self.assertEqual(missed, undone & due_again)
        waiting = flat(weekend, "carried")
        self.assertEqual({t["id"] for t in waiting}, undone - due_again)
        self.assertTrue(waiting and all(t["carried_from"] == FIRST.isoformat() and t["carry_count"] == 1 for t in waiting))
        self.assertEqual(self.person(weekend, MEMBERS[1])["carried"], waiting)
        self.assertEqual(self.person(weekend, MEMBERS[0])["carried"], [])

    def test_undoing_the_last_tick_removes_the_signal(self):
        self.tick_one(FIRST)
        weekend = self.store.weekend(SECOND)
        self.assertTrue(flat(weekend, "carried") or any(t["missed_last_time"] for t in flat(weekend, "must")))
        self.store.toggle(FIRST, self.read_state()["completion"][FIRST.isoformat()].popitem()[0], False)
        weekend = self.store.weekend(SECOND)
        self.assertEqual(flat(weekend, "carried"), [])
        self.assertFalse(any(t["missed_last_time"] for t in flat(weekend, "must")))

    def test_two_week_limit_holds_across_an_idle_weekend(self):
        self.tick_one(FIRST)
        carried = flat(self.store.weekend(SECOND), "carried")
        self.assertTrue(carried)
        ids = {t["id"] for t in carried}
        self.assertEqual([(t["id"], t["carry_count"]) for t in flat(self.store.weekend(THIRD), "carried") if t["id"] in ids],
                         sorted((i, 2) for i in ids))
        self.assertEqual([t for t in flat(self.store.weekend(FOURTH), "carried") if t["id"] in ids], [])

    def test_dismissal_let_go_and_ownership(self):
        self.tick_one(FIRST)
        waiting = flat(self.store.weekend(SECOND), "carried")
        self.store.dismiss(SECOND, waiting[0]["id"])
        after = self.store.weekend(SECOND)
        self.assertNotIn(waiting[0]["id"], {t["id"] for t in flat(after, "carried")})
        # Let it go on one weekend also covers the next, while the chore is inside its two weeks.
        self.assertNotIn(waiting[0]["id"], {t["id"] for t in flat(self.store.weekend(THIRD), "carried")})
        # Without a dismissal the same chore is still waiting on that weekend.
        reference = Store(os.path.join(tempfile.mkdtemp(), "tidyturn-state.json"), DEFAULT_CATALOG)
        reference.update_settings(members=MEMBERS)
        reference.toggle(FIRST, self.read_state()["completion"][FIRST.isoformat()].popitem()[0], True)
        self.assertEqual([t["id"] for t in waiting], [t["id"] for t in flat(reference.weekend(THIRD), "carried")])
        # A fresh dismissal is needed on a later weekend.
        self.assertEqual(self.read_state()["dismissed"], {SECOND.isoformat(): {waiting[0]["id"]: True}})
        # The chore stays with the person who missed it and cannot be ticked for the other.
        with self.assertRaises(CatalogError):
            self.store.toggle(SECOND, "not-waiting", True)

    def test_ticking_a_carry_over_keeps_it_on_screen_for_undo(self):
        self.tick_one(FIRST)
        chore = flat(self.store.weekend(SECOND), "carried")[0]["id"]
        self.store.toggle(SECOND, chore, True)
        weekend = self.store.weekend(SECOND)
        item = next(t for t in flat(weekend, "carried") if t["id"] == chore)
        self.assertTrue(item["done"])
        self.assertEqual(flat(self.store.weekend(THIRD), "carried"), [])
        self.store.toggle(SECOND, chore, False)
        self.assertIn(chore, {t["id"] for t in flat(self.store.weekend(THIRD), "carried")})

    def test_a_chore_missed_twice_is_listed_once_with_its_first_weekend(self):
        self.tick_one(FIRST)
        first_wait = {t["id"] for t in flat(self.store.weekend(SECOND), "carried")}
        self.tick_one(SECOND)          # engaged again, carry-over still not done
        third = flat(self.store.weekend(THIRD), "carried")
        listed = [t for t in third if t["id"] in first_wait]
        self.assertEqual(len(listed), len(first_wait))
        self.assertTrue(all(t["carry_count"] == 2 and t["carried_from"] == FIRST.isoformat() for t in listed))
        self.assertEqual([t for t in flat(self.store.weekend(FOURTH), "carried") if t["id"] in first_wait], [])


class BackendProgress(RevisionCase):
    def tick_group(self, day, name, group, done=True):
        for t in self.person(self.store.weekend(day), name)[group]:
            self.store.toggle(day, t["id"], done)

    def test_progress_counts_required_work_once_and_leaves_optional_out(self):
        alex = self.person(self.store.weekend(FIRST), MEMBERS[0])
        self.assertEqual(alex["progress"]["required_total"], len(alex["must"]) + len(alex["carried"]))
        self.assertEqual(alex["progress"]["remaining_minutes"], sum(t["minutes"] for t in alex["must"]))
        self.assertEqual(alex["progress"]["optional_minutes"], sum(t["minutes"] for t in alex["optional"]))
        self.tick_group(FIRST, MEMBERS[0], "optional")
        alex = self.person(self.store.weekend(FIRST), MEMBERS[0])
        self.assertFalse(alex["progress"]["finished"])
        self.assertEqual(alex["progress"]["required_done"], 0)
        self.tick_group(FIRST, MEMBERS[0], "must")
        alex = self.person(self.store.weekend(FIRST), MEMBERS[0])
        self.assertTrue(alex["progress"]["finished"])
        self.assertEqual((alex["progress"]["required_done"], alex["progress"]["remaining_minutes"]),
                         (alex["progress"]["required_total"], 0))
        self.store.toggle(FIRST, alex["must"][0]["id"], False)
        alex = self.person(self.store.weekend(FIRST), MEMBERS[0])
        self.assertFalse(alex["progress"]["finished"])
        self.assertEqual(alex["progress"]["remaining_minutes"], alex["must"][0]["minutes"])
        # Optional ticks do not count towards the required progress or its celebration.
        self.assertEqual(alex["progress"]["optional_done"], len(alex["optional"]))
        self.assertEqual(alex["progress"]["required_done"], alex["progress"]["required_total"] - 1)

    def test_carry_over_counts_once_in_required_progress(self):
        self.tick_one(FIRST)
        weekend = self.store.weekend(SECOND)
        sam = self.person(weekend, MEMBERS[1])
        waiting = sam["carried"]
        self.assertEqual([t["id"] for t in waiting], ["mo-vacuum-furniture-edges"])
        self.assertEqual(sam["progress"]["required_total"], len(sam["must"]) + len(waiting))
        self.assertEqual(sam["progress"]["remaining_minutes"],
                         sum(t["minutes"] for t in sam["must"]) + sum(t["minutes"] for t in waiting))
        self.store.toggle(SECOND, waiting[0]["id"], True)
        sam = self.person(self.store.weekend(SECOND), MEMBERS[1])
        self.assertEqual(sam["progress"]["remaining_minutes"], sum(t["minutes"] for t in sam["must"]))
        self.assertEqual(sam["progress"]["required_total"], len(sam["must"]) + len(sam["carried"]))

    def test_progress_is_the_same_after_reload_and_weekend_switch(self):
        self.tick_group(FIRST, MEMBERS[1], "must")
        before = self.person(self.store.weekend(FIRST), MEMBERS[1])["progress"]
        reopened = Store(self.path, DEFAULT_CATALOG)
        self.assertEqual(self.person(reopened.weekend(FIRST), MEMBERS[1])["progress"], before)
        self.store.weekend(SECOND)
        self.assertEqual(self.person(reopened.weekend(FIRST), MEMBERS[1])["progress"], before)


class ChoreInstructions(unittest.TestCase):
    def test_normalize_keeps_valid_instructions_and_refuses_bad_ones(self):
        task = normalize_task(dict(FIXTURE[0], details="  Wipe the counters, then the stovetop. "))
        self.assertEqual(task["details"], "Wipe the counters, then the stovetop.")
        self.assertNotIn("details", normalize_task(FIXTURE[0]))
        self.assertNotIn("details", normalize_task(dict(FIXTURE[0], details="   ")))
        for bad in (5, "x" * (engine.MAX_DETAILS + 1), [1], {"a": 1}):
            with self.assertRaises(CatalogError):
                normalize_task(dict(FIXTURE[0], details=bad))

    def test_instructions_travel_through_schedule_and_json(self):
        catalog = normalize_catalog([dict(FIXTURE[0], details="Do this, then that.")])
        schedule = engine.Schedule(catalog, MEMBERS)
        people = json.loads(json.dumps(schedule.weekend(dt.date(2026, 12, 12))["people"], default=str))
        task = next(t for p in people for t in p["tasks"] if t["id"] == FIXTURE[0]["id"])
        self.assertEqual(task["details"], "Do this, then that.")

    def test_store_and_api_round_trip_instructions(self):
        folder = tempfile.mkdtemp()
        store = Store(os.path.join(folder, "tidyturn-state.json"), DEFAULT_CATALOG)
        catalog = copy.deepcopy(DEFAULT_CATALOG)
        catalog[0]["details"] = "Counters, stovetop, sink, then the fronts of the appliances."
        store.update_catalog(catalog)
        self.assertEqual(store.settings()["catalog"][0]["details"], catalog[0]["details"])
        with open(os.path.join(folder, "tidyturn-state.json"), encoding="utf-8") as handle:
            self.assertEqual(json.load(handle)["catalog"][0]["details"], catalog[0]["details"])


class StarterTitleUpgrade(unittest.TestCase):
    def test_all_23_starters_match_the_frozen_legacy_list(self):
        self.assertEqual(len(LEGACY_STARTERS), 23)
        self.assertEqual(len(DEFAULT_CATALOG), 23)
        for legacy, new in zip(LEGACY_STARTERS, DEFAULT_CATALOG):
            self.assertEqual((legacy["id"], new["id"]), (legacy["id"], legacy["id"]))
            self.assertNotEqual(legacy["name"], new["name"])
            self.assertEqual(new["details"], legacy["name"])
            self.assertNotIn("details", legacy)

    def test_only_exact_starter_matches_are_upgraded(self):
        catalog = copy.deepcopy(LEGACY_STARTERS)
        catalog[0]["name"] = "My own kitchen routine"                    # edited name: keep
        catalog[1]["details"] = "Already has instructions"              # has details: keep
        catalog[2]["id"] = "my-custom-id"                               # custom id: keep
        upgraded, changed = engine.upgrade_legacy_names(catalog, DEFAULT_CATALOG)
        self.assertEqual(changed, 20)
        self.assertEqual([t["name"] for t in upgraded[:3]], [c["name"] for c in catalog[:3]])
        self.assertNotIn("details", upgraded[0])
        self.assertEqual(upgraded[0], catalog[0])
        self.assertEqual((upgraded[3]["name"], upgraded[3]["details"]), (DEFAULT_CATALOG[3]["name"], LEGACY_STARTERS[3]["name"]))

    def test_upgrading_twice_changes_nothing_more(self):
        once, first = engine.upgrade_legacy_names(LEGACY_STARTERS, DEFAULT_CATALOG)
        twice, second = engine.upgrade_legacy_names(once, DEFAULT_CATALOG)
        self.assertEqual((first, second, once == twice), (23, 0, True))

    def test_store_upgrades_in_memory_without_writing(self):
        folder = tempfile.mkdtemp()
        path = os.path.join(folder, "tidyturn-state.json")
        state = {"version": 1, "members": MEMBERS, "budget": {"min": 60, "max": 120},
                 "catalog": copy.deepcopy(LEGACY_STARTERS), "completion": {}, "dismissed": {}, "seen": []}
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(state, handle, indent=2, ensure_ascii=False)
        before = digest(path)
        store = Store(path, DEFAULT_CATALOG)
        names = [t["name"] for t in store.settings()["catalog"]]
        self.assertEqual(names, [t["name"] for t in DEFAULT_CATALOG])
        self.assertEqual(digest(path), before)                       # reading never writes
        store.toggle(dt.date(2026, 12, 12), DEFAULT_CATALOG[0]["id"], True)
        with open(path, encoding="utf-8") as handle:
            saved = json.load(handle)
        self.assertEqual([t["details"] for t in saved["catalog"]], [t["details"] for t in DEFAULT_CATALOG])
        self.assertEqual(saved["completion"]["2026-12-12"], {DEFAULT_CATALOG[0]["id"]: True})


if __name__ == "__main__":
    unittest.main()
