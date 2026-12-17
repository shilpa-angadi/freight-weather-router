"""Boundary tests for the risk engine.

Every band edge named in the brief is pinned here, on both sides of the cut, so
a reviewer can read the inclusivity straight off the assertions.
"""

from __future__ import annotations

import unittest

from routing.risk import Risk, classify, rain_risk, snow_risk, wind_risk


class WindBoundaries(unittest.TestCase):
    def test_edges(self) -> None:
        self.assertEqual(wind_risk(24.9), Risk.LOW)
        self.assertEqual(wind_risk(25.0), Risk.MODERATE)
        self.assertEqual(wind_risk(34.9), Risk.MODERATE)
        self.assertEqual(wind_risk(35.0), Risk.HIGH)
        self.assertEqual(wind_risk(44.9), Risk.HIGH)
        self.assertEqual(wind_risk(45.0), Risk.SEVERE)
        self.assertEqual(wind_risk(54.9), Risk.SEVERE)
        self.assertEqual(wind_risk(55.0), Risk.NO_TRAVEL)


class RainBoundaries(unittest.TestCase):
    def test_edges(self) -> None:
        self.assertEqual(rain_risk(0.0999), Risk.LOW)
        self.assertEqual(rain_risk(0.10), Risk.MODERATE)
        self.assertEqual(rain_risk(0.249), Risk.MODERATE)
        self.assertEqual(rain_risk(0.25), Risk.HIGH)
        self.assertEqual(rain_risk(0.499), Risk.HIGH)
        self.assertEqual(rain_risk(0.50), Risk.SEVERE)
        self.assertEqual(rain_risk(1.00), Risk.SEVERE)
        self.assertEqual(rain_risk(1.0001), Risk.NO_TRAVEL)


class SnowBoundaries(unittest.TestCase):
    def test_edges(self) -> None:
        self.assertEqual(snow_risk(0.499), Risk.LOW)
        self.assertEqual(snow_risk(0.5), Risk.MODERATE)
        self.assertEqual(snow_risk(0.999), Risk.MODERATE)
        self.assertEqual(snow_risk(1.0), Risk.HIGH)
        self.assertEqual(snow_risk(1.999), Risk.HIGH)
        self.assertEqual(snow_risk(2.0), Risk.SEVERE)
        self.assertEqual(snow_risk(2.99), Risk.SEVERE)
        self.assertEqual(snow_risk(3.0), Risk.SEVERE)
        self.assertEqual(snow_risk(3.0001), Risk.NO_TRAVEL)


class BaseRisk(unittest.TestCase):
    def test_base_is_worst_of_the_three(self) -> None:
        # calm wind, moderate rain, high snow -> High
        self.assertEqual(classify(10, 0.15, 1.5, 1000).level, Risk.HIGH)

    def test_all_calm_is_low(self) -> None:
        self.assertEqual(classify(10, 0.0, 0.0, 50_000).level, Risk.LOW)


class LoadRules(unittest.TestCase):
    def test_wind_55_is_no_travel_for_any_load(self) -> None:
        self.assertEqual(classify(55, 0, 0, 1).level, Risk.NO_TRAVEL)

    def test_wind_severe_band_with_heavy_load_becomes_no_travel(self) -> None:
        # 50 mph is the Severe wind band; load over 30,000 -> No Travel
        self.assertEqual(classify(50, 0, 0, 30_001).level, Risk.NO_TRAVEL)

    def test_wind_severe_band_at_load_threshold_stays_severe(self) -> None:
        # exactly 30,000 is not "> 30,000"
        self.assertEqual(classify(50, 0, 0, 30_000).level, Risk.SEVERE)

    def test_wind_high_band_with_very_heavy_load_becomes_severe(self) -> None:
        # 40 mph is the High wind band; load over 40,000 -> Severe
        self.assertEqual(classify(40, 0, 0, 40_001).level, Risk.SEVERE)

    def test_wind_high_band_at_load_threshold_stays_high(self) -> None:
        self.assertEqual(classify(40, 0, 0, 40_000).level, Risk.HIGH)

    def test_override_never_lowers(self) -> None:
        # rain alone is Severe here; a light load must not pull it down
        self.assertEqual(classify(10, 0.60, 0, 1000).level, Risk.SEVERE)

    def test_rule_string_names_the_driver(self) -> None:
        self.assertIn("No Travel", classify(50, 0, 0, 30_001).rule)


if __name__ == "__main__":
    unittest.main()
