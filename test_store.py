import datetime as dt, os, tempfile, unittest
import habit_tracker as ht

def next_weekday(wd):
    """Most recent date (today or earlier) that falls on weekday wd."""
    d = dt.date.today()
    while d.weekday() != wd:
        d -= dt.timedelta(days=1)
    return d

class TestStore(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.store = ht.Store(os.path.join(self.tmp, "data.json"))

    def test_add_toggle_persist(self):
        h = self.store.add("habits", "Read 20 pages")
        self.assertTrue(self.store.toggle("habits", h["id"]))
        s2 = ht.Store(self.store.path)  # reload from disk
        self.assertTrue(s2.is_done(s2.data["habits"][0]))
        self.assertFalse(s2.toggle("habits", h["id"]))  # untoggle

    def test_day_scheduling(self):
        today = dt.date.today()
        wd = today.weekday()
        other = (wd + 1) % 7
        a = self.store.add("schedule", "Today item", "07:00", [wd])
        b = self.store.add("schedule", "Other day", "08:00", [other])
        self.assertTrue(self.store.is_scheduled(a, today))
        self.assertFalse(self.store.is_scheduled(b, today))
        # today's % only counts items scheduled today
        self.assertEqual(self.store.today_percent(), 0.0)
        self.store.toggle("schedule", a["id"])
        self.assertEqual(self.store.today_percent(), 100.0)

    def test_legacy_items_without_days_apply_every_day(self):
        h = self.store.add("habits", "Old")
        del h["days"]  # simulate data saved by the previous version
        for n in range(7):
            self.assertTrue(self.store.is_scheduled(h, dt.date.today() - dt.timedelta(days=n)))

    def test_add_rejects_empty_days_or_name(self):
        self.assertIsNone(self.store.add("schedule", "X", "07:00", []))
        self.assertIsNone(self.store.add("habits", "   "))

    def test_discipline_only_counts_scheduled_days(self):
        today = dt.date.today()
        wd = today.weekday()
        h = self.store.add("schedule", "Weekly", "09:00", [wd])
        h["created"] = (today - dt.timedelta(days=14)).isoformat()
        # scheduled 3 times in the window (14 days back incl today, weekly)
        h["done"] = [(today - dt.timedelta(days=7)).isoformat(), today.isoformat()]
        self.assertAlmostEqual(self.store.discipline_percent(), 100.0 * 2 / 3)

    def test_discipline_window_respects_creation(self):
        h = self.store.add("habits", "New today")
        self.store.toggle("habits", h["id"])
        self.assertEqual(self.store.discipline_percent(), 100.0)

    def test_streak_skips_unscheduled_days(self):
        today = dt.date.today()
        wd = today.weekday()
        h = self.store.add("schedule", "Weekly", "09:00", [wd])
        h["created"] = (today - dt.timedelta(days=21)).isoformat()
        h["done"] = [(today - dt.timedelta(days=n)).isoformat() for n in (7, 14, 21)]
        # today not done yet -> streak counts back from last scheduled day
        self.assertEqual(self.store.streak(h), 3)
        h["done"].append(today.isoformat())
        self.assertEqual(self.store.streak(h), 4)

    def test_streak_breaks_on_missed_scheduled_day(self):
        today = dt.date.today()
        wd = today.weekday()
        h = self.store.add("schedule", "Weekly", "09:00", [wd])
        h["created"] = (today - dt.timedelta(days=21)).isoformat()
        h["done"] = [today.isoformat(), (today - dt.timedelta(days=14)).isoformat()]
        self.assertEqual(self.store.streak(h), 1)  # missed 7 days ago

    def test_schedule_sorted_by_time(self):
        self.store.add("schedule", "Lunch", "13:00", [0])
        self.store.add("schedule", "Wake up", "06:30", [0])
        self.assertEqual([i["name"] for i in self.store.data["schedule"]],
                         ["Wake up", "Lunch"])

unittest.main()
