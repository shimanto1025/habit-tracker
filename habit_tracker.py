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
MASTERY_STREAK_DAYS = 21  # consecutive days to master a habit

DAY_NAMES = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
ALL_DAYS = list(range(7))


def today_str(date=None):
    return (date or dt.date.today()).isoformat()


class Store:
    """Owns all habits, schedule items, and their completion history."""

    def __init__(self, path=DATA_FILE):
        self.path = path
        self.data = {"habits": [], "schedule": [], "next_id": 1, "mastered": []}
        self.load()

    # -- persistence ---------------------------------------------------------
    def load(self):
        try:
            with open(self.path, "r", encoding="utf-8") as f:
                loaded = json.load(f)
            if isinstance(loaded, dict):
                for key in ["habits", "schedule", "next_id", "mastered"]:
                    if key in loaded:
                        self.data[key] = loaded[key]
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
            "done": [],
            "mastered": False,
            "mastered_date": None,
        }
        self.data["next_id"] += 1
        self._items(kind).append(item)
        if kind == "schedule":
            self._items(kind).sort(key=lambda i: self._time_to_minutes(i.get("time", "")))
        self.save()
        return item

    def _time_to_minutes(self, time_str):
        """Convert time string to minutes for sorting."""
        if not time_str:
            return 9999  # Put items without time at the end
        try:
            # Handle "HH:MM AM/PM" format
            parts = time_str.split()
            time_part = parts[0]
            period = parts[1] if len(parts) > 1 else "AM"
            
            hours, minutes = map(int, time_part.split(":"))
            
            if period.upper() == "PM" and hours != 12:
                hours += 12
            elif period.upper() == "AM" and hours == 12:
                hours = 0
                
            return hours * 60 + minutes
        except:
            return 9999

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
                
                self._check_mastery(item, kind)
                self.save()
                return d in item["done"]
        return False

    def _check_mastery(self, item, kind):
        """Check if an item has reached mastery level."""
        if item.get("mastered"):
            return
        
        if kind == "habits" or (kind == "schedule" and item.get("days") == ALL_DAYS):
            streak = self.streak(item)
            if streak >= MASTERY_STREAK_DAYS:
                item["mastered"] = True
                item["mastered_date"] = today_str()
    
    def get_mastered_items(self):
        """Get all items that have been mastered."""
        mastered = []
        for kind in ["habits", "schedule"]:
            for item in self._items(kind):
                if item.get("mastered"):
                    mastered.append((kind, item))
        return mastered
    
    def get_active_items(self):
        """Get all non-mastered items."""
        active = []
        for kind in ["habits", "schedule"]:
            for item in self._items(kind):
                if not item.get("mastered"):
                    active.append((kind, item))
        return active

    def is_done(self, item, date=None):
        return today_str(date) in item["done"]

    def is_scheduled(self, item, date=None):
        """Is this item planned for the given date's weekday?"""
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
        """Completion rate over the last 30 days, across every item."""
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
        """Consecutive *scheduled* days completed, ending today."""
        d = date or dt.date.today()
        done = set(item["done"])
        created = dt.date.fromisoformat(item.get("created", d.isoformat()))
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

    def get_history(self, days=30, date=None):
        """Get completion history for the last N days."""
        end = date or dt.date.today()
        start = end - dt.timedelta(days=days - 1)
        
        history = {}
        d = start
        while d <= end:
            date_str = d.isoformat()
            items_for_day = self.items_for(d)
            done_items = [i for i in items_for_day if self.is_done(i, d)]
            history[date_str] = {
                "date": date_str,
                "weekday": d.weekday(),
                "total": len(items_for_day),
                "completed": len(done_items),
                "percent": (len(done_items) / len(items_for_day) * 100) if items_for_day else 0,
                "items": [{"name": i["name"], "done": i in done_items} for i in items_for_day]
            }
            d += dt.timedelta(days=1)
        
        return history


# ----------------------------------------------------------------------------
# GUI
# ----------------------------------------------------------------------------

PALETTE = {
    "bg": "#f0f2f5",
    "card": "#ffffff",
    "ink": "#1a1a2e",
    "muted": "#8e8e98",
    "accent": "#4a90d9",
    "accent_dark": "#357abd",
    "accent_soft": "#e8f0fe",
    "success": "#27ae60",
    "success_soft": "#e8f8f0",
    "mastery": "#f39c12",
    "mastery_soft": "#fef5e7",
    "danger": "#e74c3c",
    "danger_soft": "#fde8e5",
    "line": "#e8e8ec",
    "bar_bg": "#e8e8ec",
    "shadow": "#d0d0d0",
    "hover": "#f4f6f8",
}


def run_app():
    import tkinter as tk
    from tkinter import font as tkfont
    from tkinter import messagebox, ttk

    store = Store()
    view_day = [dt.date.today().weekday()]
    current_view = ["habits"]

    root = tk.Tk()
    root.title("Habit Tracker")
    root.geometry("820x720")
    root.minsize(680, 600)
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
    f_mastery = tkfont.Font(family=base_family, size=10, weight="bold")
    f_time = tkfont.Font(family=base_family, size=10)

    # ---- header ------------------------------------------------------------
    header = tk.Frame(root, bg=PALETTE["bg"])
    header.pack(fill="x", padx=24, pady=(20, 10))

    tk.Label(header, text="Habit Tracker", font=f_title,
             bg=PALETTE["bg"], fg=PALETTE["ink"]).pack(side="left")
    date_label = tk.Label(header, text=dt.date.today().strftime("%A, %d %B %Y"),
                         font=f_small, bg=PALETTE["bg"], fg=PALETTE["muted"])
    date_label.pack(side="right", pady=8)

    # ---- navigation tabs ---------------------------------------------------
    nav = tk.Frame(root, bg=PALETTE["bg"])
    nav.pack(fill="x", padx=24, pady=(0, 12))
    
    def create_nav_button(text, view_name):
        btn = tk.Button(nav, text=text, font=f_chip, relief="flat",
                       bg=PALETTE["bg"], fg=PALETTE["muted"],
                       activebackground=PALETTE["accent_soft"],
                       activeforeground=PALETTE["accent"],
                       cursor="hand2", padx=16, pady=6)
        btn.pack(side="left", padx=(0, 8))
        
        def switch_view():
            for b in nav_buttons:
                b.configure(bg=PALETTE["bg"], fg=PALETTE["muted"])
            btn.configure(bg=PALETTE["accent"], fg="white")
            current_view[0] = view_name
            rebuild()
        
        btn.configure(command=switch_view)
        return btn
    
    nav_buttons = []
    nav_buttons.append(create_nav_button("📋 Habits & Schedule", "habits"))
    nav_buttons.append(create_nav_button("🏆 Mastered", "mastered"))
    nav_buttons.append(create_nav_button("📊 History", "history"))
    
    nav_buttons[0].configure(bg=PALETTE["accent"], fg="white")

    # ---- stat cards --------------------------------------------------------
    stats = tk.Frame(root, bg=PALETTE["bg"])
    stats.pack(fill="x", padx=24, pady=(0, 12))
    stats.columnconfigure((0, 1, 2), weight=1, uniform="stat")

    def make_stat_card(parent, col, title):
        outer = tk.Frame(parent, bg=PALETTE["shadow"])
        outer.grid(row=0, column=col, sticky="nsew",
                  padx=(0, 8) if col < 2 else (8, 0) if col == 2 else (8, 8), pady=2)
        
        card = tk.Frame(outer, bg=PALETTE["card"], highlightthickness=1,
                       highlightbackground=PALETTE["line"])
        card.pack(fill="both", expand=True, padx=2, pady=2)
        
        tk.Label(card, text=title, font=f_label, bg=PALETTE["card"],
                 fg=PALETTE["muted"]).pack(anchor="w", padx=14, pady=(12, 0))
        value = tk.Label(card, text="0%", font=f_stat, bg=PALETTE["card"],
                         fg=PALETTE["ink"])
        value.pack(anchor="w", padx=14)
        bar = tk.Canvas(card, height=6, bg=PALETTE["bar_bg"],
                       highlightthickness=0)
        bar.pack(fill="x", padx=14, pady=(6, 14))
        return value, bar

    today_value, today_bar = make_stat_card(stats, 0, "TODAY")
    disc_value, disc_bar = make_stat_card(stats, 1, "DISCIPLINE")
    
    # Mastery count card
    outer = tk.Frame(stats, bg=PALETTE["shadow"])
    outer.grid(row=0, column=2, sticky="nsew", padx=(8, 0), pady=2)
    
    mastery_card = tk.Frame(outer, bg=PALETTE["card"], highlightthickness=1,
                   highlightbackground=PALETTE["line"])
    mastery_card.pack(fill="both", expand=True, padx=2, pady=2)
    
    tk.Label(mastery_card, text="MASTERED", font=f_label, bg=PALETTE["card"],
             fg=PALETTE["muted"]).pack(anchor="w", padx=14, pady=(12, 0))
    mastery_value = tk.Label(mastery_card, text="0", font=f_stat, bg=PALETTE["card"],
                     fg=PALETTE["ink"])
    mastery_value.pack(anchor="w", padx=14)
    
    mastery_subtitle = tk.Label(mastery_card, text="skills mastered", 
                               font=f_small, bg=PALETTE["card"],
                               fg=PALETTE["muted"])
    mastery_subtitle.pack(anchor="w", padx=14, pady=(0, 14))

    def draw_bar(bar, percent, color=None):
        bar.delete("all")
        bar.update_idletasks()
        w = max(bar.winfo_width(), 1)
        target_width = w * percent / 100.0
        steps = 15
        
        def animate_bar(step=0):
            if step <= steps:
                bar.delete("all")
                current = target_width * step / steps
                bar.create_rectangle(0, 0, w, 8, fill=PALETTE["bar_bg"], width=0)
                bar.create_rectangle(0, 0, current, 8,
                                   fill=color or PALETTE["accent"], width=0)
                bar.after(20, lambda: animate_bar(step + 1))
            else:
                bar.delete("all")
                bar.create_rectangle(0, 0, w, 8, fill=PALETTE["bar_bg"], width=0)
                bar.create_rectangle(0, 0, target_width, 8,
                                   fill=color or PALETTE["accent"], width=0)
        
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

    def on_mousewheel(event):
        if event.num == 4 or event.delta > 0:
            canvas.yview_scroll(-3, "units")
        elif event.num == 5 or event.delta < 0:
            canvas.yview_scroll(3, "units")
    for seq in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
        root.bind_all(seq, on_mousewheel)

    # ---- Time Picker Component ---------------------------------------------
    class TimePicker:
        """Custom time picker with hours, minutes, and AM/PM."""
        
        def __init__(self, parent, initial_time="07:00 AM"):
            self.parent = parent
            self.time_string = tk.StringVar(value=initial_time)
            
            self.frame = tk.Frame(parent, bg=PALETTE["bg"])
            self.frame.pack(side="left", padx=(10, 8))
            
            # Parse initial time
            parts = initial_time.split()
            time_part = parts[0] if parts else "07:00"
            period = parts[1] if len(parts) > 1 else "AM"
            hours, minutes = time_part.split(":")
            
            # Create dropdown container
            picker_frame = tk.Frame(self.frame, bg=PALETTE["bg"])
            picker_frame.pack()
            
            # Hours dropdown (1-12)
            self.hours_var = tk.StringVar(value=str(int(hours)))
            self.hours_menu = ttk.Combobox(picker_frame, 
                                          textvariable=self.hours_var,
                                          values=[f"{h:02d}" for h in range(1, 13)],
                                          width=3,
                                          font=f_time,
                                          state="readonly")
            self.hours_menu.pack(side="left", padx=(0, 2))
            
            # Separator
            tk.Label(picker_frame, text=":", font=f_time,
                    bg=PALETTE["bg"], fg=PALETTE["ink"]).pack(side="left")
            
            # Minutes dropdown (00-55 in steps of 5)
            self.minutes_var = tk.StringVar(value=f"{int(minutes):02d}")
            self.minutes_menu = ttk.Combobox(picker_frame,
                                            textvariable=self.minutes_var,
                                            values=[f"{m:02d}" for m in range(0, 60, 5)],
                                            width=3,
                                            font=f_time,
                                            state="readonly")
            self.minutes_menu.pack(side="left", padx=(2, 4))
            
            # AM/PM toggle
            am_pm_frame = tk.Frame(picker_frame, bg=PALETTE["bg"])
            am_pm_frame.pack(side="left", padx=(4, 0))
            
            self.period_var = tk.StringVar(value=period)
            self.am_btn = tk.Button(am_pm_frame, text="AM", font=("DejaVu Sans", 8),
                                   relief="flat", width=3, pady=2,
                                   command=lambda: self.set_period("AM"))
            self.am_btn.pack(side="left")
            
            self.pm_btn = tk.Button(am_pm_frame, text="PM", font=("DejaVu Sans", 8),
                                   relief="flat", width=3, pady=2,
                                   command=lambda: self.set_period("PM"))
            self.pm_btn.pack(side="left")
            
            self.update_period_buttons()
            
            # Bind updates
            self.hours_menu.bind("<<ComboboxSelected>>", lambda e: self.update_time())
            self.minutes_menu.bind("<<ComboboxSelected>>", lambda e: self.update_time())
            
            # Style the comboboxes
            style = ttk.Style()
            style.configure("TCombobox", 
                          background=PALETTE["bg"],
                          fieldbackground=PALETTE["bg"],
                          selectbackground=PALETTE["accent_soft"],
                          selectforeground=PALETTE["ink"])
            
            # Remove dropdown arrow and make it look cleaner
            self.hours_menu.configure(justify="center")
            self.minutes_menu.configure(justify="center")
        
        def set_period(self, period):
            self.period_var.set(period)
            self.update_period_buttons()
            self.update_time()
        
        def update_period_buttons(self):
            period = self.period_var.get()
            if period == "AM":
                self.am_btn.configure(bg=PALETTE["accent"], fg="white")
                self.pm_btn.configure(bg=PALETTE["bg"], fg=PALETTE["muted"])
            else:
                self.am_btn.configure(bg=PALETTE["bg"], fg=PALETTE["muted"])
                self.pm_btn.configure(bg=PALETTE["accent"], fg="white")
        
        def update_time(self):
            hours = self.hours_var.get()
            minutes = self.minutes_var.get()
            period = self.period_var.get()
            self.time_string.set(f"{hours}:{minutes} {period}")
        
        def get_time(self):
            """Return the selected time as a string."""
            return self.time_string.get()
        
        def set_time(self, time_str):
            """Set the time programmatically."""
            parts = time_str.split()
            if len(parts) == 2:
                time_part, period = parts
                hours, minutes = time_part.split(":")
                self.hours_var.set(f"{int(hours):02d}")
                self.minutes_var.set(f"{int(minutes):02d}")
                self.period_var.set(period)
                self.update_period_buttons()
                self.update_time()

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

    def format_time_display(time_str):
        """Format time string for display."""
        if not time_str:
            return ""
        return time_str

    def mastery_progress_bar(parent, item):
        """Show progress towards mastery (21 days)."""
        streak = store.streak(item)
        progress = min(streak / MASTERY_STREAK_DAYS, 1.0)
        
        progress_frame = tk.Frame(parent, bg=PALETTE["card"])
        progress_frame.pack(side="left", padx=8)
        
        bar_frame = tk.Frame(progress_frame, bg=PALETTE["bar_bg"], 
                            width=60, height=4)
        bar_frame.pack(side="left", pady=2)
        bar_frame.pack_propagate(False)
        
        fill_width = int(60 * progress)
        fill = tk.Frame(bar_frame, bg=PALETTE["mastery"], width=fill_width, height=4)
        fill.place(x=0, y=0)
        
        tk.Label(progress_frame, text=f"{streak}/{MASTERY_STREAK_DAYS}d", 
                font=("DejaVu Sans", 7), bg=PALETTE["card"], 
                fg=PALETTE["mastery"]).pack(side="left", padx=(4, 0))
        
        return progress_frame

    def item_row(parent, kind, item, checkable, show_mastery=False):
        row = tk.Frame(parent, bg=PALETTE["card"])
        row.pack(fill="x", padx=8, pady=2)

        done = checkable and store.is_done(item)
        mastered = item.get("mastered", False)

        if checkable and not mastered:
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
            icon = "🏆" if mastered else "•"
            color = PALETTE["mastery"] if mastered else PALETTE["line"]
            tk.Label(row, text=icon, bg=PALETTE["card"],
                     fg=color, font=f_item).pack(side="left", 
                                                  padx=(14, 10), pady=10)

        # Time badge with formatted time
        if item.get("time"):
            if mastered:
                time_bg = PALETTE["mastery_soft"]
                time_fg = PALETTE["mastery"]
            else:
                time_bg = PALETTE["accent_soft"] if not done else PALETTE["bg"]
                time_fg = PALETTE["accent"] if not done else PALETTE["muted"]
            
            time_frame = tk.Frame(row, bg=time_bg)
            time_frame.pack(side="left", padx=(0, 10))
            
            # Display formatted time
            display_time = format_time_display(item["time"])
            tk.Label(time_frame, text=display_time, font=f_time, 
                     bg=time_bg, fg=time_fg, padx=8, pady=3).pack()

        # Item name
        if mastered:
            name_color = PALETTE["mastery"]
            name_font = f_mastery
        else:
            name_color = PALETTE["muted"] if done else PALETTE["ink"]
            name_font = f_item_done if done else f_item
        
        name_label = tk.Label(row, text=item["name"],
                 font=name_font,
                 bg=PALETTE["card"],
                 fg=name_color,
                 anchor="w")
        name_label.pack(side="left", fill="both", expand=True, padx=4)

        # Days summary
        ds = days_summary(item)
        if ds:
            days_frame = tk.Frame(row, bg=PALETTE["bg"] if not mastered else PALETTE["mastery_soft"])
            days_frame.pack(side="left", padx=4)
            
            tk.Label(days_frame, text=ds, font=f_chip, 
                     bg=days_frame.cget("bg"),
                     fg=PALETTE["muted"] if not mastered else PALETTE["mastery"], 
                     padx=8, pady=3).pack()

        # Mastery progress bar
        if show_mastery and not mastered:
            mastery_progress_bar(row, item)

        # Streak indicator
        s = store.streak(item)
        if s > 0:
            streak_frame = tk.Frame(row, bg=PALETTE["card"])
            streak_frame.pack(side="left", padx=4)
            
            if mastered:
                emoji = "👑"
                streak_color = PALETTE["mastery"]
            elif s >= 14:
                emoji = "🔥"
                streak_color = PALETTE["danger"]
            elif s >= 7:
                emoji = "✨"
                streak_color = PALETTE["mastery"]
            elif s >= 3:
                emoji = "💪"
                streak_color = PALETTE["accent"]
            else:
                emoji = "📌"
                streak_color = PALETTE["muted"]
            
            tk.Label(streak_frame, text=f"{emoji} {s}d", font=f_small,
                     bg=PALETTE["card"], fg=streak_color).pack()

        # Mastered date
        if mastered and item.get("mastered_date"):
            mastered_date = tk.Frame(row, bg=PALETTE["card"])
            mastered_date.pack(side="left", padx=4)
            
            date_str = dt.date.fromisoformat(item["mastered_date"]).strftime("%d %b")
            tk.Label(mastered_date, text=f"Mastered: {date_str}", 
                    font=("DejaVu Sans", 7), bg=PALETTE["card"],
                    fg=PALETTE["success"]).pack()

        # Delete button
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
        delete_btn.bind("<Button-1>", lambda e: confirm_delete(kind, item))
        
        # Hover effect
        def on_row_enter(e):
            if not done and not mastered:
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

        preset_frame = tk.Frame(frame, bg=PALETTE["card"])
        preset_frame.pack(side="left", padx=(14, 0))
        
        for text, days in (("Every day", ALL_DAYS),
                          ("Weekdays", [0, 1, 2, 3, 4])):
            link = tk.Label(preset_frame, text=text, font=f_chip, 
                           cursor="hand2", bg=PALETTE["card"], 
                           fg=PALETTE["accent"], padx=6)
            link.pack(side="left", padx=2)
            link.bind("<Button-1>", lambda e, days=days: preset(days))
            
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

        time_picker = None
        selected_days = set()
        
        if with_time:
            time_picker = TimePicker(bar, "07:00 AM")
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
            if time_picker:
                time = time_picker.get_time()
            days = sorted(selected_days) if with_time else None
            if with_time and not days:
                messagebox.showinfo("Pick a day",
                                  "Select at least one day for this item.")
                return
            store.add(kind, name, time, days)
            rebuild()

        name_entry.bind("<Return>", submit)

        add_btn = tk.Button(bar, text="+ Add", command=submit, font=f_small,
                  bg=PALETTE["accent"], fg="white",
                  activebackground=PALETTE["accent_dark"],
                  activeforeground="white", relief="flat", 
                  padx=16, pady=6, cursor="hand2")
        add_btn.pack(side="right", padx=6)
        
        def on_enter(e):
            add_btn.configure(bg=PALETTE["accent_dark"])
        
        def on_leave(e):
            add_btn.configure(bg=PALETTE["accent"])
        
        add_btn.bind("<Enter>", on_enter)
        add_btn.bind("<Leave>", on_leave)

        if with_time:
            day_toggle_row(parent, selected_days).pack(
                anchor="w", padx=14, pady=(6, 12))

    # ---- history view ------------------------------------------------------
    def build_history_view():
        """Build the 30-day history view."""
        history = store.get_history(30)
        
        history_header = tk.Frame(body, bg=PALETTE["bg"])
        history_header.pack(fill="x", pady=(16, 10))
        
        tk.Label(history_header, text="30-Day History", font=f_section, 
                bg=PALETTE["bg"], fg=PALETTE["ink"]).pack(side="left")
        
        tk.Label(history_header, text="Your completion journey", 
                font=f_small, bg=PALETTE["bg"], 
                fg=PALETTE["muted"]).pack(side="left", padx=(8, 0))
        
        history_card = tk.Frame(body, bg=PALETTE["card"], 
                               highlightthickness=1,
                               highlightbackground=PALETTE["line"])
        history_card.pack(fill="x")
        
        # Legend
        legend_frame = tk.Frame(history_card, bg=PALETTE["card"])
        legend_frame.pack(fill="x", padx=16, pady=(12, 6))
        
        legends = [
            ("●", PALETTE["success"], "100%"),
            ("◐", PALETTE["accent"], "50-99%"),
            ("○", PALETTE["muted"], "0-49%")
        ]
        
        for symbol, color, label in legends:
            tk.Label(legend_frame, text=symbol, font=f_small, 
                    bg=PALETTE["card"], fg=color).pack(side="left")
            tk.Label(legend_frame, text=label, font=f_small, 
                    bg=PALETTE["card"], fg=PALETTE["muted"]).pack(side="left", padx=(2, 12))
        
        # Calendar grid
        grid_frame = tk.Frame(history_card, bg=PALETTE["card"])
        grid_frame.pack(fill="x", padx=16, pady=(6, 16))
        
        for i, day in enumerate(["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]):
            tk.Label(grid_frame, text=day, font=("DejaVu Sans", 7), 
                    bg=PALETTE["card"], fg=PALETTE["muted"],
                    width=8).grid(row=0, column=i, padx=1, pady=(0, 4))
        
        dates = sorted(history.keys())
        weeks = []
        current_week = [None] * 7
        
        for date_str in dates:
            date_obj = dt.date.fromisoformat(date_str)
            weekday = date_obj.weekday()
            
            if weekday == 0 and any(x is not None for x in current_week):
                weeks.append(current_week)
                current_week = [None] * 7
            
            current_week[weekday] = history[date_str]
        
        if any(x is not None for x in current_week):
            weeks.append(current_week)
        
        for week_idx, week in enumerate(weeks):
            for day_idx, day_data in enumerate(week):
                if day_data:
                    percent = day_data["percent"]
                    
                    if percent >= 100:
                        bg_color = PALETTE["success"]
                        fg_color = "white"
                    elif percent >= 50:
                        bg_color = PALETTE["accent"]
                        fg_color = "white"
                    else:
                        bg_color = PALETTE["bar_bg"]
                        fg_color = PALETTE["muted"]
                    
                    date_obj = dt.date.fromisoformat(day_data["date"])
                    day_text = date_obj.strftime("%d")
                    
                    cell = tk.Frame(grid_frame, bg=bg_color, width=32, height=32)
                    cell.grid(row=week_idx + 1, column=day_idx, padx=2, pady=2)
                    cell.pack_propagate(False)
                    
                    tk.Label(cell, text=day_text, font=("DejaVu Sans", 8, "bold"),
                            bg=bg_color, fg=fg_color).pack(expand=True)
                    
                    def create_tooltip(widget, text):
                        tooltip = None
                        
                        def show_tooltip(event):
                            nonlocal tooltip
                            if tooltip:
                                return
                            x = widget.winfo_rootx() + 30
                            y = widget.winfo_rooty() + 30
                            
                            tooltip = tk.Toplevel(widget)
                            tooltip.wm_overrideredirect(True)
                            tooltip.wm_geometry(f"+{x}+{y}")
                            
                            label = tk.Label(tooltip, text=text, 
                                           justify="left",
                                           background="#333333", 
                                           foreground="white",
                                           relief="solid", borderwidth=1,
                                           font=("DejaVu Sans", 9),
                                           padx=8, pady=4)
                            label.pack()
                        
                        def hide_tooltip(event):
                            nonlocal tooltip
                            if tooltip:
                                tooltip.destroy()
                                tooltip = None
                        
                        widget.bind("<Enter>", show_tooltip)
                        widget.bind("<Leave>", hide_tooltip)
                    
                    items_text = "\n".join([f"{'✓' if item['done'] else '○'} {item['name']}" 
                                           for item in day_data["items"]])
                    tooltip_text = f"{date_obj.strftime('%A, %d %B')}\n{day_data['completed']}/{day_data['total']} completed\n\n{items_text}"
                    
                    create_tooltip(cell, tooltip_text)
                else:
                    cell = tk.Frame(grid_frame, bg=PALETTE["bg"], width=32, height=32)
                    cell.grid(row=week_idx + 1, column=day_idx, padx=2, pady=2)

    # ---- mastered view -----------------------------------------------------
    def build_mastered_view():
        """Build the mastered items view."""
        mastered = store.get_mastered_items()
        
        mastered_header = tk.Frame(body, bg=PALETTE["bg"])
        mastered_header.pack(fill="x", pady=(16, 6))
        
        tk.Label(mastered_header, text="Mastered Skills", font=f_section, 
                bg=PALETTE["bg"], fg=PALETTE["ink"]).pack(side="left")
        
        if mastered:
            tk.Label(mastered_header, text=f"{len(mastered)} skills mastered", 
                    font=f_small, bg=PALETTE["bg"], 
                    fg=PALETTE["success"]).pack(side="left", padx=(8, 0))
        
        mastered_card = tk.Frame(body, bg=PALETTE["card"], 
                               highlightthickness=1,
                               highlightbackground=PALETTE["line"])
        mastered_card.pack(fill="x")
        
        if not mastered:
            empty_hint(mastered_card, 
                      "No skills mastered yet.\n\n"
                      "Complete a habit for 21 consecutive days to master it!\n"
                      "Keep pushing — you're building lasting habits. 💪")
        else:
            for kind, item in mastered:
                item_row(mastered_card, kind, item, checkable=False)

    # ---- build sections ----------------------------------------------------
    def build_habits_schedule():
        """Build the main habits and schedule view."""
        # Habits section
        habits_header = tk.Frame(body, bg=PALETTE["bg"])
        habits_header.pack(fill="x", pady=(16, 6))
        
        tk.Label(habits_header, text="Active Habits", font=f_section, 
                bg=PALETTE["bg"], fg=PALETTE["ink"]).pack(side="left")
        
        active_habits = [item for item in store.data["habits"] if not item.get("mastered")]
        if active_habits:
            tk.Label(habits_header, text=f"{len(active_habits)} active", 
                    font=f_small, bg=PALETTE["bg"], 
                    fg=PALETTE["muted"]).pack(side="left", padx=(8, 0))
        
        habits_card = tk.Frame(body, bg=PALETTE["card"], 
                              highlightthickness=1,
                              highlightbackground=PALETTE["line"])
        habits_card.pack(fill="x")
        
        if not active_habits:
            empty_hint(habits_card, 
                      "No active habits. Add your first daily habit below\n"
                      "to start building better routines.\n\n"
                      "💡 Tip: Complete a habit for 21 days straight to master it!")
        
        for item in active_habits:
            item_row(habits_card, "habits", item, checkable=True, show_mastery=True)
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
            item_row(sched_card, "schedule", item, checkable=viewing_today, show_mastery=True)
        add_bar(sched_card, "schedule", with_time=True)

    def build_sections():
        for w in body.winfo_children():
            w.destroy()
        
        if current_view[0] == "habits":
            build_habits_schedule()
        elif current_view[0] == "mastered":
            build_mastered_view()
        elif current_view[0] == "history":
            build_history_view()

    def refresh_stats():
        tp = store.today_percent()
        dp = store.discipline_percent()
        mastered_count = len(store.get_mastered_items())
        
        today_value.config(text=f"{tp:.0f}%")
        disc_value.config(text=f"{dp:.0f}%")
        mastery_value.config(text=str(mastered_count))
        
        root.after(50, lambda: (
            draw_bar(today_bar, tp),
            draw_bar(disc_bar, dp, PALETTE["success"] if dp >= 80 else None)
        ))

    def rebuild():
        build_sections()
        refresh_stats()

    rebuild()
    root.after(200, refresh_stats)
    root.mainloop()


if __name__ == "__main__":
    run_app()