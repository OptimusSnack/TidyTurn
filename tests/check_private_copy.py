"""Compatibility check on a private, throwaway copy of the household's real save file.

Run from the tidyturn-v2 folder:

    python3 tests/check_private_copy.py [path-to-real-save-file]

The real file is read once, only to copy it. The copy lives in a temporary
folder for a few seconds and is deleted at the end. It is never served and
nothing from it is printed: the summary holds counts only, no names and no
chores. The default path is the live save file; do not edit it by hand.
"""
import datetime as dt
import hashlib
import json
import os
import shutil
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from tidyturn import engine  # noqa: E402
from tidyturn.storage import Store  # noqa: E402

LIVE = os.path.join(os.path.dirname(ROOT), "tidyturn", "data", "tidyturn-state.json")
WEEKENDS = [dt.date(2026, 11, 28) + dt.timedelta(days=7 * i) for i in range(5)]


def main(source=LIVE):
    with open(source, "rb") as handle:
        raw = handle.read()
    live_digest = hashlib.sha256(raw).hexdigest()
    with open(os.path.join(ROOT, "tidyturn", "default_catalog.json"), encoding="utf-8") as handle:
        starters = json.load(handle)
    original = json.loads(raw.decode("utf-8"))
    starter_ids = {t["id"] for t in starters}

    folder = tempfile.mkdtemp(prefix="tidyturn-private-")
    result = {"source": "private copy of the live save file (counts only)"}
    try:
        path = os.path.join(folder, "tidyturn-state.json")
        with open(path, "wb") as handle:
            handle.write(raw)
        before = hashlib.sha256(open(path, "rb").read()).hexdigest()
        store = Store(path, starters)
        catalog = store.settings()["catalog"]
        upgraded = engine.upgrade_legacy_names(original["catalog"], starters)[0]
        changed = [a for a, b in zip(original["catalog"], upgraded) if a != b]
        exact = [a for a in changed if a["id"] in starter_ids and not a.get("details")]
        result.update({
            "chores_in_save": len(catalog),
            "chores_given_short_title_and_instructions": len(changed),
            "of_those_exact_starter_matches": len(exact),
            "chores_left_exactly_as_saved": len(catalog) - len(changed),
            "instructions_after_upgrade": sum(1 for t in catalog if t.get("details")),
            "nothing_else_changed_in_those_chores": all(
                {k: v for k, v in b.items() if k not in ("name", "details")} ==
                {k: v for k, v in a.items() if k not in ("name", "details")} for a, b in zip(original["catalog"], upgraded) if a != b),
            "names_untouched": store.settings()["members"] == original["members"],
            "budget_untouched": store.settings()["budget"] == original["budget"],
        })
        views = [store.weekend(day) for day in WEEKENDS]
        result["five_weekends_browsing"] = {
            "carried_over_items": sum(len(p["carried"]) for w in views for p in w["people"]),
            "missed_marks": sum(1 for w in views for p in w["people"] for t in p["must"] if t["missed_last_time"]),
            "ticks_before": sum(len(v) for v in original.get("completion", {}).values()),
            "ticks_after": sum(len(v) for v in store._state["completion"].values()),
            "save_file_byte_identical_after_browsing": hashlib.sha256(open(path, "rb").read()).hexdigest() == before,
            "legacy_seen_list_still_there": store._state["seen"] == original.get("seen"),
        }
        first = views[0]["people"][0]["must"][0]["id"]
        store.toggle(WEEKENDS[0], first, True)
        with open(path, encoding="utf-8") as handle:
            saved = json.load(handle)
        result["one_tick_on_the_copy"] = {
            "tick_saved": saved["completion"].get(WEEKENDS[0].isoformat(), {}).get(first) is True,
            "instructions_saved_with_it": sum(1 for t in saved["catalog"] if t.get("details")),
            "chores_saved": len(saved["catalog"]),
        }
    finally:
        shutil.rmtree(folder, ignore_errors=True)
        result["private_copy_deleted"] = not os.path.exists(folder)
    result["real_file_not_changed_by_this_check"] = hashlib.sha256(open(source, "rb").read()).hexdigest() == live_digest
    ok = (result["chores_given_short_title_and_instructions"] == result["of_those_exact_starter_matches"]
          and result["nothing_else_changed_in_those_chores"] and result["names_untouched"] and result["budget_untouched"]
          and result["five_weekends_browsing"]["save_file_byte_identical_after_browsing"]
          and result["five_weekends_browsing"]["ticks_after"] == result["five_weekends_browsing"]["ticks_before"]
          and all(result["one_tick_on_the_copy"].values()) and result["private_copy_deleted"]
          and result["real_file_not_changed_by_this_check"])
    result["passed"] = ok
    print(json.dumps(result, indent=2))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:]))
