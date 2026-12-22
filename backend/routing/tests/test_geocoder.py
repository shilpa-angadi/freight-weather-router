"""FallbackGeocoder: Open-Meteo first (keyless, no sleep), Nominatim as backup."""

from __future__ import annotations

import unittest

from routing.providers import FallbackGeocoder, GeocodeResult, GeocodingError


class FakeGeocoder:
    def __init__(self, result: GeocodeResult | None = None, *, fail: bool = False):
        self._result = result
        self._fail = fail
        self.calls = 0

    def geocode(self, address: str) -> GeocodeResult:
        self.calls += 1
        if self._fail or self._result is None:
            raise GeocodingError(f"no match for {address!r}")
        return self._result


class FallbackGeocoderTests(unittest.TestCase):
    def test_primary_wins_and_fallback_is_untouched(self) -> None:
        primary = FakeGeocoder(GeocodeResult(lon=-105.0, lat=39.7, label="primary"))
        fallback = FakeGeocoder(GeocodeResult(lon=0.0, lat=0.0, label="fallback"))
        geo = FallbackGeocoder(primary, fallback)

        result = geo.geocode("Denver, CO")

        self.assertEqual(result.label, "primary")
        self.assertEqual(primary.calls, 1)
        self.assertEqual(fallback.calls, 0)  # primary succeeded: no sleep tax paid

    def test_falls_back_when_primary_cannot_find_it(self) -> None:
        primary = FakeGeocoder(fail=True)
        fallback = FakeGeocoder(GeocodeResult(lon=-70.3, lat=43.7, label="fallback"))
        geo = FallbackGeocoder(primary, fallback)

        result = geo.geocode("123 Obscure St")

        self.assertEqual(result.label, "fallback")
        self.assertEqual(primary.calls, 1)
        self.assertEqual(fallback.calls, 1)

    def test_both_failing_raises(self) -> None:
        geo = FallbackGeocoder(FakeGeocoder(fail=True), FakeGeocoder(fail=True))
        with self.assertRaises(GeocodingError):
            geo.geocode("nowhere at all")


if __name__ == "__main__":
    unittest.main()
