import unittest
from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from headway_diff import seconds
from headway_diff.sources import load_pair


class FeedTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.feed = self.root / "feed"
        self.feed.mkdir()
        self.opts = dict(day=date(2026, 1, 5), route="17", stop="A")
        self.write("trips", "route_id,service_id,trip_id,direction_id\n"
                   "17,W,t1,0\n17,H,t2,0\n17,W,t3,1\n18,W,t4,0\n")
        self.write("stop_times", "trip_id,stop_id,departure_time,pickup_type\n"
                   "t1,A,23:50:00,0\nt1,B,24:00:00,\nt1,A,24:10:00,0\n"
                   "t2,A,09:00:00,0\nt3,A,08:00:00,1\nt4,A,10:00:00,0\n")
        self.write("calendar", "service_id,monday,tuesday,wednesday,thursday,friday,saturday,sunday,"
                   "start_date,end_date\nW,1,1,1,1,1,0,0,20260105,20260201\n")

    def write(self, name, text):
        (self.feed / (name + ".txt")).write_text(text, encoding="utf-8-sig")

    def read(self, **opts):
        return load_pair(self.feed, self.feed, **(self.opts | opts))[0]

    def test_zip_directory_loop_pickup_and_midnight(self):
        zip_path = self.root / "sample.zip"
        with ZipFile(zip_path, "w") as z:
            for f in self.feed.iterdir():
                z.write(f, f.name)
        both = load_pair(self.feed, zip_path, **self.opts)
        self.assertEqual(both, ([seconds("23:50:00"), seconds("24:10:00")],) * 2)

    def test_outside_calendar(self):
        self.assertEqual(self.read(day=date(2026, 1, 4)), [])
        self.assertEqual(self.read(day=date(2026, 1, 11)), [])
        self.assertEqual(self.read(day=date(2026, 2, 2)), [])

    def test_calendar_exceptions_and_dates_only(self):
        self.write("calendar_dates", "service_id,date,exception_type\nW,20260105,2\nH,20260105,1\n")
        self.assertEqual(self.read(), [32400])
        (self.feed / "calendar.txt").unlink()
        self.assertEqual(self.read(), [32400])

    def test_missing_calendar(self):
        (self.feed / "calendar.txt").unlink()
        with self.assertRaisesRegex(ValueError, "calendar"):
            self.read()

    def test_mixed_directions(self):
        self.write("stop_times", "trip_id,stop_id,departure_time\nt1,A,10:00:00\nt3,A,08:00:00\n")
        with self.assertRaisesRegex(ValueError, "multiple directions"):
            self.read()
        self.assertEqual(self.read(direction="1"), [28800])

    def test_mismatched_direction_between_feeds(self):
        archive = self.root / "old.zip"
        with ZipFile(archive, "w") as z:
            for f in self.feed.iterdir():
                z.write(f, f.name)
        self.write("stop_times", "trip_id,stop_id,departure_time\nt3,A,08:00:00\n")
        with self.assertRaisesRegex(ValueError, "direction differs"):
            load_pair(archive, self.feed, **self.opts)

    def test_frequency_is_not_a_single_departure(self):
        self.write("frequencies", "trip_id\nt4\n")
        self.assertEqual(len(self.read()), 2)
        self.write("frequencies", "trip_id\nt1\n")
        with self.assertRaisesRegex(ValueError, "frequency"):
            self.read()

    def test_blank_time_and_conditional_boarding(self):
        for row in ("t1,A,,0", "t1,A,07:01:02,2"):
            self.write("stop_times", "trip_id,stop_id,departure_time,pickup_type\n" + row + "\n")
            with self.assertRaises(ValueError):
                self.read()

    def test_csv_bom_extra_fields_and_invalid_rows(self):
        file = self.root / "demo.csv"
        file.write_text('departure_time,description\n9:01:02,"A,B"\n', encoding="utf-8-sig")
        self.assertEqual(load_pair(file, file), ([32462], [32462]))
        with self.assertRaisesRegex(ValueError, "prefiltered"):
            load_pair(file, file, **self.opts)
        for text in ("other\n", "departure_time,departure_time\n", "departure_time\n01:01:01,extra\n"):
            file.write_text(text, encoding="utf-8")
            with self.assertRaises(ValueError):
                load_pair(file, file)
