"""Shared helpers for the TidyTurn tests."""
import datetime as dt
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from tidyturn.engine import CatalogError, Schedule, to_saturday, week_index  # noqa: E402

for _name in ("STARTER", "RESEARCH"):
    pass
with open(os.path.join(ROOT, "tests", "fixture_catalog.json"), encoding="utf-8") as _handle:
    STARTER = json.load(_handle)
with open(os.path.join(ROOT, "tests", "research_catalog.json"), encoding="utf-8") as _handle:
    RESEARCH = json.load(_handle)
with open(os.path.join(ROOT, "tidyturn", "default_catalog.json"), encoding="utf-8") as _handle:
    DEFAULT_CATALOG = json.load(_handle)

MEMBERS = ["Alex", "Sam"]
SATURDAY = dt.date(2026, 1, 3)   # a Saturday


def by_id(catalog):
    return {task["id"]: task for task in catalog}


def assigned(weekend):
    """Map task id -> owner index for one weekend."""
    out = {}
    for index, person in enumerate(weekend["people"]):
        for group in ("must", "optional"):
            out[person[group][0]["id"]] = index
    return out


def plan_ids(weekend):
    """Task id -> owner index for the engine's raw plan."""
    return {task["id"]: index for index, person in enumerate(weekend["people"])
            for task in person["tasks"]}


def expected_due(catalog, saturday):
    """Which chores an independent reading of the rules says are due."""
    index = week_index(saturday)
    due = set()
    for task in catalog:
        freq = task["frequency"]
        if freq["type"] == "weekly":
            due.add(task["id"])
        elif freq["type"] == "every_n_weeks" and (index - freq["phase"]) % freq["weeks"] == 0:
            due.add(task["id"])
    return due


def ids(schedule, day):
    return set(plan_ids(schedule.weekend(day)))
