"""Checks for Revision 1 of the TidyTurn v2 candidate (review round run 21).

Backend rules are tested by running them: a waiting chore is listed once,
weekends at the start of the calendar do not crash, waiting chores count
towards the time target, and "Let it go" lasts two weekends.
The page files are checked by reading their source, because the test suite
runs in Python without a browser. Run browser.cjs for matching interaction tests against a temporary server.
All names here are fictional.
"""
import copy
import datetime as dt
import hashlib
import json
import os
import re
import tempfile
import unittest

from common import DEFAULT_CATALOG, MEMBERS, ROOT
from tidyturn import engine
from tidyturn.engine import CatalogError, status_for
from tidyturn.storage import Store

ANCHOR_WEEKENDS = [dt.date(2024, 1, 6), dt.date(2024, 1, 13)]      # the first weekends the engine knows
BEFORE_ANCHOR = dt.date(2023, 12, 30)


def digest(path):
    with open(path, "rb") as handle:
        return hashlib.sha256(handle.read()).hexdigest()


def flat(weekend, group):
    return [t for p in weekend["people"] for t in p[group]]


def catalog_with_monthly_chores():
    """Two weekly chores and five monthly ones, so one monthly chore
    (m5) lands on both 2026-01-31 and 2026-02-07."""
    catalog = [
        {"id": "w1", "name": "Weekly one", "area": "Home", "minutes": 10, "priority": "must", "frequency": {"type": "weekly"}},
        {"id": "w2", "name": "Weekly two", "area": "Home", "minutes": 10, "priority": "must", "frequency": {"type": "weekly"}},
        {"id": "opt", "name": "Optional", "area": "Home", "minutes": 5, "priority": "optional", "frequency": {"type": "weekly"}},
    ]
    catalog += [{"id": "m%d" % i, "name": "Monthly %d" % i, "area": "Home", "minutes": 20, "priority": "must",
                 "frequency": {"type": "monthly"}} for i in range(1, 6)]
    return catalog


class BackendRules(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.mkdtemp()
        self.path = os.path.join(self.folder, "tidyturn-state.json")
        self.store = Store(self.path, catalog_with_monthly_chores())
        self.store.update_settings(members=MEMBERS)

    def tick(self, day, task_id, done=True):
        self.store.toggle(day, task_id, done)

    def owner_of(self, day, task_id):
        return next(p["name"] for p in self.store.schedule().weekend(day)["people"] if task_id in {t["id"] for t in p["tasks"]})

    # --- item 6a: one line per waiting chore ---------------------------------
    def test_monthly_chore_missed_twice_is_listed_once(self):
        jan, feb, shown = dt.date(2026, 1, 31), dt.date(2026, 2, 7), dt.date(2026, 2, 14)
        self.assertEqual(self.owner_of(jan, "m5"), MEMBERS[1])
        self.assertEqual(self.owner_of(feb, "m5"), MEMBERS[0])
        self.tick(jan, "w2")                 # Sam ticked something of their own on 31 Jan
        self.tick(feb, "w2")                 # Alex ticked something of their own on 7 Feb
        weekend = self.store.weekend(shown)
        waiting = flat(weekend, "carried")
        self.assertEqual([t["id"] for t in waiting], ["m5"])
        self.assertEqual((waiting[0]["carried_from"], waiting[0]["carry_count"], waiting[0]["owner"]), (jan.isoformat(), 2, MEMBERS[1]))
        self.assertEqual(self.store.weekend(shown)["people"][1]["carried"], waiting)
        self.assertEqual(self.store.weekend(shown)["people"][0]["carried"], [])
        # It can be ticked once on the weekend, and that one tick is what the card shows.
        self.tick(shown, "m5")
        weekend = self.store.weekend(shown)
        self.assertEqual([(t["id"], t["done"]) for t in flat(weekend, "carried")], [("m5", True)])

    # --- item 6b: weekends at the start of the calendar --------------------------
    def test_first_weekends_open_without_error_and_write_nothing(self):
        for day in ANCHOR_WEEKENDS:
            weekend = self.store.weekend(day)
            self.assertEqual(weekend["saturday"], day.isoformat())
            self.assertEqual(flat(weekend, "carried"), [])
            self.assertFalse(any(t["missed_last_time"] for t in flat(weekend, "must")))
        self.tick(ANCHOR_WEEKENDS[0], "w1")
        before = digest(self.path)
        for day in ANCHOR_WEEKENDS + [d + dt.timedelta(days=1) for d in ANCHOR_WEEKENDS]:
            self.store.weekend(day)
        self.assertEqual(digest(self.path), before)

    def test_weekends_before_the_first_one_are_still_refused(self):
        before = digest(self.path)
        with self.assertRaises(CatalogError):
            self.store.weekend(BEFORE_ANCHOR)
        with self.assertRaises(CatalogError):
            self.store.toggle(BEFORE_ANCHOR, "w1", True)
        self.assertEqual(digest(self.path), before)

    # --- item 6c: waiting chores count towards the time target -------------------
    def test_waiting_chore_counts_towards_the_target_until_unticked(self):
        jan, feb, shown = dt.date(2026, 1, 31), dt.date(2026, 2, 7), dt.date(2026, 2, 14)
        self.tick(jan, "w2")
        self.tick(feb, "w2")
        self.store.update_settings(budget={"min": 5, "max": 1000})
        weekend = self.store.weekend(shown)
        sam = weekend["people"][1]
        self.assertEqual([t["id"] for t in sam["carried"]], ["m5"])
        planned_must = sam["must_minutes"] if "must_minutes" in sam else sum(t["minutes"] for t in sam["must"])
        waiting_minutes = sum(t["minutes"] for t in sam["carried"])
        self.assertEqual(waiting_minutes, 20)
        rule = {"must_minutes": planned_must + waiting_minutes, "total_minutes": planned_must + waiting_minutes}
        self.assertEqual(sam["status"], status_for(rule, weekend["budget"]))
        # Make the target sit between the planned chores and the planned plus waiting ones.
        self.store.update_settings(budget={"min": 5, "max": planned_must + waiting_minutes - 1})
        weekend = self.store.weekend(shown)
        sam = weekend["people"][1]
        self.assertEqual((sam["status"], sam["progress"]["remaining_minutes"]), ("over", planned_must + waiting_minutes))
        self.tick(shown, "m5")
        sam = self.store.weekend(shown)["people"][1]
        # Ticking the waiting chore changes the minutes left, not the flag.
        self.assertEqual((sam["status"], sam["progress"]["remaining_minutes"]), ("over", planned_must))
        self.tick(shown, "m5", False)
        sam = self.store.weekend(shown)["people"][1]
        self.assertEqual((sam["status"], sam["progress"]["remaining_minutes"]), ("over", planned_must + waiting_minutes))

    def test_time_flag_reads_the_same_before_and_after_ticking_a_waiting_chore(self):
        self.store = Store(os.path.join(self.folder, "starter.json"), DEFAULT_CATALOG)
        self.store.update_settings(members=MEMBERS)
        weekly = {t["id"] for t in DEFAULT_CATALOG if t["frequency"]["type"] == "weekly"}
        first, second = dt.date(2026, 11, 28), dt.date(2026, 12, 5)
        chore = sorted({t["id"] for p in self.store.schedule().weekend(first)["people"] if p["name"] == MEMBERS[1]
                        for t in p["tasks"] if t["priority"] == "must"} & weekly)[0]
        self.tick(first, chore)
        weekend = self.store.weekend(second)
        sam = next(p for p in weekend["people"] if p["name"] == MEMBERS[1])
        self.assertEqual([t["id"] for t in sam["carried"]], ["mo-vacuum-furniture-edges"])
        planned = sum(t["minutes"] for t in sam["must"])
        waiting = sum(t["minutes"] for t in sam["carried"])
        self.store.update_settings(budget={"min": 5, "max": planned + waiting - 1})
        before = next(p for p in self.store.weekend(second)["people"] if p["name"] == MEMBERS[1])
        self.assertEqual(before["status"], "over")
        self.tick(second, sam["carried"][0]["id"])
        after = next(p for p in self.store.weekend(second)["people"] if p["name"] == MEMBERS[1])
        self.assertEqual(after["status"], before["status"])
        self.assertEqual(after["progress"]["remaining_minutes"], before["progress"]["remaining_minutes"] - sam["carried"][0]["minutes"])

    # --- Polish: Let it go lasts two weekends -----------------------------------
    def test_let_go_on_one_weekend_also_covers_the_next(self):
        # With the starter list, one tick on 28 Nov leaves a furniture chore waiting for two weekends.
        self.store = Store(os.path.join(self.folder, "other.json"), DEFAULT_CATALOG)
        self.store.update_settings(members=MEMBERS)
        chore = self.tick_one_of_starter_list(dt.date(2026, 11, 28))
        first, second, third = [dt.date(2026, 12, 5) + dt.timedelta(days=7 * i) for i in range(3)]
        waiting = "mo-vacuum-furniture-edges"
        self.assertEqual([t["id"] for t in flat(self.store.weekend(first), "carried")], [waiting])
        self.store.dismiss(first, waiting)     # let go on the first weekend it waits
        self.assertEqual(flat(self.store.weekend(first), "carried"), [])
        self.assertEqual(flat(self.store.weekend(second), "carried"), [])     # still let go on the next weekend
        self.assertEqual(flat(self.store.weekend(third), "carried"), [])      # by then its two weekends are over
        # The same tick without a dismissal keeps the chore waiting on both weekends.
        other = Store(os.path.join(self.folder, "third.json"), DEFAULT_CATALOG)
        other.update_settings(members=MEMBERS)
        other.toggle(dt.date(2026, 11, 28), chore, True)
        self.assertEqual([t["carry_count"] for t in flat(other.weekend(first), "carried") if t["id"] == waiting], [1])
        self.assertEqual([t["carry_count"] for t in flat(other.weekend(second), "carried") if t["id"] == waiting], [2])

    def tick_one_of_starter_list(self, day, name=MEMBERS[1]):
        weekly = {t["id"] for t in DEFAULT_CATALOG if t["frequency"]["type"] == "weekly"}
        chore = sorted({t["id"] for p in self.store.schedule().weekend(day)["people"] if p["name"] == name
                        for t in p["tasks"] if t["priority"] == "must"} & weekly)[0]
        self.tick(day, chore)
        return chore

    def read_dismissed(self):
        with open(self.path, encoding="utf-8") as handle:
            return json.load(handle)["dismissed"]


class PageSource(unittest.TestCase):
    """Revision 1 items 1-5 and the page polish, read from the page files."""

    @classmethod
    def setUpClass(cls):
        with open(os.path.join(ROOT, "web", "app.js"), encoding="utf-8") as handle:
            cls.js = handle.read()
        with open(os.path.join(ROOT, "web", "style.css"), encoding="utf-8") as handle:
            cls.css = handle.read()
        with open(os.path.join(ROOT, "web", "index.html"), encoding="utf-8") as handle:
            cls.html = handle.read()
        cls.phone = cls.css[cls.css.index("@media (max-width: 640px)"):]
        cls.desktop = cls.css[:cls.css.index("@media (max-width: 640px)")]

    def test_item1_ticked_chore_gets_the_done_class(self):
        # Scheduled and carried rows now use the same template.
        self.assertIn('class="chore${item.done ? " done" : ""}"', self.js)
        self.assertIn('${item.done ? "checked" : ""}', self.js)
        self.assertIn(".chore.done .title", self.css)

    def test_item2_catalog_error_is_scrolled_into_view_and_focused(self):
        self.assertIn('saveCatalog(draft, "catalog-error")', self.js)
        self.assertIn('const box = $(errorId)', self.js)
        self.assertIn("box.scrollIntoView(", self.js)
        self.assertIn("box.focus()", self.js)
        self.assertIn('id="catalog-error" role="alert" tabindex="-1"', self.html)

    def test_item3_each_select_uses_the_saved_value(self):
        self.assertIn('$("priority").value = task?.priority', self.js)
        self.assertIn('$("type").value = freq?.type', self.js)
        self.assertIn('<option value="must">Must do</option>', self.html)
        self.assertIn('<option value="weekly">Every weekend</option>', self.html)

    def test_item4_phone_header_and_waiting_rows(self):
        self.assertIn('.top nav { grid-row:2;', self.phone)
        self.assertIn('.who { grid-column:1/-1;', self.phone)
        self.assertIn('min-height:var(--tap)', self.desktop)
        self.assertIn(".group.carried .letgo { grid-area: letgo;", self.phone)
        self.assertIn(".group.carried .how { grid-area: how;", self.phone)

    def test_item5_checkbox_margin_and_one_person_layout(self):
        checkbox = re.search(r"\.chore > input \{[^}]*\}", self.css).group(0)
        margins = re.findall(r"margin(?:-left)?:", checkbox)
        self.assertEqual(margins, ["margin:"])
        self.assertIn(".lists.single { grid-template-columns: minmax(0, 1fr);", self.desktop)
        self.assertIn('$("lists").classList.toggle("single", view !== "both")', self.js)

    def test_polish_in_the_page_files(self):
        self.assertLess(self.js.index('group(person,index,"carried"'), self.js.index('group(person,index,"optional"'))
        self.assertIn('over.length === 1 ? " has" : " have"', self.js)
        self.assertIn(".letgo:disabled", self.css)
        self.assertIn("item.missed_last_time && !item.done", self.js)
        self.assertIn("catalogIsDirty() && !await confirmAction(", self.js)
        self.assertIn("!Array.isArray(parsed) && !Array.isArray(parsed?.tasks)", self.js)
        self.assertNotIn("draft = parsed", self.js)


if __name__ == "__main__":
    unittest.main()
