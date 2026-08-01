# Habit Tracker

A clean, lightweight habit and schedule tracker that runs as a desktop app on Ubuntu (and any Linux with Python 3). No accounts, no internet, no external dependencies — your data stays in a single JSON file on your machine.

![App screenshot](screenshot.png)

## Features

- **Habits** — add any habit and check it off each day.
- **Per-day schedule** — every schedule item is assigned to the weekdays it belongs to (e.g. Gym on Mon·Wed·Fri, long run on Sat). A day switcher lets you view and plan any day of the week; each day only shows what's actually planned for it. Items are sorted by time automatically and are checkable just like habits, so your schedule *is* your tracker.
- **Today's completion %** — how much of today's habits + schedule you've finished, with a live progress bar.
- **Discipline %** — your completion rate over the **last 30 days** across everything you track. Only days an item was actually scheduled count, and new items are only counted from the day you added them — so a Saturday-only item doesn't hurt your score on a Monday.
- **Streaks** — each item shows a 🔥 streak of consecutive completed days. Days an item wasn't scheduled don't break its streak — a Mon·Wed·Fri item keeps its streak over the weekend.
- **Clean UI** — light theme, strikethrough on completed items, one-click delete, keyboard-friendly (press Enter to add).

## Installation (Ubuntu)

```bash
git clone https://github.com/<your-username>/habit-tracker.git
cd habit-tracker
./install.sh
```

The installer:
1. Installs `python3-tk` if it's missing (the only requirement, and it's usually preinstalled).
2. Adds **Habit Tracker** to your app launcher — open it like any other app.

### Run without installing

```bash
python3 habit_tracker.py
```

## How to use

1. **Add habits** — type in the box under *Habits* (e.g. "Read 20 pages") and press **Enter** or click **Add**.
2. **Build your schedule** — under *Schedule*, enter a time like `06:30`, a name like "Wake up", and tap the **Mon–Sun chips** to pick which days it repeats on (the day you're viewing is pre-selected; there are *Every day* and *Weekdays* shortcuts). Press **Add**. Use the day switcher at the top of the section to plan a different day — e.g. click **Sat** to set up your Saturday.
   This is the core workflow: enter each day's real schedule once, and the app shows you the right plan every day.
3. **Check things off** — click the checkbox next to an item when you complete it. Completed items get a strikethrough, and your percentages update instantly.
4. **Watch your numbers**
   - *Today's completion* resets every day — aim for 100%.
   - *Discipline* is the long game: it measures how consistently you've completed everything over the last 30 days. It moves slowly, which is the point.
5. **Plan ahead** — switch to any weekday to see or edit its plan. You can only *check off* items on the day itself; other days are shown in planning mode.
6. **Delete an item** — hover the ✕ at the right of a row and click it. You'll be asked to confirm (this also deletes its history).

Checkmarks reset automatically at midnight — history is kept per day, so yesterday's completions still count toward your discipline score and streaks.

## Where is my data?

Everything lives in one human-readable file:

```
~/.local/share/habit-tracker/data.json
```

Back it up, sync it, or edit it by hand — it's yours.

## Uninstall

```bash
rm ~/.local/share/applications/habit-tracker.desktop   # remove launcher
rm -r ~/.local/share/habit-tracker                     # remove your data (optional)
```

Then delete the cloned folder.

## Tech

- Python 3 + Tkinter (standard library only)
- Single-file app (`habit_tracker.py`), JSON storage, atomic saves
- Tested data layer (`test_store.py`) — run `python3 test_store.py`

## License

MIT — see [LICENSE](LICENSE).
