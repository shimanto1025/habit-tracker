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
    "bg": "#f0f2f5",
    "card": "#ffffff",
    "ink": "#1a1a2e",
    "muted": "#8e8e98",
    "accent": "#4a90d9",       # smooth blue
    "accent_dark": "#357abd",
    "accent_soft": "#e8f0fe",
    "danger": "#e74c3c",
    "danger_soft": "#fde8e5",
    "line": "#e8e8ec",
    "bar_bg": "#e8e8ec",
    "shadow": "#d0d0d0",       # Fixed: removed alpha channel
    "hover": "#f4f6f8",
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
    f_title = tkfont.Font(family=base_family, size=20, weight="bold")
    f_stat = tkfont.Font(family=base_family, size=24, weight="bold")
    f_label = tkfont.Font(family=base_family, size=9)
    f_section = tkfont.Font(family=base_family, size=12, weight="bold")
    f_item = tkfont.Font(family=base_family, size=11)
    f_item_done = tkfont.Font(family=base_family, size=11, overstrike=1)
    f_small = tkfont.Font(family=base_family, size=9)
    f_chip = tkfont.Font(family=base_family, size=8, weight="bold")

    # ---- header ------------------------------------------------------------
    header = tk.Frame(root, bg=PALETTE["bg"])
    header.pack(fill="x", padx=24, pady=(20, 10))

    tk.Label(header, text="Habit Tracker", font=f_title,
             bg=PALETTE["bg"], fg=PALETTE["ink"]).pack(side="left")
    date_label = tk.Label(header, text=dt.date.today().strftime("%A, %d %B %Y"),
                         font=f_small, bg=PALETTE["bg"], fg=PALETTE["muted"])
    date_label.pack(side="right", pady=8)

    # ---- stat cards with border effect -------------------------------------
    stats = tk.Frame(root, bg=PALETTE["bg"])
    stats.pack(fill="x", padx=24, pady=(0, 12))
    stats.columnconfigure((0, 1), weight=1, uniform="stat")

    def make_stat_card(parent, col, title):
        # Outer frame for shadow/border effect
        outer = tk.Frame(parent, bg=PALETTE["shadow"])
        outer.grid(row=0, column=col, sticky="nsew",
                  padx=(0, 12) if col == 0 else (12, 0), pady=2)
        
        card = tk.Frame(outer, bg=PALETTE["card"], highlightthickness=1,
                       highlightbackground=PALETTE["line"])
        card.pack(fill="both", expand=True, padx=2, pady=2)
        
        tk.Label(card, text=title, font=f_label, bg=PALETTE["card"],
                 fg=PALETTE["muted"]).pack(anchor="w", padx=16, pady=(14, 0))
        value = tk.Label(card, text="0%", font=f_stat, bg=PALETTE["card"],
                         fg=PALETTE["ink"])
        value.pack(anchor="w", padx=16)
        bar = tk.Canvas(card, height=6, bg=PALETTE["bar_bg"],
                       highlightthickness=0)
        bar.pack(fill="x", padx=16, pady=(8, 16))
        return value, bar

    today_value, today_bar = make_stat_card(stats, 0, "TODAY'S COMPLETION")
    disc_value, disc_bar = make_stat_card(stats, 1, "DISCIPLINE · LAST 30 DAYS")

    def draw_bar(bar, percent):
        bar.delete("all")
        bar.update_idletasks()
        w = max(bar.winfo_width(), 1)
        
        # Simple animated bar
        target_width = w * percent / 100.0
        steps = 15
        
        def animate_bar(step=0):
            if step <= steps:
                bar.delete("all")
                current = target_width * step / steps
                # Background
                bar.create_rectangle(0, 0, w, 8, fill=PALETTE["bar_bg"], width=0)
                # Progress
                bar.create_rectangle(0, 0, current, 8,
                                   fill=PALETTE["accent"], width=0)
                bar.after(20, lambda: animate_bar(step + 1))
            else:
                bar.delete("all")
                bar.create_rectangle(0, 0, w, 8, fill=PALETTE["bar_bg"], width=0)
                bar.create_rectangle(0, 0, target_width, 8,
                                   fill=PALETTE["accent"], width=0)
        
        animate_bar()

    # ---- scrollable body ---------------------------------------------------
    body_wrap = tk.Frame(root, bg=PALETTE["bg"])
    body_wrap.pack(fill="both", expand=True, padx=24)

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

    # Smooth scrolling
    def on_mousewheel(event):
        if event.num == 4 or event.delta > 0:
            canvas.yview_scroll(-3, "units")
        elif event.num == 5 or event.delta < 0:
            canvas.yview_scroll(3, "units")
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

    def confirm_delete(kind, item, parent_frame=None):
        if messagebox.askyesno("Remove item",
                               f"Remove '{item['name']}' and its history?\n\n"
                               "This action cannot be undone."):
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
        return "·".join(DAY_NAMES[d] for d in days)

    def item_row(parent, kind, item, checkable):
        row = tk.Frame(parent, bg=PALETTE["card"])
        row.pack(fill="x", padx=8, pady=2)

        done = checkable and store.is_done(item)

        if checkable:
            var = tk.BooleanVar(value=done)

            def on_toggle():
                store.toggle(kind, item["id"])
                rebuild()

            check = tk.Checkbutton(row, variable=var, command=on_toggle,
                           bg=PALETTE["card"], activebackground=PALETTE["card"],
                           selectcolor=PALETTE["accent_soft"],
                           highlightthickness=0, bd=0)
            check.pack(side="left", padx=(8, 4), pady=10)
        else:
            tk.Label(row, text="•", bg=PALETTE["card"],
                     fg=PALETTE["line"], font=f_item).pack(side="left", 
                                                            padx=(14, 10), 
                                                            pady=10)

        # Time badge for schedule items
        if item.get("time"):
            time_frame = tk.Frame(row, 
                                bg=PALETTE["accent_soft"] if not done else PALETTE["bg"])
            time_frame.pack(side="left", padx=(0, 10))
            
            tk.Label(time_frame, text=item["time"], font=f_small, 
                     bg=time_frame.cget("bg"),
                     fg=PALETTE["accent"] if not done else PALETTE["muted"],
                     padx=8, pady=3).pack()

        # Item name
        name_label = tk.Label(row, text=item["name"],
                 font=f_item_done if done else f_item,
                 bg=PALETTE["card"],
                 fg=PALETTE["muted"] if done else PALETTE["ink"],
                 anchor="w")
        name_label.pack(side="left", fill="both", expand=True, padx=4)

        # Days summary badge
        ds = days_summary(item)
        if ds:
            days_frame = tk.Frame(row, bg=PALETTE["bg"])
            days_frame.pack(side="left", padx=4)
            
            tk.Label(days_frame, text=ds, font=f_chip, 
                     bg=PALETTE["bg"],
                     fg=PALETTE["muted"], padx=8, pady=3).pack()

        # Streak indicator
        s = store.streak(item)
        if s > 0:
            streak_frame = tk.Frame(row, bg=PALETTE["card"])
            streak_frame.pack(side="left", padx=4)
            
            emoji = "🔥" if s >= 7 else "✨" if s >= 3 else "💪"
            streak_color = PALETTE["danger"] if s >= 7 else PALETTE["accent"]
            
            tk.Label(streak_frame, text=f"{emoji} {s}d", font=f_small,
                     bg=PALETTE["card"], fg=streak_color).pack()

        # Delete button with hover effects
        delete_frame = tk.Frame(row, bg=PALETTE["card"])
        delete_frame.pack(side="right", padx=8)
        
        delete_btn = tk.Label(delete_frame, text="✕", font=f_small, 
                           bg=PALETTE["card"], fg=PALETTE["muted"],
                           cursor="hand2", padx=6, pady=4)
        delete_btn.pack()
        
        def on_delete_enter(e):
            delete_btn.configure(bg=PALETTE["danger_soft"], fg=PALETTE["danger"])
        
        def on_delete_leave(e):
            delete_btn.configure(bg=PALETTE["card"], fg=PALETTE["muted"])
        
        delete_btn.bind("<Enter>", on_delete_enter)
        delete_btn.bind("<Leave>", on_delete_leave)
        delete_btn.bind("<Button-1>", lambda e: confirm_delete(kind, item, row))
        
        # Hover effect for the entire row
        def on_row_enter(e):
            if not done:
                row.configure(bg=PALETTE["hover"])
                name_label.configure(bg=PALETTE["hover"])
                delete_frame.configure(bg=PALETTE["hover"])
                delete_btn.configure(bg=PALETTE["hover"])
        
        def on_row_leave(e):
            row.configure(bg=PALETTE["card"])
            name_label.configure(bg=PALETTE["card"])
            delete_frame.configure(bg=PALETTE["card"])
            delete_btn.configure(bg=PALETTE["card"])
        
        for widget in (row, name_label, delete_frame):
            widget.bind("<Enter>", on_row_enter)
            widget.bind("<Leave>", on_row_leave)

    def empty_hint(parent, text):
        hint_frame = tk.Frame(parent, bg=PALETTE["card"])
        hint_frame.pack(fill="x", padx=16, pady=14)
        
        tk.Label(hint_frame, text=text, font=f_small, bg=PALETTE["card"],
                 fg=PALETTE["muted"], justify="left", wraplength=500
                 ).pack(anchor="w")

    def day_toggle_row(parent, selected):
        """A row of Mon–Sun chips for day selection."""
        frame = tk.Frame(parent, bg=PALETTE["card"])
        chips = []

        def paint():
            for d, chip_data in enumerate(chips):
                chip = chip_data["label"]
                bg_elem = chip_data["bg"]
                on = d in selected
                if on:
                    chip.configure(bg=PALETTE["accent"], fg="white")
                    bg_elem.configure(bg=PALETTE["accent"])
                else:
                    chip.configure(bg=PALETTE["bg"], fg=PALETTE["muted"])
                    bg_elem.configure(bg=PALETTE["bg"])

        def flip(d):
            if d in selected:
                selected.discard(d)
            else:
                selected.add(d)
            paint()

        for d, name in enumerate(DAY_NAMES):
            chip_bg = tk.Frame(frame, bg=PALETTE["card"])
            chip_bg.pack(side="left", padx=2)
            
            chip = tk.Label(chip_bg, text=name, font=f_chip, padx=10, pady=5,
                           cursor="hand2")
            chip.pack()
            chip.bind("<Button-1>", lambda e, d=d: flip(d))
            chips.append({"label": chip, "bg": chip_bg})
            
            chip.configure(bg=PALETTE["bg"], fg=PALETTE["muted"])

        def preset(days):
            selected.clear()
            selected.update(days)
            paint()

        # Preset buttons
        preset_frame = tk.Frame(frame, bg=PALETTE["card"])
        preset_frame.pack(side="left", padx=(14, 0))
        
        for text, days in (("Every day", ALL_DAYS),
                          ("Weekdays", [0, 1, 2, 3, 4])):
            link = tk.Label(preset_frame, text=text, font=f_chip, 
                           cursor="hand2", bg=PALETTE["card"], 
                           fg=PALETTE["accent"], padx=6)
            link.pack(side="left", padx=2)
            link.bind("<Button-1>", lambda e, days=days: preset(days))
            
            # Underline on hover
            def on_enter(e, l=link):
                l.configure(font=(base_family, 8, "bold underline"))
            
            def on_leave(e, l=link):
                l.configure(font=(base_family, 8, "bold"))
            
            link.bind("<Enter>", on_enter)
            link.bind("<Leave>", on_leave)

        paint()
        return frame

    def add_bar(parent, kind, with_time):
        bar = tk.Frame(parent, bg=PALETTE["card"])
        bar.pack(fill="x", padx=10, pady=(10, 0 if with_time else 10))

        time_entry = None
        selected_days = set()
        
        if with_time:
            time_entry = tk.Entry(bar, width=7, font=f_item, relief="flat",
                                 bg=PALETTE["bg"], fg=PALETTE["ink"],
                                 insertbackground=PALETTE["ink"])
            time_entry.pack(side="left", ipady=6, padx=(10, 8))
            _placeholder(time_entry, "07:00")
            selected_days.add(view_day[0])

        name_entry = tk.Entry(bar, font=f_item, relief="flat",
                              bg=PALETTE["bg"], fg=PALETTE["ink"],
                              insertbackground=PALETTE["ink"])
        name_entry.pack(side="left", fill="both", expand=True, 
                       ipady=6, padx=(10, 8))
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

        add_btn = tk.Button(bar, text="+ Add", command=submit, font=f_small,
                  bg=PALETTE["accent"], fg="white",
                  activebackground=PALETTE["accent_dark"],
                  activeforeground="white", relief="flat", 
                  padx=16, pady=6, cursor="hand2")
        add_btn.pack(side="right", padx=6)
        
        # Hover effect for add button
        def on_enter(e):
            add_btn.configure(bg=PALETTE["accent_dark"])
        
        def on_leave(e):
            add_btn.configure(bg=PALETTE["accent"])
        
        add_btn.bind("<Enter>", on_enter)
        add_btn.bind("<Leave>", on_leave)

        if with_time:
            day_toggle_row(parent, selected_days).pack(
                anchor="w", padx=14, pady=(6, 12))

    # ---- sections ----------------------------------------------------------
    def build_sections():
        for w in body.winfo_children():
            w.destroy()

        # Habits section
        habits_header = tk.Frame(body, bg=PALETTE["bg"])
        habits_header.pack(fill="x", pady=(16, 6))
        
        tk.Label(habits_header, text="Habits", font=f_section, 
                bg=PALETTE["bg"], fg=PALETTE["ink"]).pack(side="left")
        
        habits_count = len(store.data["habits"])
        if habits_count > 0:
            tk.Label(habits_header, text=f"{habits_count} habit{'s' if habits_count > 1 else ''}", 
                    font=f_small, bg=PALETTE["bg"], 
                    fg=PALETTE["muted"]).pack(side="left", padx=(8, 0))
        
        habits_card = tk.Frame(body, bg=PALETTE["card"], 
                              highlightthickness=1,
                              highlightbackground=PALETTE["line"])
        habits_card.pack(fill="x")
        
        habits = store.data["habits"]
        if not habits:
            empty_hint(habits_card, 
                      "No habits yet. Add your first daily habit below\nto start building better routines.")
        for item in habits:
            item_row(habits_card, "habits", item, checkable=True)
        add_bar(habits_card, "habits", with_time=False)

        # Schedule section
        sched_head = tk.Frame(body, bg=PALETTE["bg"])
        sched_head.pack(fill="x", pady=(20, 6))
        
        tk.Label(sched_head, text="Schedule", font=f_section,
                 bg=PALETTE["bg"], fg=PALETTE["ink"]).pack(side="left")

        today_wd = dt.date.today().weekday()
        day_bar = tk.Frame(sched_head, bg=PALETTE["bg"])
        day_bar.pack(side="right")
        
        for d, name in enumerate(DAY_NAMES):
            active = d == view_day[0]
            is_today = d == today_wd
            
            chip_bg = tk.Frame(day_bar, bg=PALETTE["bg"])
            chip_bg.pack(side="left", padx=1)
            
            display_text = name
            if is_today:
                display_text += " · today"
            
            chip = tk.Label(chip_bg, text=display_text, font=f_chip, 
                           padx=10, pady=5, cursor="hand2",
                           bg=PALETTE["ink"] if active else PALETTE["bg"],
                           fg="white" if active else PALETTE["muted"])
            chip.pack()

            def switch(e, d=d):
                view_day[0] = d
                rebuild()
            
            chip.bind("<Button-1>", switch)
            
            # Hover effects
            def on_enter(e, c=chip, a=active):
                if not a:
                    c.configure(bg="#e0e0e5")
            
            def on_leave(e, c=chip, a=active):
                if not a:
                    c.configure(bg=PALETTE["bg"])
            
            chip.bind("<Enter>", on_enter)
            chip.bind("<Leave>", on_leave)

        sched_card = tk.Frame(body, bg=PALETTE["card"], 
                             highlightthickness=1,
                             highlightbackground=PALETTE["line"])
        sched_card.pack(fill="x", pady=(0, 20))

        viewing_today = view_day[0] == today_wd
        if not viewing_today:
            info_frame = tk.Frame(sched_card, bg=PALETTE["accent_soft"])
            info_frame.pack(fill="x", padx=12, pady=(12, 6))
            
            tk.Label(info_frame,
                     text=f"📅 Planning for {DAY_NAMES[view_day[0]]} — "
                          "items can only be checked off on the day itself",
                     font=f_small, bg=PALETTE["accent_soft"], 
                     fg=PALETTE["accent"],
                     padx=12, pady=8).pack(anchor="w")

        items = [i for i in store.data["schedule"]
                 if view_day[0] in (i.get("days") or ALL_DAYS)]
        
        if not items:
            empty_hint(sched_card,
                      f"No items scheduled for {DAY_NAMES[view_day[0]]}.\n"
                      "Add items below and choose which days they repeat on.")
        
        for item in items:
            item_row(sched_card, "schedule", item, checkable=viewing_today)
        add_bar(sched_card, "schedule", with_time=True)

    def refresh_stats():
        tp = store.today_percent()
        dp = store.discipline_percent()
        today_value.config(text=f"{tp:.0f}%")
        disc_value.config(text=f"{dp:.0f}%")
        root.after(50, lambda: (draw_bar(today_bar, tp), draw_bar(disc_bar, dp)))

    def rebuild():
        build_sections()
        refresh_stats()

    rebuild()
    root.after(200, refresh_stats)  # Redraw bars once geometry is final
    root.mainloop()


if __name__ == "__main__":
    run_app()