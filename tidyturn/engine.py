"""TidyTurn scheduling engine.

Pure functions and one small class. No network, no files, no clock.
The same catalog and member list always produce the same assignments.
"""
import datetime as dt

MUST = "must"
OPTIONAL = "optional"
PRIORITIES = (MUST, OPTIONAL)
FREQUENCIES = ("weekly", "every_n_weeks", "monthly", "once")
MAX_DETAILS = 600        # longest set of instructions a chore may carry

# First Saturday the engine knows about. Every weekend is counted from here.
ANCHOR = dt.date(2024, 1, 6)


class CatalogError(ValueError):
    """The catalog or settings are not usable. The message says what is wrong."""


def to_saturday(day):
    """Return the Saturday of the weekend a date belongs to.

    Saturday and Sunday map to their own weekend. Monday to Friday map to the
    coming Saturday.
    """
    weekday = day.weekday()  # Monday is 0, Saturday is 5, Sunday is 6
    if weekday == 6:
        return day - dt.timedelta(days=1)
    return day + dt.timedelta(days=5 - weekday)


def week_index(saturday):
    """Number of whole weekends between the anchor and a Saturday."""
    return (saturday - ANCHOR).days // 7


def parse_date(text):
    try:
        return dt.date.fromisoformat(text)
    except (TypeError, ValueError):
        raise CatalogError("Date must be written as YYYY-MM-DD.")


def _int(value, field, low, high):
    if isinstance(value, bool) or not isinstance(value, int) or not low <= value <= high:
        raise CatalogError("%s must be a whole number from %d to %d." % (field, low, high))
    return value


def _text(value, field, limit):
    if not isinstance(value, str):
        raise CatalogError("%s must be text." % field)
    value = value.strip()
    if not value or len(value) > limit:
        raise CatalogError("%s must be 1 to %d characters." % (field, limit))
    return value


def _allowed(value, field, allowed):
    if value not in allowed:
        raise CatalogError("%s must be one of: %s." % (field, ", ".join(allowed)))
    return value


def normalize_task(raw):
    """Check one catalog task and return a clean copy."""
    if not isinstance(raw, dict):
        raise CatalogError("Each task must be an object.")
    task_id = _text(raw.get("id"), "Task id", 60)
    if not all(c.isalnum() or c in "-_" for c in task_id):
        raise CatalogError("Task id may use only letters, digits, '-' and '_'.")
    name = _text(raw.get("name"), "Task name", 80)
    area = _text(raw.get("area", "Around the home"), "Area", 40)
    minutes = _int(raw.get("minutes"), "Minutes", 1, 480)
    priority = _allowed(raw.get("priority", MUST), "Priority", PRIORITIES)
    freq = raw.get("frequency")
    if not isinstance(freq, dict):
        raise CatalogError("Frequency must be an object for task '%s'." % name)
    kind = _allowed(freq.get("type"), "Frequency type", FREQUENCIES)
    enabled = raw.get("enabled", True)
    if not isinstance(enabled, bool):
        raise CatalogError("Enabled must be true or false for task '%s'." % name)
    clean = {"id": task_id, "name": name, "area": area, "minutes": minutes,
             "priority": priority, "enabled": enabled, "frequency": {"type": kind}}
    # Instructions are optional. An absent or blank value is left out entirely,
    # so old saved lists without instructions stay exactly as they were.
    details = raw.get("details")
    if details is not None and not (isinstance(details, str) and not details.strip()):
        clean["details"] = _text(details, "Instructions", MAX_DETAILS)
    if kind == "every_n_weeks":
        weeks = _int(freq.get("weeks"), "Weeks between repeats", 2, 52)
        phase = _int(freq.get("phase", 0), "Phase", 0, weeks - 1)
        clean["frequency"].update({"weeks": weeks, "phase": phase})
    elif kind == "once":
        day = parse_date(freq.get("date"))
        if day < ANCHOR or day.weekday() != 5:
            raise CatalogError("Choose a Saturday on or after %s." % ANCHOR.isoformat())
        clean["frequency"].update(date=day.isoformat(), owner=_int(freq.get("owner"), "Owner", 0, 1))
    return clean


def normalize_catalog(catalog):
    if not isinstance(catalog, list):
        raise CatalogError("Catalog must be a list of tasks.")
    if len(catalog) > 500:
        raise CatalogError("Catalog may hold at most 500 tasks.")
    clean = [normalize_task(raw) for raw in catalog]
    ids = [task["id"] for task in clean]
    if len(set(ids)) != len(ids):
        raise CatalogError("Two tasks share the same id.")
    return clean


def convert_catalog(raw):
    """Accept the app's own task list or the research catalog format.

    The research format wraps tasks in an object and names the fields
    estimatedMinutes, must-do, intervalWeeks, phaseOffsetWeeks and active.
    """
    if isinstance(raw, dict) and isinstance(raw.get("tasks"), list):
        raw = raw["tasks"]
    if not isinstance(raw, list) or not any(
            isinstance(t, dict) and ("estimatedMinutes" in t or "intervalWeeks" in t) for t in raw):
        return raw
    converted = []
    for task in raw:
        if not isinstance(task, dict):
            return raw
        weeks = task.get("intervalWeeks", 1)
        priority = task.get("priority")
        converted.append({
            "id": task.get("id", ""), "name": task.get("name", ""), "area": task.get("area", "Around the home"),
            "minutes": task.get("estimatedMinutes"), "priority": {"must-do": MUST, "optional": OPTIONAL}.get(priority, priority),
            "enabled": task.get("active", True),
            "frequency": {"type": "weekly"} if weeks == 1 else
            {"type": "every_n_weeks", "weeks": weeks, "phase": task.get("phaseOffsetWeeks", 0)},
        })
    return converted


def upgrade_legacy_names(catalog, starters):
    """Give the starter chores their short titles and full instructions.

    A saved chore is changed only when all three hold: its id is one of the
    starter ids, its name is exactly the starter's old long name, and it has
    no instructions. Anything the household edited is left untouched. The old
    long name becomes the chore's instructions, so no wording is lost.
    Returns (catalog, number_of_chores_changed).
    """
    if not isinstance(catalog, list):
        return catalog, 0
    by_id = {t["id"]: t for t in starters if isinstance(t, dict) and "id" in t}
    changed = 0
    out = []
    for raw in catalog:
        task = dict(raw) if isinstance(raw, dict) else raw
        starter = by_id.get(task.get("id")) if isinstance(task, dict) else None
        legacy = (starter or {}).get("details")
        if (starter and legacy and task.get("name") == legacy
                and task.get("name") != starter.get("name")
                and not task.get("details")):
            task["name"] = starter["name"]
            task["details"] = legacy
            changed += 1
        out.append(task)
    return out, changed


def normalize_members(members):
    if not isinstance(members, list) or len(members) != 2:
        raise CatalogError("There must be exactly two members.")
    clean = [_text(m, "Member name", 30) for m in members]
    if clean[0].casefold() == clean[1].casefold():
        raise CatalogError("The two members need different names.")
    return clean


def normalize_budget(budget):
    if not isinstance(budget, dict):
        raise CatalogError("Budget must be an object.")
    low = _int(budget.get("min", 60), "Budget minimum", 5, 1000)
    high = _int(budget.get("max", 120), "Budget maximum", 5, 1000)
    if high < low:
        raise CatalogError("Budget maximum cannot be smaller than the minimum.")
    return {"min": low, "max": high}


def _saturdays_of_month(year, month):
    day = dt.date(year, month, 1)
    day += dt.timedelta(days=(5 - day.weekday()) % 7)
    while day.month == month:
        yield day
        day += dt.timedelta(days=7)


class Schedule:
    """Assigns due chores to two people, weekend by weekend, from the anchor."""

    def __init__(self, catalog, members):
        self.tasks = []
        self.once = {}
        for task in normalize_catalog(catalog):
            if not task["enabled"]:
                continue
            freq = task["frequency"]
            if freq["type"] == "once":
                self.once.setdefault(freq["date"], []).append(task)
            else:
                self.tasks.append(task)
        self.members = normalize_members(members)
        self._cache = {}

    def _due_direct(self, task, index):
        kind = task["frequency"]["type"]
        if kind == "weekly":
            return True
        if kind == "every_n_weeks":
            freq = task["frequency"]
            return (index - freq["phase"]) % freq["weeks"] == 0
        return False  # monthly chores are placed per month

    def _compute_month(self, year, month, last_owner):
        saturdays = list(_saturdays_of_month(year, month))
        due = {sat: [t for t in self.tasks if self._due_direct(t, week_index(sat))]
               for sat in saturdays}
        # Deep cleans: place each monthly chore on the quietest weekend left.
        monthly = [t for t in self.tasks if t["frequency"]["type"] == "monthly"]
        monthly.sort(key=lambda t: (t["priority"] != MUST, -t["minutes"], t["id"]))
        for task in monthly:
            best = min(saturdays, key=lambda sat: (
                sum(t["minutes"] for t in due[sat] if t["priority"] == MUST),
                sum(t["minutes"] for t in due[sat]),
                sat))
            due[best].append(task)
        for sat in saturdays:
            self._cache[sat] = self._assign(sat, due[sat], last_owner)

    @staticmethod
    def _sort_key(task):
        return (task["priority"] != MUST, -task["minutes"], task["id"])

    def _assign(self, saturday, due, last_owner):
        # Step 1: every chore goes to the person who did not do it last time.
        # A chore nobody has done yet goes to the person with less work.
        owned = [[], []]
        load = [0, 0]
        for task in sorted(due, key=self._sort_key):
            last = last_owner.get(task["id"])
            lighter = 0 if load[0] <= load[1] else 1
            owner = 1 - last if last is not None else lighter
            last_owner[task["id"]] = owner
            owned[owner].append(task)
            load[owner] += task["minutes"]
        # Step 2: if one person would have more than one longest chore's worth
        # of extra time, the chore that best evens things out stays with the
        # same person once. Nothing is ever dropped.
        limit = max((t["minutes"] for t in self.tasks), default=0)
        while abs(load[0] - load[1]) > limit:
            heavy = 0 if load[0] > load[1] else 1
            gap = load[heavy] - load[1 - heavy]
            moves = [t for t in owned[heavy] if 2 * t["minutes"] <= gap]
            if not moves:
                break
            best = min(moves, key=lambda t: (abs(gap - 2 * t["minutes"]), -t["minutes"], t["id"]))
            owned[heavy].remove(best)
            owned[1 - heavy].append(best)
            load[heavy] -= best["minutes"]
            load[1 - heavy] += best["minutes"]
            last_owner[best["id"]] = 1 - heavy
        # Add one-offs after balancing so adding one never changes the rotation
        # or moves a recurring chore to a different weekend.
        for task in self.once.get(saturday.isoformat(), []):
            index = task["frequency"]["owner"]
            owned[index].append(task)
            load[index] += task["minutes"]
        people = []
        for index, name in enumerate(self.members):
            must = sum(t["minutes"] for t in owned[index] if t["priority"] == MUST)
            people.append({"name": name, "tasks": owned[index], "must_minutes": must,
                           "optional_minutes": load[index] - must, "total_minutes": load[index]})
        return {"saturday": saturday, "people": people}

    def weekend(self, day):
        """Assignments for the weekend that contains `day` (a date)."""
        saturday = to_saturday(day)
        if saturday < ANCHOR:
            raise CatalogError("Weekends before %s are not supported." % ANCHOR.isoformat())
        if saturday not in self._cache:
            first = dt.date(ANCHOR.year, ANCHOR.month, 1)
            last_owner = {}
            year, month = first.year, first.month
            while (year, month) <= (saturday.year, saturday.month):
                self._compute_month(year, month, last_owner)
                year, month = (year + 1, 1) if month == 12 else (year, month + 1)
        return self._cache[saturday]

    def range(self, start_day, end_day):
        """Assignments for every weekend from `start_day` up to `end_day`."""
        saturday, last = to_saturday(start_day), to_saturday(end_day)
        out = []
        while saturday <= last:
            out.append(self.weekend(saturday))
            saturday += dt.timedelta(days=7)
        return out


def status_for(person, budget):
    """How a person's weekend sits against the time target."""
    must, total = person["must_minutes"], person["total_minutes"]
    if must > budget["max"]:
        return "over"        # essential work exceeds the target: shown, never dropped
    if total > budget["max"]:
        return "tight"       # essentials fit, optional work would push past the target
    if must < budget["min"]:
        return "light"
    return "ok"
