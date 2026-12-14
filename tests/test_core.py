import random
import unittest
from itertools import pairwise

from headway_diff import clock, compare, seconds


class MetricsTests(unittest.TestCase):
    def test_service_time(self):
        self.assertEqual(seconds("7:02:05"), 25325)
        self.assertEqual(clock(seconds("25:35:00")), "25:35:00")
        self.assertEqual(seconds("24:01:00") - seconds("23:59:00"), 120)

    def test_bad_times(self):
        for value in ("7:05", "-1:00:00", "04:60:01", "24:01:60", "1:2:3", "", " 12:00:00"):
            with self.subTest(value=value), self.assertRaises(ValueError):
                seconds(value)

    def test_reject_invalid_data(self):
        for a, b, limit in [([], [], 1), ([0], [1], 0), ([-1], [], 60),
                            ([0.1], [1], 60), ([1], [360000], 60)]:
            with self.subTest(a=a, b=b), self.assertRaises(ValueError):
                compare(a, b, limit)

    def test_sorted_and_wait_weighted_by_interval(self):
        s = compare([0, 1], [1800, 0, 600])["after"]
        self.assertEqual(s["mean_wait_s"], 500)
        self.assertEqual(s["max_gap_s"], 1200)
        self.assertEqual(s["first"], "00:00:00")

    def test_same_count_but_gap_worse(self):
        result = compare([0, 600, 1200, 1800], [0, 1200, 1500, 1800])
        self.assertEqual(result["flags"], ["longer_gap"])
        self.assertEqual(result["long_gaps"][0]["prior_inside"], 1)
        self.assertEqual(result["long_gaps"][0]["prior_max_s"], 600)

    def test_existing_gap_not_new(self):
        result = compare([0, 1200, 1350], [0, 1200, 1350])
        self.assertFalse(result["flags"])
        self.assertFalse(result["long_gaps"][0]["worsened"])

    def test_gap_at_limit_passes(self):
        self.assertEqual(compare([0, 900], [0, 900])["long_gaps"], [])

    def test_service_extended_and_longer_gap_outside_old_span(self):
        result = compare([0, 300], [0, 300, 1800])
        self.assertFalse(result["flags"])
        self.assertIsNone(result["long_gaps"][0]["prior_max_s"])

    def test_singleton_and_no_service(self):
        r = compare([600], [])
        self.assertEqual(r["flags"], ["service_removed"])
        self.assertIsNone(r["before"]["mean_wait_s"])
        self.assertIsNone(r["after"]["last"])
        self.assertEqual(compare([], [600])["flags"], [])

    def test_service_bounds(self):
        self.assertEqual(compare([0, 90], [1, 89])["flags"], ["later_start", "earlier_end"])

    def test_duplicate_multiplicity(self):
        result = compare([10, 10], [10, 10, 10])
        self.assertEqual(result["added"], ["00:00:10"])
        self.assertEqual(result["flags"], ["new_coincidences"])
        self.assertEqual(result["after"]["max_gap_s"], 0)
        self.assertIsNone(result["after"]["mean_wait_s"])
        self.assertFalse(compare([10, 10], [10, 10])["flags"])

    def test_zero_span_does_not_define_an_overlapping_headway(self):
        gap = compare([100, 100], [0, 1800])["long_gaps"][0]
        self.assertIsNone(gap["prior_max_s"])
        self.assertFalse(gap["worsened"])

    def test_overlap_matches_brute_force(self):
        rng = random.Random(42)
        for _ in range(250):
            old = sorted(rng.choices(range(100), k=rng.randrange(18)))
            new = sorted(rng.choices(range(100), k=rng.randrange(2, 18)))
            result = compare(old, new, 3)
            for gap in result["long_gaps"]:
                a, b = seconds(gap["start"]), seconds(gap["end"])
                overlap = [y - x for x, y in pairwise(old) if max(a, x) < min(b, y)]
                self.assertEqual(gap["prior_max_s"], max(overlap, default=None))
                self.assertEqual(gap["prior_inside"], sum(a < t < b for t in old))
