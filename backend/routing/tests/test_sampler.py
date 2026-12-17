"""Tests for checkpoint placement, per-segment ETA, and HOS rest insertion."""

from __future__ import annotations

import unittest
from datetime import datetime, timedelta

from routing.sampler import (
    _cumulative_miles,
    _cumulative_seconds,
    _interp,
    _round_to_hour,
    haversine_miles,
    sample_route,
)

# Near-straight northbound line at lon=0, five vertices 0.5 degrees apart (four gaps).
COORDS = [(0.0, 0.0), (0.0, 0.5), (0.0, 1.0), (0.0, 1.5), (0.0, 2.0)]
EQUAL_SECS = [900.0, 900.0, 900.0, 900.0]  # 15 min per gap, 3600 s total (no HOS stop)
DEP = datetime(2026, 1, 1, 8, 0, 0)


class Haversine(unittest.TestCase):
    def test_one_degree_of_latitude_is_about_69_miles(self) -> None:
        self.assertAlmostEqual(haversine_miles(0, 0, 0, 1), 69.1, delta=0.2)


class Sampling(unittest.TestCase):
    def setUp(self) -> None:
        self.total = _cumulative_miles(COORDS)[-1]

    def test_origin_and_destination_always_present(self) -> None:
        cps = sample_route(COORDS, EQUAL_SECS, 25, DEP).checkpoints
        self.assertEqual(cps[0].mile_marker, 0.0)
        self.assertAlmostEqual(cps[-1].mile_marker, self.total, places=6)

    def test_interior_spacing_equals_interval(self) -> None:
        cps = sample_route(COORDS, EQUAL_SECS, 25, DEP).checkpoints
        for a, b in zip(cps[:-2], cps[1:-1], strict=False):
            self.assertAlmostEqual(b.mile_marker - a.mile_marker, 25.0, places=6)

    def test_segment_miles_sum_exactly_to_route_length(self) -> None:
        cps = sample_route(COORDS, EQUAL_SECS, 25, DEP).checkpoints
        self.assertAlmostEqual(sum(c.segment_miles for c in cps), self.total, places=9)
        self.assertEqual(cps[-1].segment_miles, 0.0)

    def test_eta_monotonic_and_ends_at_total_duration(self) -> None:
        cps = sample_route(COORDS, EQUAL_SECS, 25, DEP).checkpoints
        self.assertEqual(cps[0].cumulative_seconds, 0.0)
        self.assertAlmostEqual(cps[-1].cumulative_seconds, 3600, places=6)
        self.assertEqual(cps[-1].eta, DEP + timedelta(seconds=3600))
        secs = [c.cumulative_seconds for c in cps]
        self.assertEqual(secs, sorted(secs))

    def test_short_route_is_origin_plus_destination(self) -> None:
        cps = sample_route(COORDS, EQUAL_SECS, 50_000, DEP).checkpoints
        self.assertEqual(len(cps), 2)


class PerSegmentEta(unittest.TestCase):
    def test_time_is_not_a_single_average_speed(self) -> None:
        coords = [(0.0, 0.0), (0.0, 0.5), (0.0, 1.0)]
        cum_mi = _cumulative_miles(coords)
        cum_s = _cumulative_seconds([3600.0, 600.0])  # slow segment, then fast
        _, _, t_mid = _interp(coords, cum_mi, cum_s, cum_mi[1])
        self.assertAlmostEqual(t_mid, 3600.0, places=6)
        average_speed_guess = 4200.0 * (cum_mi[1] / cum_mi[-1])
        self.assertNotAlmostEqual(t_mid, average_speed_guess, places=1)


class HoursOfService(unittest.TestCase):
    # One long ~690 mi segment driven at a steady speed, 15 hours of driving.
    LONG = [(0.0, 0.0), (0.0, 10.0)]
    FIFTEEN_H = [15 * 3600.0]

    def test_long_run_inserts_one_break_and_one_rest(self) -> None:
        route = sample_route(self.LONG, self.FIFTEEN_H, 100, DEP, apply_hos=True)
        kinds = [s.kind for s in route.rest_stops]
        self.assertEqual(kinds, ["break", "rest"])

    def test_rest_pushes_arrival_past_24_hours(self) -> None:
        route = sample_route(self.LONG, self.FIFTEEN_H, 100, DEP, apply_hos=True)
        # 15 h driving + 0.5 h break + 10 h rest = 25.5 h
        self.assertAlmostEqual(
            route.checkpoints[-1].cumulative_seconds, 25.5 * 3600, places=3
        )
        self.assertGreater(route.checkpoints[-1].cumulative_seconds, 24 * 3600)

    def test_hos_off_arrives_in_driving_time_only(self) -> None:
        route = sample_route(self.LONG, self.FIFTEEN_H, 100, DEP, apply_hos=False)
        self.assertAlmostEqual(
            route.checkpoints[-1].cumulative_seconds, 15 * 3600, places=3
        )
        self.assertEqual(route.rest_stops, [])

    def test_rest_stops_sit_between_origin_and_destination_in_order(self) -> None:
        route = sample_route(self.LONG, self.FIFTEEN_H, 100, DEP, apply_hos=True)
        brk, rest = route.rest_stops
        total = _cumulative_miles(self.LONG)[-1]
        self.assertTrue(0 < brk.mile_marker < rest.mile_marker < total)

    def test_checkpoint_after_rest_carries_both_stop_durations(self) -> None:
        route = sample_route(self.LONG, self.FIFTEEN_H, 50, DEP, apply_hos=True)
        after = next(c for c in route.checkpoints if c.driving_seconds > 11 * 3600)
        carried = after.cumulative_seconds - after.driving_seconds
        self.assertAlmostEqual(carried, 0.5 * 3600 + 10 * 3600, places=3)


class HourRounding(unittest.TestCase):
    def test_29_minutes_floors(self) -> None:
        self.assertEqual(
            _round_to_hour(datetime(2026, 1, 1, 8, 29)), datetime(2026, 1, 1, 8, 0)
        )

    def test_30_minutes_rounds_up(self) -> None:
        self.assertEqual(
            _round_to_hour(datetime(2026, 1, 1, 8, 30)), datetime(2026, 1, 1, 9, 0)
        )


class Guards(unittest.TestCase):
    def test_single_coordinate_rejected(self) -> None:
        with self.assertRaises(ValueError):
            sample_route([(0.0, 0.0)], [], 25, DEP)

    def test_segment_length_mismatch_rejected(self) -> None:
        with self.assertRaises(ValueError):
            sample_route(COORDS, [900.0, 900.0], 25, DEP)

    def test_non_positive_interval_rejected(self) -> None:
        with self.assertRaises(ValueError):
            sample_route(COORDS, EQUAL_SECS, 0, DEP)


if __name__ == "__main__":
    unittest.main()
