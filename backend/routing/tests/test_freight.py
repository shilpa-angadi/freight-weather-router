"""Tests for freight-type advisories."""

from __future__ import annotations

import unittest

from routing.freight import DRY_VAN, FLATBED, REEFER, advisories
from routing.risk import Risk


class Flatbed(unittest.TestCase):
    def test_wind_at_moderate_warns_on_securement(self) -> None:
        notes = advisories(FLATBED, Risk.MODERATE, Risk.LOW, 50.0)
        self.assertIn("Check tarp and securement before this stretch.", notes[0])

    def test_rain_at_moderate_warns_on_exposure(self) -> None:
        notes = advisories(FLATBED, Risk.LOW, Risk.MODERATE, 50.0)
        self.assertTrue(any("exposed to rain" in n for n in notes))

    def test_calm_flatbed_has_no_advisory(self) -> None:
        self.assertEqual(advisories(FLATBED, Risk.LOW, Risk.LOW, 50.0), [])


class Reefer(unittest.TestCase):
    def test_cold_below_20f(self) -> None:
        self.assertEqual(
            advisories(REEFER, Risk.HIGH, Risk.HIGH, 10.0),
            ["Reefer unit under load in sustained cold."],
        )

    def test_hot_above_95f(self) -> None:
        self.assertEqual(
            advisories(REEFER, Risk.LOW, Risk.LOW, 100.0),
            ["Reefer unit under load in sustained heat."],
        )

    def test_mild_temperature_is_quiet(self) -> None:
        self.assertEqual(advisories(REEFER, Risk.LOW, Risk.LOW, 55.0), [])

    def test_missing_temperature_is_quiet(self) -> None:
        self.assertEqual(advisories(REEFER, Risk.LOW, Risk.LOW, None), [])


class DryVan(unittest.TestCase):
    def test_high_wind_warns_on_crosswinds(self) -> None:
        self.assertEqual(
            advisories(DRY_VAN, Risk.HIGH, Risk.LOW, 50.0),
            ["High-profile trailer in crosswinds."],
        )

    def test_moderate_wind_is_quiet_for_dry_van(self) -> None:
        self.assertEqual(advisories(DRY_VAN, Risk.MODERATE, Risk.LOW, 50.0), [])


if __name__ == "__main__":
    unittest.main()
