"""Saved state for TidyTurn: names, time target, catalog and ticked chores.

One JSON file next to nothing else. Writes are atomic: the old file is replaced
only after the new one is fully written.
"""
import datetime as dt
import json
import os
import re
import threading

from . import engine
from .engine import CatalogError, Schedule

DEFAULT_MEMBERS = ["Person 1", "Person 2"]
DEFAULT_PROFILES = [{"color": "#a582ed", "icon": "flower"}, {"color": "#ffa244", "icon": "sun"}]
ICONS = ("flower", "sun", "heart", "cat", "star", "cloud")
VERSION = 1
MAX_CARRY_WEEKS = 2   # a missed rare chore follows a person for two more weekends, then drops


def profiles(value):
    if not isinstance(value, list) or len(value) != 2:
        raise CatalogError("Choose a color and icon for both people.")
    result = []
    for item in value:
        if not isinstance(item, dict) or item.get("icon") not in ICONS:
            raise CatalogError("Choose a profile icon.")
        color = item.get("color")
        if not isinstance(color, str) or not re.fullmatch(r"#[0-9a-fA-F]{6}", color):
            raise CatalogError("Choose a valid profile color.")
        result.append({"color": color.lower(), "icon": item["icon"]})
    return result


def _empty():
    return {"version": VERSION, "members": DEFAULT_MEMBERS, "budget": {"min": 60, "max": 120},
            "catalog": [], "completion": {}, "dismissed": {}, "seen": []}


class Store:
    def __init__(self, path, default_catalog):
        self.path = path
        self.default_catalog = default_catalog
        self._lock = threading.RLock()
        self._state = self._load()
        try:
            self._validate(self._state)
        except (CatalogError, KeyError, TypeError) as error:
            raise RuntimeError("Saved data in %s is not usable (%s). "
                               "Move the file aside to start fresh; it was not changed." % (self.path, error)) from None

    # --- loading and saving -------------------------------------------------
    def _load(self):
        if not os.path.exists(self.path):
            state = _empty()
            state["catalog"] = self.default_catalog
            self._save(state)
            return state
        with open(self.path, encoding="utf-8") as handle:
            try:
                state = json.load(handle)
            except ValueError as error:
                raise RuntimeError("Saved data in %s is not valid JSON (%s). "
                                   "Move the file aside to start fresh; it was not changed."
                                   % (self.path, error)) from None
        if not isinstance(state, dict) or state.get("version") != VERSION:
            raise RuntimeError("Saved data in %s is not a TidyTurn version %d file. "
                               "It was not changed." % (self.path, VERSION))
        # Older saves hold the starter chores under their old long names. They
        # get short titles and their old name as instructions, in memory only.
        # Nothing is written until the household's next real change.
        if isinstance(state.get("catalog"), list):
            state["catalog"], _ = engine.upgrade_legacy_names(state["catalog"], self.default_catalog)
        return state

    @staticmethod
    def _validate(state):
        engine.normalize_members(state["members"])
        profiles(state.get("profiles", DEFAULT_PROFILES))
        engine.normalize_budget(state["budget"])
        engine.normalize_catalog(state["catalog"])
        for field in ("completion", "dismissed"):
            if not isinstance(state[field], dict):
                raise RuntimeError("Saved field '%s' is damaged." % field)
        if not isinstance(state["seen"], list):
            raise RuntimeError("Saved field 'seen' is damaged.")

    def _save(self, state):
        folder = os.path.dirname(os.path.abspath(self.path))
        os.makedirs(folder, exist_ok=True)
        temp = self.path + ".tmp"
        with open(temp, "w", encoding="utf-8") as handle:
            json.dump(state, handle, indent=2, ensure_ascii=False)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temp, self.path)

    def _commit(self, state):
        self._validate(state)
        self._save(state)
        self._state = state

    def _copy(self):
        return json.loads(json.dumps(self._state))

    # --- reading ------------------------------------------------------------
    def settings(self):
        with self._lock:
            state = self._state
            return {"members": list(state["members"]), "budget": dict(state["budget"]),
                    "profiles": profiles(state.get("profiles", DEFAULT_PROFILES)),
                    "catalog": self._copy()["catalog"]}

    def schedule(self):
        state = self._state
        return Schedule(state["catalog"], state["members"])

    # --- weekend views ------------------------------------------------------
    def weekend(self, day):
        """Return a weekend with ticked chores and carried-over chores attached.

        Reading a weekend never writes to the save file. A chore counts as
        missed only when its owner ticked at least one of their own chores
        that weekend, so looking at other weekends never creates misses.
        """
        with self._lock:
            plan = self.schedule().weekend(day)
            return self._view(plan)

    @staticmethod
    def _ticked(state, key):
        """The ticked chores of one weekend, as a set of ids. Only true counts."""
        done = state["completion"].get(key)
        if not isinstance(done, dict):
            return set()
        return {task_id for task_id, value in done.items() if value is True}

    @staticmethod
    def _let_go(state, saturday, task_id):
        """True when this person said "Let it go" for the chore on that weekend."""
        dismissed = state["dismissed"].get(saturday.isoformat())
        return isinstance(dismissed, dict) and bool(dismissed.get(task_id))

    def _engaged(self, plan):
        """True for each person who ticked at least one of their own chores that weekend."""
        done = self._ticked(self._state, plan["saturday"].isoformat())
        return [any(task["id"] in done for task in person["tasks"]) for person in plan["people"]]

    def _carry(self, plan):
        """Must-do chores still waiting from an earlier weekend.

        A chore is missed only on a weekend when its owner ticked something
        of their own. A missed chore that is due again is not copied; it just
        gets a "missed" mark on whichever list it is on now. A missed chore
        that is not due follows the same person for at most two more weekends,
        whether or not anyone used the app in between, then drops off. A chore
        is listed once, with its first weekend, and "Let it go" on one
        weekend keeps it away for the rest of its two-week limit.
        """
        state = self._state
        saturday = plan["saturday"]
        due_now = {t["id"] for p in plan["people"] for t in p["tasks"]}
        carried, badge = [], set()
        # Furthest weekend first, so a chore keeps its first weekend and its
        # two-week limit even if it was still waiting on the weekend between.
        for weeks in range(MAX_CARRY_WEEKS, 0, -1):
            origin = saturday - dt.timedelta(days=7 * weeks)
            if origin < engine.ANCHOR:      # nothing is scheduled before the first weekend
                continue
            origin_plan = self.schedule().weekend(origin)
            origin_done = self._ticked(state, origin.isoformat())
            engaged = self._engaged(origin_plan)
            # Ticked on any weekend since it was missed: no longer waiting.
            later = set()
            for step in range(1, weeks):
                later |= self._ticked(state, (origin + dt.timedelta(days=7 * step)).isoformat())
            for index, person in enumerate(origin_plan["people"]):
                if not engaged[index]:
                    continue
                for task in person["tasks"]:
                    if (task["frequency"]["type"] == "once" or
                            task["priority"] != engine.MUST or task["id"] in origin_done):
                        continue
                    if task["id"] in due_now:
                        if weeks == 1:
                            badge.add(task["id"])
                    elif not any(c["id"] == task["id"] for c in carried):   # listed once, from its first weekend
                        # Let go on this weekend or on any weekend since it was missed.
                        let_go_since = any(self._let_go(state, saturday - dt.timedelta(days=7 * step), task["id"])
                                           for step in range(weeks))
                        if task["id"] not in later and not let_go_since:
                            carried.append(dict(task, owner=person["name"], owner_index=index,
                                                carried_from=origin.isoformat(), carry_count=weeks))
        return carried, badge

    def _view(self, plan):
        state = self._state
        key = plan["saturday"].isoformat()
        done = self._ticked(state, key)
        carried, missed_badge = self._carry(plan)
        for index, person in enumerate(plan["people"]):
            must, optional = [], []
            for task in person["tasks"]:
                item = dict(task, done=task["id"] in done,
                            missed_last_time=task["id"] in missed_badge)
                (must if task["priority"] == engine.MUST else optional).append(item)
            waiting = [dict(t, done=t["id"] in done) for t in carried if t["owner_index"] == index]
            required = must + waiting
            remaining = sum(t["minutes"] for t in required if not t["done"])
            # Waiting chores count towards the time target like scheduled ones, whether
            # ticked or not; only the minutes left drop as they are ticked.
            waiting_minutes = sum(t["minutes"] for t in waiting)
            person.update(
                must=must, optional=optional, carried=waiting,
                progress={
                    "required_total": len(required),
                    "required_done": sum(1 for t in required if t["done"]),
                    "required_minutes": sum(t["minutes"] for t in required),
                    "remaining_minutes": remaining,
                    "finished": bool(required) and remaining == 0,
                    "optional_total": len(optional),
                    "optional_done": sum(1 for t in optional if t["done"]),
                    "optional_minutes": sum(t["minutes"] for t in optional),
                },
                status=engine.status_for({"must_minutes": person["must_minutes"] + waiting_minutes,
                                          "total_minutes": person["total_minutes"] + waiting_minutes},
                                         state["budget"]))
            del person["tasks"]
        return {"saturday": key, "people": plan["people"], "budget": dict(state["budget"])}

    def toggle(self, day, task_id, is_done):
        """Tick or untick one chore on one weekend."""
        if not isinstance(task_id, str) or not isinstance(is_done, bool):
            raise CatalogError("A tick needs a chore id and true or false.")
        with self._lock:
            plan = self.schedule().weekend(day)
            key = plan["saturday"].isoformat()
            previous = (plan["saturday"] - dt.timedelta(days=7)).isoformat()
            known = {t["id"] for p in plan["people"] for t in p["tasks"]}
            known |= {t["id"] for t in self._carry(plan)[0]}
            if task_id not in known:
                raise CatalogError("That chore is not on this weekend.")
            state = self._copy()
            weekend = state["completion"].setdefault(key, {})
            if is_done:
                weekend[task_id] = True
            else:
                weekend.pop(task_id, None)
            self._commit(state)

    def dismiss(self, day, task_id):
        """Say a carried-over chore does not need doing this weekend."""
        with self._lock:
            plan = self.schedule().weekend(day)
            state = self._copy()
            state["dismissed"].setdefault(plan["saturday"].isoformat(), {})[task_id] = True
            self._commit(state)

    # --- editing ------------------------------------------------------------
    def update_settings(self, members=None, budget=None, appearance=None):
        with self._lock:
            state = self._copy()
            if appearance is not None:
                state["profiles"] = profiles(appearance)
            if members is not None:
                state["members"] = engine.normalize_members(members)
            if budget is not None:
                state["budget"] = engine.normalize_budget(budget)
            self._commit(state)

    def update_catalog(self, catalog):
        with self._lock:
            state = self._copy()
            state["catalog"] = engine.normalize_catalog(engine.convert_catalog(catalog))
            self._commit(state)

    def reset_catalog(self):
        with self._lock:
            state = self._copy()
            state["catalog"] = engine.normalize_catalog(self.default_catalog)
            self._commit(state)
