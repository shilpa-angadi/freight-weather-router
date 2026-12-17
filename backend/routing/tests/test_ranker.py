"""Tests for route summarisation and ranking."""

from __future__ import annotations

import unittest

from routing.ranker import (
    RouteSummary,
    ScoredCheckpoint,
    rank,
    recommended_index,
    summarize,
)
from routing.risk import Risk


def cp(level: Risk, miles: float) -> ScoredCheckpoint:
    return ScoredCheckpoint(level=level, segment_miles=miles)


class Summarize(unittest.TestCase):
    def test_counts_severe_and_high_miles(self) -> None:
        s = summarize(
            [cp(Risk.LOW, 10), cp(Risk.HIGH, 20), cp(Risk.SEVERE, 30), cp(Risk.LOW, 0)],
            distance_miles=60,
            duration_s=3600,
        )
        self.assertEqual(s.high_miles, 20)
        self.assertEqual(s.severe_miles, 30)
        self.assertTrue(s.drivable)

    def test_distance_weighted_average_risk(self) -> None:
        # 10 mi Low(0) + 30 mi Severe(3) => (0*10 + 3*30) / 40 = 2.25
        s = summarize(
            [cp(Risk.LOW, 10), cp(Risk.SEVERE, 30)], distance_miles=40, duration_s=1
        )
        self.assertAlmostEqual(s.avg_risk, 2.25, places=6)

    def test_no_travel_marks_not_drivable(self) -> None:
        s = summarize(
            [cp(Risk.LOW, 10), cp(Risk.NO_TRAVEL, 5)], distance_miles=15, duration_s=1
        )
        self.assertFalse(s.drivable)


class Ranking(unittest.TestCase):
    def test_strict_order_severe_then_high_then_avg_then_time(self) -> None:
        good = RouteSummary(
            100, 3600, severe_miles=0, high_miles=0, avg_risk=0.0, drivable=True
        )
        some_severe = RouteSummary(
            100, 3000, severe_miles=10, high_miles=0, avg_risk=1.0, drivable=True
        )
        some_high = RouteSummary(
            100, 3000, severe_miles=0, high_miles=10, avg_risk=0.5, drivable=True
        )
        order = rank([some_severe, some_high, good])
        self.assertEqual(order, [2, 1, 0])  # good, then high, then severe

    def test_no_travel_ranks_below_every_drivable_route(self) -> None:
        drivable_but_ugly = RouteSummary(
            100, 9999, severe_miles=90, high_miles=5, avg_risk=2.9, drivable=True
        )
        clean_but_blocked = RouteSummary(
            100, 100, severe_miles=0, high_miles=0, avg_risk=0.1, drivable=False
        )
        self.assertEqual(recommended_index([clean_but_blocked, drivable_but_ugly]), 1)

    def test_time_breaks_an_otherwise_perfect_tie(self) -> None:
        slow = RouteSummary(
            100, 7200, severe_miles=0, high_miles=0, avg_risk=0.0, drivable=True
        )
        fast = RouteSummary(
            100, 3600, severe_miles=0, high_miles=0, avg_risk=0.0, drivable=True
        )
        self.assertEqual(recommended_index([slow, fast]), 1)


if __name__ == "__main__":
    unittest.main()
