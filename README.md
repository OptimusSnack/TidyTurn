# TidyTurn

**A weekend chore planner for two people sharing a home.**

I built TidyTurn when my girlfriend and I moved in together for the first time. We wanted to stay on top of chores, split the work fairly, and still have most of the weekend left to enjoy our new place together.

One thing I wanted us to share was the work of *remembering* what needed doing. It’s easy to see when the trash is full. It’s harder to remember when you last washed the bath mats, whose turn it is to clean the bathroom, or which of those jobs can wait until next weekend. I didn’t want either of us to become the person who had to keep track of all that for both of us.

So I made a little app that gives us each a list for the weekend, shows roughly how long it’ll take, and tells us when we’re done.

![Sample weekend plan showing Alex and Sam’s chores, progress, and time remaining](docs/weekend.png)

## Two people, one shared list

TidyTurn currently supports **exactly two people**. What goes on the list is up to you.

- **For couples**, that might mean planning the whole weekend cleanup together, from changing the sheets to scrubbing the shower. You can agree on what needs to happen every week and what you’ll only tackle if you have time.
- **For roommates**, you might keep it to shared spaces like the kitchen, bathroom, and living room. Leave bedrooms and personal laundry off the list, and add a note about what “clean the kitchen” includes so you’re both working from the same expectations.

You can see both lists side by side or [focus on your own](docs/phone.png). Each person gets a name, color, and illustrated icon.

## How TidyTurn splits the work

Two chores each sounds fair until one person gets the bathroom and the floors while the other takes out the trash and wipes a mirror. TidyTurn uses **estimated minutes** to balance the workload and rotates recurring chores so you take turns.

You set the routine once in the **Chore catalog**. The bathroom might need cleaning every weekend, the bath mats every few weeks, and the fridge once a month. TidyTurn works out what’s due and who’s up next. You can adjust the estimates as you learn how long things actually take in your home.

If friends are coming over on Saturday, you can add a one-time chore like setting up the guest room. Pick who’s doing it and the rest of the plan stays put.

Only must-do chores and carryovers count toward the progress bar. Once those are checked off, you’re **All done**. The optional stuff can wait.

[See the full scheduling rules](docs/SCHEDULING.md) · [Read the design notes](docs/DESIGN.md)

## Try it locally

You’ll need Python 3.9 or newer. The local version runs on one computer without an account or extra packages.

```sh
git clone https://github.com/OptimusSnack/TidyTurn.git
cd TidyTurn
python3 -m tidyturn.server --no-browser --port 8765 --data-dir data
```

Open [TidyTurn](http://127.0.0.1:8765/) and start in **Settings**. Add your names, choose your icons and colors, and set a weekend time target per person. Then open **Chore catalog** together and trim the starter list to fit your home.

Click a chore to check it off or undo it. Use the arrow beside it to see instructions. Checkmarks save immediately. Catalog edits take effect when you choose **Save changes**.

Press Ctrl+C in the terminal to stop the server. On macOS, you can also use `./start.sh` and `./start.sh stop`. Git ignores the household save file at `data/tidyturn-state.json`.

To share one schedule across two phones, you’ll need a [hosted setup](docs/HOSTING.md). The local server only accepts connections from the computer running it.

## Development

Run `python3 -m unittest discover -s tests` from the project folder. The suite uses temporary data. Run `node --check web/app.js` to check the client syntax.

The optional browser tests in `node tests/browser.cjs` use Playwright with Chromium, start a temporary local server, and remove the test save on exit. Set `CHROME_CHANNEL=chrome` to use installed Chrome. Set `AXE_PATH` to a local axe-core script to include accessibility checks.
