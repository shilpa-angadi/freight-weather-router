"""Tests for the provider response parsers."""

from __future__ import annotations

import unittest

from routing.parsing import (
    distance_proportional_seconds,
    ors_segment_seconds,
    osrm_segment_seconds,
)


class Osrm(unittest.TestCase):
    def test_annotation_passes_through_one_per_gap(self) -> None:
        self.assertEqual(osrm_segment_seconds([10, 20, 30]), [10.0, 20.0, 30.0])


class Ors(unittest.TestCase):
    COORDS = [(0.0, 0.0), (0.0, 0.5), (0.0, 1.0), (0.0, 1.5)]  # three equal gaps

    def test_single_step_splits_by_distance(self) -> None:
        steps = [{"way_points": [0, 3], "duration": 300.0}]
        seg = ors_segment_seconds(self.COORDS, steps)
        self.assertEqual(len(seg), 3)
        self.assertAlmostEqual(sum(seg), 300.0, places=6)
        for s in seg:
            self.assertAlmostEqual(s, 100.0, places=3)  # equal gaps -> equal split

    def test_two_steps_land_in_their_own_gaps(self) -> None:
        steps = [
            {"way_points": [0, 1], "duration": 60.0},
            {"way_points": [1, 3], "duration": 240.0},
        ]
        seg = ors_segment_seconds(self.COORDS, steps)
        self.assertAlmostEqual(seg[0], 60.0, places=3)
        self.assertAlmostEqual(seg[1], 120.0, places=3)
        self.assertAlmostEqual(seg[2], 120.0, places=3)
        self.assertAlmostEqual(sum(seg), 300.0, places=6)

    def test_zero_length_step_is_ignored(self) -> None:
        steps = [{"way_points": [1, 1], "duration": 10.0}]
        self.assertEqual(ors_segment_seconds(self.COORDS, steps), [0.0, 0.0, 0.0])


class DistanceProportional(unittest.TestCase):
    COORDS = [(0.0, 0.0), (0.0, 0.5), (0.0, 1.5)]  # gaps 1:2 by length

    def test_splits_total_by_length(self) -> None:
        seg = distance_proportional_seconds(self.COORDS, 300.0)
        self.assertAlmostEqual(sum(seg), 300.0, places=6)
        self.assertAlmostEqual(seg[1] / seg[0], 2.0, places=3)

    def test_degenerate_route_is_zero(self) -> None:
        self.assertEqual(
            distance_proportional_seconds([(0.0, 0.0), (0.0, 0.0)], 300.0), [0.0]
        )


if __name__ == "__main__":
    unittest.main()
