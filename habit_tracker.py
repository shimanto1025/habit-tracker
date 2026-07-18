import json
import os
import datetime as dt

# ----------------------------------------------------------------------------
# Data layer (no GUI imports here, so it stays unit-testable)
# ----------------------------------------------------------------------------

DATA_DIR = os.path.join(
    os.environ.get("XDG_DATA_HOME", os.path.expanduser("~/.local/share")),
    "habit-tracker",
)
DATA_FILE = os.path.join(DATA_DIR, "data.json")
DISCIPLINE_WINDOW_DAYS = 30  # discipline % is measured over the last 30 days

DAY_NAMES = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
ALL_DAYS = list(range(7))


def today_str(date=None):
    return (date or dt.date.today()).isoformat()


class Store:
    """Owns all habits, schedule items, and their completion history."""

    def __init__(self, path=DATA_FILE):
        self.path = path
        self.data = {"habits": [], "schedule": [], "next_id": 1}
        self.load()

    # -- persistence ---------------------------------------------------------
    def load(self):
        try:
            with open(self.path, "r", encoding="utf-8") as f:
                loaded = json.load(f)
            if isinstance(loaded, dict):
                self.data.update(loaded)
        except (FileNotFoundError, json.JSONDecodeError):
            pass

    def save(self):
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        tmp = self.path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(self.data, f, indent=2)
        os.replace(tmp, self.path)

    # -- items ---------------------------------------------------------------
    def _items(self, kind):
        return self.data[kind]

    def add(self, kind, name, time="", days=None):
        """days: list of weekday numbers (Mon=0 … Sun=6). None = every day."""
        name = name.strip()
        if not name:
            return None
        if days is not None:
            days = sorted({d for d in days if 0 <= d <= 6})
            if not days:
                return None
        item = {
            "id": self.data["next_id"],
            "name": name,
            "time": time.strip(),
            "days": days if days is not None else ALL_DAYS[:],
            "created": today_str(),
            "done": [],  # list of ISO dates on which it was completed
        }
        self.data["next_id"] += 1
        self._items(kind).append(item)
        if kind == "schedule":
            self._items(kind).sort(key=lambda i: i.get("time") or "99:99")
        self.save()
        return item

    def remove(self, kind, item_id):
        self.data[kind] = [i for i in self._items(kind) if i["id"] != item_id]
        self.save()

    def toggle(self, kind, item_id, date=None):
        d = today_str(date)
        for item in self._items(kind):
            if item["id"] == item_id:
                if d in item["done"]:
                    item["done"].remove(d)
                else:
                    item["done"].append(d)
                self.save()
                return d in item["done"]
        return False

    def is_done(self, item, date=None):
        return today_str(date) in item["done"]

    def is_scheduled(self, item, date=None):
        """Is this item planned for the given date's weekday?
        Items saved before day support (no "days" key) apply every day."""
        days = item.get("days")
        if not days:
            return True
        return (date or dt.date.today()).weekday() in days

    # -- stats ---------------------------------------------------------------
    def all_items(self):
        return self._items("habits") + self._items("schedule")

    def items_for(self, date=None):
        return [i for i in self.all_items() if self.is_scheduled(i, date)]

    def today_percent(self, date=None):
        items = self.items_for(date)
        if not items:
            return 0.0
        done = sum(1 for i in items if self.is_done(i, date))
        return 100.0 * done / len(items)

    def discipline_percent(self, date=None):
        """Completion rate over the last 30 days, across every item.

        Only days on which an item was actually scheduled count as possible,
        and items only count from their creation date (so a habit added
        yesterday isn't punished for the previous 29 days).
        """
        end = date or dt.date.today()
        start = end - dt.timedelta(days=DISCIPLINE_WINDOW_DAYS - 1)
        possible = 0
        completed = 0
        for item in self.all_items():
            created = dt.date.fromisoformat(item.get("created", today_str(end)))
            first = max(start, created)
            if first > end:
                continue
            done_dates = set(item["done"])
            d = first
            while d <= end:
                if self.is_scheduled(item, d):
                    possible += 1
                    if d.isoformat() in done_dates:
                        completed += 1
                d += dt.timedelta(days=1)
        if possible == 0:
            return 0.0
        return 100.0 * completed / possible

    def streak(self, item, date=None):
        """Consecutive *scheduled* days completed, ending today (or the most
        recent scheduled day if today isn't checked yet). Days on which the
        item wasn't scheduled don't break the streak — they're skipped."""
        d = date or dt.date.today()
        done = set(item["done"])
        created = dt.date.fromisoformat(item.get("created", d.isoformat()))
        # today may legitimately be unfinished; start from the last relevant day
        if self.is_scheduled(item, d) and d.isoformat() not in done:
            d -= dt.timedelta(days=1)
        count = 0
        while d >= created:
            if self.is_scheduled(item, d):
                if d.isoformat() in done:
                    count += 1
                else:
                    break
            d -= dt.timedelta(days=1)
        return count


# ----------------------------------------------------------------------------
# GUI
# ----------------------------------------------------------------------------

PALETTE = {
    "bg": "#f6f7f9",
    "card": "#ffffff",
    "ink": "#1f2430",
    "muted": "#6b7280",
    "accent": "#2f855a",       # calm green — the color of a kept promise
    "accent_dark": "#276749",
    "accent_soft": "#e6f4ec",
    "danger": "#b91c1c",
    "line": "#e5e7eb",
    "bar_bg": "#e5e7eb",
}


def run_app():
    import tkinter as tk
    from tkinter import font as tkfont
    from tkinter import messagebox

    store = Store()
    view_day = [dt.date.today().weekday()]  # which weekday the schedule shows

    root = tk.Tk()
    root.title("Habit Tracker")
    root.geometry("780x680")
    root.minsize(640, 540)
    root.configure(bg=PALETTE["bg"])

    base_family = "DejaVu Sans"
    f_title = tkfont.Font(family=base_family, size=18, weight="bold")
    f_stat = tkfont.Font(family=base_family, size=22, weight="bold")
    f_label = tkfont.Font(family=base_family, size=9)
    f_section = tkfont.Font(family=base_family, size=11, weight="bold")
    f_item = tkfont.Font(family=base_family, size=11)
    f_item_done = tkfont.Font(family=base_family, size=11, overstrike=1)
    f_small = tkfont.Font(family=base_family, size=9)
    f_chip = tkfont.Font(family=base_family, size=8, weight="bold")

    # ---- header ------------------------------------------------------------
    header = tk.Frame(root, bg=PALETTE["bg"])
    header.pack(fill="x", padx=20, pady=(18, 8))

    tk.Label(header, text="Habit Tracker", font=f_title,
             bg=PALETTE["bg"], fg=PALETTE["ink"]).pack(side="left")
    tk.Label(header, text=dt.date.today().strftime("%A, %d %B %Y"),
             font=f_small, bg=PALETTE["bg"], fg=PALETTE["muted"]
             ).pack(side="right", pady=6)

    # ---- stat cards --------------------------------------------------------
    stats = tk.Frame(root, bg=PALETTE["bg"])
    stats.pack(fill="x", padx=20, pady=(0, 10))
    stats.columnconfigure((0, 1), weight=1, uniform="stat")

    def make_stat_card(parent, col, title):
        card = tk.Frame(parent, bg=PALETTE["card"], highlightthickness=1,
                        highlightbackground=PALETTE["line"])
        card.grid(row=0, column=col, sticky="nsew",
                  padx=(0, 10) if col == 0 else (10, 0))
        tk.Label(card, text=title, font=f_label, bg=PALETTE["card"],
                 fg=PALETTE["muted"]).pack(anchor="w", padx=14, pady=(12, 0))
        value = tk.Label(card, text="0%", font=f_stat, bg=PALETTE["card"],
                         fg=PALETTE["ink"])
        value.pack(anchor="w", padx=14)
        bar = tk.Canvas(card, height=6, bg=PALETTE["bar_bg"],
                        highlightthickness=0)
        bar.pack(fill="x", padx=14, pady=(6, 14))
        return value, bar

    today_value, today_bar = make_stat_card(stats, 0, "TODAY'S COMPLETION")
    disc_value, disc_bar = make_stat_card(stats, 1, "DISCIPLINE · LAST 30 DAYS")

    def draw_bar(bar, percent):
        bar.delete("all")
        bar.update_idletasks()
        w = max(bar.winfo_width(), 1)
        bar.create_rectangle(0, 0, w * percent / 100.0, 8,
                             fill=PALETTE["accent"], width=0)

    # ---- scrollable body ---------------------------------------------------
    body_wrap = tk.Frame(root, bg=PALETTE["bg"])
    body_wrap.pack(fill="both", expand=True, padx=20)

    canvas = tk.Canvas(body_wrap, bg=PALETTE["bg"], highlightthickness=0)
    scrollbar = tk.Scrollbar(body_wrap, orient="vertical", command=canvas.yview)
    body = tk.Frame(canvas, bg=PALETTE["bg"])
    body_id = canvas.create_window((0, 0), window=body, anchor="nw")
    canvas.configure(yscrollcommand=scrollbar.set)
    canvas.pack(side="left", fill="both", expand=True)
    scrollbar.pack(side="right", fill="y")

    def on_body_configure(_e=None):
        canvas.configure(scrollregion=canvas.bbox("all"))
        canvas.itemconfigure(body_id, width=canvas.winfo_width())
    body.bind("<Configure>", on_body_configure)
    canvas.bind("<Configure>", on_body_configure)

    def on_mousewheel(event):
        if event.num == 4 or event.delta > 0:
            canvas.yview_scroll(-2, "units")
        elif event.num == 5 or event.delta < 0:
            canvas.yview_scroll(2, "units")
    for seq in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
        root.bind_all(seq, on_mousewheel)

    # ---- shared widgets ----------------------------------------------------
    def _placeholder(entry, text):
        entry.placeholder = text
        entry.insert(0, text)
        entry.config(fg=PALETTE["muted"])

        def on_focus_in(_e):
            if entry.get() == entry.placeholder:
                entry.delete(0, "end")
                entry.config(fg=PALETTE["ink"])

        def on_focus_out(_e):
            if not entry.get().strip():
                entry.delete(0, "end")
                entry.insert(0, entry.placeholder)
                entry.config(fg=PALETTE["muted"])

        entry.bind("<FocusIn>", on_focus_in)
        entry.bind("<FocusOut>", on_focus_out)

    def confirm_delete(kind, item):
        if messagebox.askyesno("Remove item",
                               f"Remove \u201c{item['name']}\u201d and its history?"):
            store.remove(kind, item["id"])
            rebuild()

    def days_summary(item):
        days = item.get("days") or ALL_DAYS
        if len(days) == 7:
            return ""
        if days == [0, 1, 2, 3, 4]:
            return "Weekdays"
        if days == [5, 6]:
            return "Weekend"
        return "\u00b7".join(DAY_NAMES[d] for d in days)

    def item_row(parent, kind, item, checkable):
        row = tk.Frame(parent, bg=PALETTE["card"])
        row.pack(fill="x", padx=6)

        done = checkable and store.is_done(item)

        if checkable:
            var = tk.BooleanVar(value=done)

            def on_toggle():
                store.toggle(kind, item["id"])
                rebuild()

            tk.Checkbutton(row, variable=var, command=on_toggle,
                           bg=PALETTE["card"], activebackground=PALETTE["card"],
                           selectcolor=PALETTE["card"],
                           highlightthickness=0, bd=0
                           ).pack(side="left", padx=(6, 2), pady=6)
        else:
            tk.Label(row, text="\u2022", bg=PALETTE["card"],
                     fg=PALETTE["line"]).pack(side="left", padx=(12, 8), pady=6)

        if item.get("time"):
            tk.Label(row, text=item["time"], font=f_small, width=6,
                     bg=PALETTE["accent_soft"] if not done else PALETTE["card"],
                     fg=PALETTE["accent"] if not done else PALETTE["muted"]
                     ).pack(side="left", padx=(0, 8))

        tk.Label(row, text=item["name"],
                 font=f_item_done if done else f_item,
                 bg=PALETTE["card"],
                 fg=PALETTE["muted"] if done else PALETTE["ink"],
                 anchor="w").pack(side="left", fill="x", expand=True)

        ds = days_summary(item)
        if ds:
            tk.Label(row, text=ds, font=f_chip, bg=PALETTE["card"],
                     fg=PALETTE["muted"]).pack(side="left", padx=6)

        s = store.streak(item)
        if s > 0:
            tk.Label(row, text=f"\U0001f525 {s}d", font=f_small,
                     bg=PALETTE["card"], fg=PALETTE["muted"]
                     ).pack(side="left", padx=6)

        rm = tk.Label(row, text="\u2715", font=f_small, bg=PALETTE["card"],
                      fg=PALETTE["line"], cursor="hand2")
        rm.pack(side="right", padx=10)
        rm.bind("<Button-1>", lambda _e: confirm_delete(kind, item))
        rm.bind("<Enter>", lambda _e: rm.config(fg=PALETTE["danger"]))
        rm.bind("<Leave>", lambda _e: rm.config(fg=PALETTE["line"]))

    def empty_hint(parent, text):
        tk.Label(parent, text=text, font=f_small, bg=PALETTE["card"],
                 fg=PALETTE["muted"], justify="left"
                 ).pack(anchor="w", padx=14, pady=10)

    def day_toggle_row(parent, selected):
        """A row of Mon–Sun chips. `selected` is a mutable set of weekdays."""
        frame = tk.Frame(parent, bg=PALETTE["card"])
        chips = []

        def paint():
            for d, chip in enumerate(chips):
                on = d in selected
                chip.config(bg=PALETTE["accent"] if on else PALETTE["bg"],
                            fg="white" if on else PALETTE["muted"])

        def flip(d):
            if d in selected:
                selected.discard(d)
            else:
                selected.add(d)
            paint()

        for d, name in enumerate(DAY_NAMES):
            chip = tk.Label(frame, text=name, font=f_chip, padx=7, pady=3,
                            cursor="hand2")
            chip.pack(side="left", padx=2)
            chip.bind("<Button-1>", lambda _e, d=d: flip(d))
            chips.append(chip)

        def preset(days):
            selected.clear()
            selected.update(days)
            paint()

        for text, days in (("Every day", ALL_DAYS),
                           ("Weekdays", [0, 1, 2, 3, 4])):
            link = tk.Label(frame, text=text, font=f_chip, cursor="hand2",
                            bg=PALETTE["card"], fg=PALETTE["accent"])
            link.pack(side="left", padx=(8, 0))
            link.bind("<Button-1>", lambda _e, days=days: preset(days))

        paint()
        return frame

    def add_bar(parent, kind, with_time):
        bar = tk.Frame(parent, bg=PALETTE["card"])
        bar.pack(fill="x", padx=8, pady=(8, 0 if with_time else 8))

        time_entry = None
        selected_days = set()
        if with_time:
            time_entry = tk.Entry(bar, width=6, font=f_item, relief="flat",
                                  bg=PALETTE["bg"], fg=PALETTE["ink"],
                                  insertbackground=PALETTE["ink"])
            time_entry.pack(side="left", ipady=4, padx=(4, 6))
            _placeholder(time_entry, "07:00")
            selected_days.add(view_day[0])  # default to the day being viewed

        name_entry = tk.Entry(bar, font=f_item, relief="flat",
                              bg=PALETTE["bg"], fg=PALETTE["ink"],
                              insertbackground=PALETTE["ink"])
        name_entry.pack(side="left", fill="x", expand=True, ipady=4, padx=(4, 6))
        _placeholder(name_entry,
                     "Add a schedule item…" if with_time else "Add a habit…")

        def submit(_e=None):
            name = name_entry.get().strip()
            if name in ("", name_entry.placeholder):
                return
            time = ""
            if time_entry:
                t = time_entry.get().strip()
                if t and t != time_entry.placeholder:
                    time = t
            days = sorted(selected_days) if with_time else None
            if with_time and not days:
                messagebox.showinfo("Pick a day",
                                    "Select at least one day for this item.")
                return
            store.add(kind, name, time, days)
            rebuild()

        name_entry.bind("<Return>", submit)
        if time_entry:
            time_entry.bind("<Return>", submit)

        tk.Button(bar, text="Add", command=submit, font=f_small,
                  bg=PALETTE["accent"], fg="white",
                  activebackground=PALETTE["accent_dark"],
                  activeforeground="white", relief="flat", padx=14, pady=4,
                  cursor="hand2").pack(side="right", padx=4)

        if with_time:
            day_toggle_row(parent, selected_days).pack(
                anchor="w", padx=12, pady=(4, 10))

    # ---- sections ----------------------------------------------------------
    def build_sections():
        for w in body.winfo_children():
            w.destroy()

        # Habits — apply every day
        tk.Label(body, text="Habits", font=f_section, bg=PALETTE["bg"],
                 fg=PALETTE["ink"]).pack(anchor="w", pady=(12, 4))
        habits_card = tk.Frame(body, bg=PALETTE["card"], highlightthickness=1,
                               highlightbackground=PALETTE["line"])
        habits_card.pack(fill="x")
        habits = store.data["habits"]
        if not habits:
            empty_hint(habits_card, "No habits yet — add your first one below.")
        for item in habits:
            item_row(habits_card, "habits", item, checkable=True)
        add_bar(habits_card, "habits", with_time=False)

        # Schedule — per-day, with a day switcher
        sched_head = tk.Frame(body, bg=PALETTE["bg"])
        sched_head.pack(fill="x", pady=(16, 4))
        tk.Label(sched_head, text="Schedule", font=f_section,
                 bg=PALETTE["bg"], fg=PALETTE["ink"]).pack(side="left")

        today_wd = dt.date.today().weekday()
        day_bar = tk.Frame(sched_head, bg=PALETTE["bg"])
        day_bar.pack(side="right")
        for d, name in enumerate(DAY_NAMES):
            active = d == view_day[0]
            lbl = name + (" \u00b7 today" if d == today_wd and active else "")
            chip = tk.Label(day_bar, text=lbl, font=f_chip, padx=8, pady=3,
                            cursor="hand2",
                            bg=PALETTE["ink"] if active else PALETTE["bg"],
                            fg="white" if active else PALETTE["muted"])
            chip.pack(side="left", padx=1)

            def switch(_e, d=d):
                view_day[0] = d
                rebuild()
            chip.bind("<Button-1>", switch)

        sched_card = tk.Frame(body, bg=PALETTE["card"], highlightthickness=1,
                              highlightbackground=PALETTE["line"])
        sched_card.pack(fill="x", pady=(0, 16))

        viewing_today = view_day[0] == today_wd
        if not viewing_today:
            tk.Label(sched_card,
                     text=f"Planning {DAY_NAMES[view_day[0]]} — "
                          "items can only be checked off on the day itself.",
                     font=f_small, bg=PALETTE["card"], fg=PALETTE["muted"]
                     ).pack(anchor="w", padx=14, pady=(10, 0))

        items = [i for i in store.data["schedule"]
                 if view_day[0] in (i.get("days") or ALL_DAYS)]
        if not items:
            empty_hint(sched_card,
                       f"Nothing planned for {DAY_NAMES[view_day[0]]} yet.\n"
                       "Add items below and pick which days they repeat on.")
        for item in items:
            item_row(sched_card, "schedule", item, checkable=viewing_today)
        add_bar(sched_card, "schedule", with_time=True)

    def refresh_stats():
        tp = store.today_percent()
        dp = store.discipline_percent()
        today_value.config(text=f"{tp:.0f}%")
        disc_value.config(text=f"{dp:.0f}%")
        root.after(10, lambda: (draw_bar(today_bar, tp), draw_bar(disc_bar, dp)))

    def rebuild():
        build_sections()
        refresh_stats()

    rebuild()
    root.after(120, refresh_stats)  # redraw bars once geometry is final
    root.mainloop()


if __name__ == "__main__":
    run_app()
