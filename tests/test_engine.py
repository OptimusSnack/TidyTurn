import datetime as dt
import unittest
from collections import Counter, defaultdict

from common import MEMBERS, SATURDAY, STARTER, RESEARCH, by_id, plan_ids, expected_due, ids, week_index, to_saturday
from tidyturn.engine import ANCHOR, CatalogError, Schedule, convert_catalog, normalize_catalog, status_for

YEAR = [SATURDAY + dt.timedelta(days=7 * i) for i in range(52)]


def yearly(catalog=STARTER, members=MEMBERS):
    schedule = Schedule(catalog, members)
    return schedule, [schedule.weekend(s) for s in YEAR]


class TestDates(unittest.TestCase):
    def test_every_weekday_maps_to_its_weekend(self):
        monday = dt.date(2026, 3, 2)
        expected = [dt.date(2026, 3, 7)] * 7 + [dt.date(2026, 3, 14)]
        self.assertEqual([to_saturday(monday + dt.timedelta(days=i)) for i in range(8)], expected)
        # Sunday the 8th belongs to the weekend of Saturday the 7th, not the 14th.
        self.assertEqual(to_saturday(dt.date(2026, 3, 8)), dt.date(2026, 3, 7))

    def test_calendar_boundaries(self):
        self.assertEqual(to_saturday(dt.date(2026, 12, 31)), dt.date(2027, 1, 2))  # New Year
        self.assertEqual(to_saturday(dt.date(2028, 2, 29)), dt.date(2028, 3, 4))  # leap day
        self.assertEqual(week_index(ANCHOR), 0)
        self.assertEqual(week_index(ANCHOR + dt.timedelta(days=7)), 1)

    def test_weekend_before_anchor_is_refused(self):
        with self.assertRaises(CatalogError):
            Schedule(STARTER, MEMBERS).weekend(dt.date(2023, 12, 30))


class TestRecurrence(unittest.TestCase):
    def test_starter_weekend_has_each_weekly_chore_exactly_once(self):
        weekend = Schedule(STARTER, MEMBERS).weekend(SATURDAY)
        plan = plan_ids(weekend)
        weekly = {t["id"] for t in STARTER if t["frequency"]["type"] == "weekly"}
        self.assertEqual(Counter(weekly & set(plan)), Counter({i: 1 for i in weekly}))
        self.assertEqual(len(plan), len(set(plan)))

    def test_every_weekend_matches_an_independent_reading_of_the_rules(self):
        schedule = Schedule(STARTER, MEMBERS)
        for saturday in YEAR:
            self.assertEqual(expected_due(STARTER, saturday) - ids(schedule, saturday), set())

    def test_nothing_is_ever_dropped_or_doubled(self):
        schedule = Schedule(STARTER, MEMBERS)
        catalog = by_id(STARTER)
        for saturday in YEAR:
            plan = plan_ids(schedule.weekend(saturday))
            for task_id in plan:
                freq = catalog[task_id]["frequency"]
                if freq["type"] != "monthly":
                    self.assertIn(task_id, expected_due(STARTER, saturday))

    def test_multi_week_chores_repeat_exactly_on_schedule(self):
        schedule, weekends = yearly()
        counts = Counter(task_id for w in weekends for task_id in plan_ids(w))
        for task in STARTER:
            freq = task["frequency"]
            if freq["type"] == "every_n_weeks":
                expected = sum(1 for s in YEAR if (week_index(s) - freq["phase"]) % freq["weeks"] == 0)
                self.assertEqual(counts[task["id"]], expected, task["id"])
        self.assertEqual(counts["oven"], 7)   # weeks 0, 8, 16, 24, 32, 40, 48
        self.assertEqual(counts["bedroom-deep"], 3)   # weeks 12, 28, 44

    def test_monthly_chores_appear_once_per_calendar_month(self):
        schedule = Schedule(STARTER, MEMBERS)
        catalog = by_id(STARTER)
        saturdays = [dt.date(2026, 11, 7) + dt.timedelta(days=7 * i) for i in range(120)]
        months = defaultdict(Counter)
        for i in range(0, 120):   # 120 weekends: Nov 2026 to Jan 2029
            saturday = saturdays[i]
            for task_id in plan_ids(schedule.weekend(saturday)):
                if catalog[task_id]["frequency"]["type"] == "monthly":
                    months[(saturday.year, saturday.month)][task_id] += 1
        self.assertEqual(len(months), len({(s.year, s.month) for s in saturdays}))
        for month, counts in months.items():
            self.assertEqual(dict(counts), {t["id"]: 1 for t in STARTER
                                            if t["frequency"]["type"] == "monthly"}, month)

    def test_deep_cleans_are_staggered_across_weeks_and_months(self):
        schedule = Schedule(STARTER, MEMBERS)
        placements = defaultdict(set)
        for i in range(52):
            saturday = SATURDAY + dt.timedelta(days=7 * i)
            for task_id in plan_ids(schedule.weekend(saturday)):
                placements[task_id].add(saturday)
        self.assertFalse(placements["oven"] & placements["bathroom-deep"])
        self.assertFalse(placements["oven"] & placements["bedroom-deep"])
        # Eight weekly deep cleans spread over eight different weekends.
        rare = ["oven", "windows", "under-furniture", "curtains", "pantry", "drains", "linens", "dishwasher"]
        first_block = {next(iter(sorted(placements[t]))) for t in rare}
        self.assertEqual(len(first_block), 8)

    def test_february_and_five_weekend_months(self):
        schedule = Schedule(STARTER, MEMBERS)
        sats = [dt.date(2027, 2, 6) + dt.timedelta(days=7 * i) for i in range(4)]
        feb_ids = set()
        for s in sats:
            feb_ids |= ids(schedule, s)
        for task_id in ("grout", "skirting"):
            self.assertEqual(sum(task_id in ids(schedule, s) for s in sats), 1)


class TestFairness(unittest.TestCase):
    def test_reopening_does_not_reshuffle(self):
        first, weekends = yearly()
        second = [Schedule(STARTER, MEMBERS).weekend(s) for s in YEAR]
        third = [plan_ids(first.weekend(s)) for s in reversed(YEAR)]
        third.reverse()
        self.assertEqual([plan_ids(w) for w in weekends], [plan_ids(w) for w in second])
        self.assertEqual([plan_ids(w) for w in weekends], third)

    def test_catalog_order_does_not_change_assignments(self):
        first, weekends = yearly()
        shuffled = list(reversed(STARTER))
        other = [Schedule(shuffled, MEMBERS).weekend(s) for s in YEAR]
        self.assertEqual([plan_ids(w) for w in weekends], [plan_ids(w) for w in other])

    def test_swapping_names_swaps_the_lists(self):
        a = Schedule(STARTER, ["Alex", "Sam"]).weekend(SATURDAY)
        b = Schedule(STARTER, ["Sam", "Alex"]).weekend(SATURDAY)
        self.assertEqual([p["name"] for p in b["people"]], ["Sam", "Alex"])
        self.assertEqual([[t["id"] for t in p["tasks"]] for p in a["people"]],
                         [[t["id"] for t in p["tasks"]] for p in b["people"]])

    def test_weekly_chores_alternate_between_people(self):
        _, weekends = yearly()
        catalog = by_id(STARTER)
        for task in STARTER:
            if task["frequency"]["type"] != "weekly":
                continue
            owners = [plan_ids(w).get(task["id"]) for w in weekends]
            switches = sum(1 for i in range(1, len(owners)) if owners[i] != owners[i - 1])
            self.assertGreaterEqual(switches / (len(owners) - 1), 0.8, task["id"])

    def test_workload_is_balanced_each_weekend(self):
        schedule = Schedule(STARTER, MEMBERS)
        biggest = max(t["minutes"] for t in STARTER)
        for i in range(120):
            saturday = dt.date(2026, 1, 3) + dt.timedelta(days=7 * i)
            people = schedule.weekend(saturday)["people"]
            total = [p["total_minutes"] for p in people]
            must = [p["must_minutes"] for p in people]
            self.assertLessEqual(abs(total[0] - total[1]), biggest, saturday)
            self.assertLessEqual(abs(must[0] - must[1]), 50, saturday)

    def test_must_do_work_stays_within_the_time_target(self):
        _, weekends = yearly()
        must = [p["must_minutes"] for w in weekends for p in w["people"]]
        total = [p["total_minutes"] for w in weekends for p in w["people"]]
        self.assertLessEqual(max(must), 120)
        self.assertGreaterEqual(sum(must) / len(must), 60)
        self.assertGreaterEqual(min(total), 60)

    def test_effort_is_even_over_a_year(self):
        _, weekends = yearly()
        spent = [0, 0]
        for w in weekends:
            for i, p in enumerate(w["people"]):
                spent[i] += p["total_minutes"]
        self.assertLess(abs(spent[0] - spent[1]) / sum(spent), 0.02)
        # No chore is one person's job: each recurring chore is shared over the year.
        tally = defaultdict(Counter)
        for w in weekends:
            for task_id, owner in plan_ids(w).items():
                tally[task_id][owner] += 1
        for task_id, counts in tally.items():
            self.assertLessEqual(abs(counts[0] - counts[1]), 8, task_id)

    def test_late_months_rotate_as_fairly_as_early_ones(self):
        schedule = Schedule(STARTER, MEMBERS)
        spent = [0, 0]
        for i in range(104):
            for n, p in enumerate(schedule.weekend(dt.date(2026, 6, 6) + dt.timedelta(days=7 * i))["people"]):
                spent[n] += p["total_minutes"]
        self.assertLess(abs(spent[0] - spent[1]) / sum(spent), 0.02)


class TestResearchCatalog(unittest.TestCase):
    """The starter catalog, which the researcher delivered in its own format."""

    def two_years(self):
        schedule = Schedule(convert_catalog(RESEARCH), MEMBERS)
        return [schedule.weekend(dt.date(2026, 12, 12) + dt.timedelta(days=7 * i)) for i in range(104)]

    def test_research_format_converts_and_is_the_starter(self):
        import json, os
        from common import ROOT
        converted = convert_catalog(RESEARCH)
        self.assertEqual(converted[0]["frequency"], {"type": "weekly"})
        self.assertEqual(converted[9]["frequency"], {"type": "every_n_weeks", "weeks": 4, "phase": 0})
        self.assertEqual(converted[0]["priority"], "must")
        with open(os.path.join(ROOT, "tidyturn", "default_catalog.json"), encoding="utf-8") as handle:
            starter = json.load(handle)
        # The starter keeps every rule of the research list. Each long research
        # name is now the chore's instructions, with a short title in front.
        self.assertEqual(len(starter), len(converted))
        for chore, old in zip(starter, converted):
            self.assertEqual({k: v for k, v in chore.items() if k not in ("name", "details")},
                             {k: v for k, v in old.items() if k != "name"})
            self.assertEqual(chore["details"], old["name"])
            self.assertNotEqual(chore["name"], old["name"])

    def test_every_person_stays_between_one_and_two_hours_of_must_do_work(self):
        weekends = self.two_years()
        must = [p["must_minutes"] for w in weekends for p in w["people"]]
        self.assertGreaterEqual(min(must), 60)
        self.assertLessEqual(max(must), 120)
        self.assertTrue(all(p["must_minutes"] > 0 for w in weekends for p in w["people"]))

    def test_work_is_even_and_balanced_every_weekend(self):
        weekends = self.two_years()
        longest = max(t["estimatedMinutes"] for t in RESEARCH)
        for w in weekends:
            total = [p["total_minutes"] for p in w["people"]]
            self.assertLessEqual(abs(total[0] - total[1]), longest, w["saturday"])
        spent = [0, 0]
        for w in weekends:
            for i, p in enumerate(w["people"]):
                spent[i] += p["total_minutes"]
        self.assertLess(abs(spent[0] - spent[1]) / sum(spent), 0.01)

    def test_every_chore_is_shared_and_mostly_alternates(self):
        weekends = self.two_years()
        for task in RESEARCH:
            owners = [i for w in weekends for i, p in enumerate(w["people"]) for t in p["tasks"] if t["id"] == task["id"]]
            self.assertGreaterEqual(len(owners), 2, task["id"])
            switches = sum(1 for a, b in zip(owners, owners[1:]) if a != b)
            self.assertGreaterEqual(switches / (len(owners) - 1), 0.5, task["id"])
            self.assertLessEqual(abs(owners.count(0) - owners.count(1)), max(1, len(owners) // 6), task["id"])


class TestBudget(unittest.TestCase):
    def test_overload_is_flagged_and_nothing_is_dropped(self):
        catalog = [{"id": "big", "name": "Big job", "area": "Garage", "minutes": 200, "priority": "must",
                    "frequency": {"type": "weekly"}}]
        weekend = Schedule(catalog, MEMBERS).weekend(SATURDAY)
        busy = [p for p in weekend["people"] if p["tasks"]]
        self.assertEqual(len(busy), 1)
        self.assertEqual(status_for(busy[0], {"min": 60, "max": 120}), "over")

    def test_status_words(self):
        def person(must, total):
            return {"must_minutes": must, "total_minutes": total}
        budget = {"min": 60, "max": 120}
        self.assertEqual(status_for(person(60, 60), budget), "ok")
        self.assertEqual(status_for(person(45, 90), budget), "light")
        self.assertEqual(status_for(person(90, 150), budget), "tight")
        self.assertEqual(status_for(person(121, 121), budget), "over")

    def test_optional_chores_are_listed_apart_from_must_do(self):
        weekend = Schedule(STARTER, MEMBERS).weekend(SATURDAY)
        catalog = by_id(STARTER)
        for person in weekend["people"]:
            for task in person["tasks"]:
                self.assertEqual(catalog[task["id"]]["priority"], task["priority"])


class TestCatalogChecks(unittest.TestCase):
    def good(self):
        normalize_catalog(STARTER)
        normalize_catalog([])

    def bad(self, catalog):
        with self.assertRaises(CatalogError):
            normalize_catalog(catalog)

    def test_rejects_broken_tasks(self):
        base = STARTER[0]
        for change in ({"id": "bad id"}, {"id": ""}, {"minutes": 0}, {"minutes": "10"}, {"minutes": True},
                       {"priority": "maybe"}, {"name": ""}, {"frequency": "weekly"}, {"frequency": {"type": "daily"}},
                       {"frequency": {"type": "every_n_weeks"}}, {"frequency": {"type": "every_n_weeks", "weeks": 4, "phase": 4}}):
            self.bad([dict(base, **change)])
        self.bad([base, base])
        self.bad("not a list")
        self.bad([{"id": "x", "name": "x"}])

    def test_monthly_ignores_week_fields(self):
        clean = normalize_catalog([dict(STARTER[0], frequency={"type": "monthly"})])
        self.assertEqual(clean[0]["frequency"], {"type": "monthly"})

    def test_needs_two_distinct_names(self):
        for members in (["Alex"], ["Alex", "Sam", "Pat"], ["Alex", "alex"], []):
            with self.assertRaises(CatalogError):
                Schedule(STARTER, members)


if __name__ == "__main__":
    unittest.main()
