# How TidyTurn decides who does what

This page records the rules as built and the choices that are still open. "Open" means the builder chose a default and the household has not confirmed it.

## Weekend

- A weekend runs from Saturday to Sunday. Monday to Friday belong to the coming weekend. Sunday belongs to the weekend that started the day before.
- Every weekend is counted from a fixed first Saturday, 6 January 2024. Weekends before that are refused.
- A chore can be due once on a selected weekend, every weekend, every N weeks, or once a calendar month.

## Catalog

Each chore has an id, a name, an area, minutes, a priority (must-do or optional) and a frequency. Chores can be switched off with `enabled: false` in the text list.

- **One-time** chores use a Saturday date and person index in the frequency object, for example `{"type":"once","date":"2026-12-19","owner":0}`. Person 0 is the first name in Settings. One-time chores count towards progress and the time target according to priority. They are added after recurring work is balanced and never carry over. They stay in the catalog for editing and past weekends.
- **Every weekend** chores are due each weekend.
- **Every N weeks:** due when the weekend count, minus the phase, divides by N. The phase (0 to N−1) spreads chores so that they do not all land on one weekend.
- **Once a calendar month:** the chore goes on the weekend of that month with the least must-do work so far. Ties go to the earliest weekend. Monthly chores are placed longest first, so they spread over several weekends.

The starter list uses only the first two kinds. Its monthly chores repeat every 4 weeks, quarterly every 12 and twice-yearly every 24.

## Who does a recurring chore

1. Chores due on a weekend are handled must-do first, then longest first.
2. Each chore goes to the person who did not do it the time before. A chore nobody has done yet goes to the person with less work at that moment.
3. Rule 2 is applied to every weekend from the first Saturday up to the one on screen, in order, so the answer is the same every time.
4. If the two people's total time would then differ by more than the longest chore in the list, the chore on the busier person's list that comes closest to half the difference moves to the other person. This repeats until the difference is within that limit. Each move means one chore stays with the same person once.

Result over two years with the starter list and the names "Alex" and "Sam": must-do time stays between 60 and 100 minutes each weekend, total time between 80 and 110, and the two-year totals differ by 0.3%.

## Time target

The target is 60 to 120 minutes of must-do chores per person per weekend, and can be changed in Settings.

- Nothing is ever dropped. A person above 120 minutes of must-do chores is marked "Over the time target" and a notice names them.
- Optional chores are listed apart. Skipping one has no effect on later weekends.

## Missed chores

- **Optional, any kind:** forgotten. It never becomes a must-do or a backlog.
- **Due again this weekend** (almost always an every-weekend chore): it is not copied. It shows "Missed last weekend". It may change person under the normal rules.
- **Not due again this weekend** (a rare must-do chore): it stays with the same person and is listed under "Still waiting from before" for up to two more weekends, once, counting from its first missed weekend. After that it drops off. "Let it go" removes it for the rest of those two weekends.
- A chore only counts as missed on a weekend when its owner ticked at least one of their own chores that weekend. Looking at other weekends, or at a weekend where nobody ticked anything, never creates a missed chore. Unticking the last tick on a weekend takes the misses away again.
- A rare chore keeps its first missed weekend and its two-week limit, even when nobody used the app on the weekend in between.
- Opening a weekend never writes to the save file. The old list of "opened weekends" in the save file is left in place and no longer used.
- Carried chores, ticked or not, are counted in the must-do time and in the overload notice, like scheduled chores. The minutes left and the progress bar count a carried chore once, and the minutes left drop when it is ticked. A ticked carry-over stays on screen as ticked so it can be unticked.

## Saving

- One file, `data/tidyturn-state.json`, holds the names, the time target, the catalog, ticked chores, dismissed chores and an old, unused list of weekends. Chores may also carry short instructions.
- Assignments are not saved. They are worked out again from the catalog and the names each time, so the same catalog always gives the same lists.
- The file is written whole each time. If the file is damaged, the app stops and says so. It does not overwrite it.

## Choices still open

| Question | Default used | What would change it |
|---|---|---|
| What names should appear? | "Person 1" and "Person 2" | Settings |
| Which days are the weekend? | Saturday and Sunday | A code change |
| How should a missed must-do chore carry forward? | See "Missed chores" above | A code change |
| Should the lists stay fixed once a weekend is first opened? | No. A catalog edit can change who has a chore on a weekend that was already opened. Ticks stay with the chore. | A code change (save each weekend's list when it is first opened) |
| Do separate devices need to share one list? | No. The lists live on this computer. Phones and other computers do not see each other's ticks. | A later feature |

## Differences from the researcher's reference

The researcher (LEX) delivered a starter catalog and a reference implementation with its own checks, in a separate specification. Both pass their own checks. Where they differ:

| Point | TidyTurn as built | Researcher's reference |
|---|---|---|
| First weekend | 6 January 2024 | 19 December 2026, with no chores before it |
| Catalog format | Accepts both formats. The researcher's is the starter list. | One format |
| Rotation | Same idea, worked out fresh each time | Uses the history of who finished each chore |
| Weekend balance | Difference at most the longest chore (30 minutes on the starter list) | 15 minutes at most in its 26-week run |
| Missed weekly must-do chore | May change person | Stays with the same person once |
| Missed rare must-do chore | Follows the person for two weekends, then drops | Same, then it is held on a list of escalated chores |
| Catalog edit during a weekend | Can change that weekend's lists | The open weekend does not change |
| Chores finished late | No waiting period before the chore is due again | Waits half its interval |
