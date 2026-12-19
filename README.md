# TidyTurn

TidyTurn splits weekend cleaning between two people. It runs locally with Python 3.9 or newer. The browser loads the app, artwork and fonts from the same computer.

## Run locally

From the `tidyturn` folder, run `./start.sh` and open [TidyTurn](http://127.0.0.1:8765/). Run `./start.sh stop` to stop it. After a Python update, stop and start the server again. The household's saved state lives in `data/tidyturn-state.json`.

## Plan a weekend

- Select **Both** or a name. The browser remembers the choice. The arrows move between weekends without changing the schedule.
- Click a chore to check it off or undo it. Expand the arrow beside it for instructions. The count and remaining time cover all must-do chores and carryovers, even when a filter hides them. Optional chores are extra.
- **Add chore** on the weekend page saves immediately on submission. A one-time chore defaults to the displayed Saturday. Pick the person responsible. It never repeats or carries over.
- **Chore catalog** lets you search, sort, edit, pause and remove chores. Save changes to apply the batch. Restoring the starter list and confirming a JSON replacement each replace the whole catalog immediately, including one-time entries.
- **Settings** changes each person’s name, color, and illustrated icon, along with the target range per person. The theme follows your system settings, including reduced motion.

See [scheduling rules](docs/SCHEDULING.md) and [design notes](docs/DESIGN.md).

## Verification

Run `python3 -m unittest discover -s tests` from this folder. The suite uses temporary data. Run `node --check web/app.js` to check the client syntax.

The optional browser tests in `node tests/browser.cjs` use Playwright with Chromium, start a temporary local server, and remove the test save on exit. Set `CHROME_CHANNEL=chrome` to use installed Chrome. Set `AXE_PATH` to a local axe-core script to include accessibility checks.

See [phone access](docs/HOSTING.md) for the optional hosted setup.
