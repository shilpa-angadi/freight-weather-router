"""End-to-end planning tests with injected fake providers (no network).

Covers the section 10 edge cases: fewer than three alternatives, a route shorter
than one interval, a departure outside the forecast window, zero load weight, a
No-Travel route, and provider failures surfaced rather than swallowed.
"""

from __future__ import annotations

import unittest
from datetime import datetime, timedelta

from routing.plan import ForecastWindowError, plan
from routing.providers import (
    GeocodeResult,
    GeocodingError,
    HourlySeries,
    RouteAlternative,
    RoutingError,
)

BASE = datetime(2026, 1, 1, 0, 0, 0)
HORIZON = 72


def series_with(wind_by_hour: list[float]) -> HourlySeries:
    hours = [(BASE + timedelta(hours=h)).isoformat() for h in range(HORIZON)]
    return HourlySeries(
        time=hours,
        wind_mph=list(wind_by_hour),
        gust_mph=list(wind_by_hour),
        precip_in=[0.0] * HORIZON,
        snow_in=[0.0] * HORIZON,
        temp_f=[50.0] * HORIZON,
    )


class FakeGeocoder:
    def __init__(self, fail: bool = False) -> None:
        self.fail = fail
        self._pins = {"A": (-104.0, 39.7), "B": (-96.0, 41.0)}

    def geocode(self, address: str) -> GeocodeResult:
        if self.fail:
            raise GeocodingError(f"Address not found: '{address}'.")
        lon, lat = self._pins.get(address, (-100.0, 40.0))
        return GeocodeResult(lon=lon, lat=lat, label=address)


class FakeRouter:
    name = "Fake"
    truck_aware = True

    def __init__(self, routes: list[RouteAlternative], fail: bool = False) -> None:
        self._routes = routes
        self.fail = fail

    def alternatives(self, origin, dest, load_lb):  # type: ignore[no-untyped-def]
        if self.fail:
            raise RoutingError("Routing provider failed.")
        return self._routes


class FakeWeather:
    """Every coordinate gets the same hourly series, so scenarios are controlled
    purely by the wind-by-hour list."""

    def __init__(self, wind_by_hour: list[float]) -> None:
        self._wind = wind_by_hour

    def hourly(self, coords):  # type: ignore[no-untyped-def]
        return [series_with(self._wind) for _ in coords]


def long_route() -> RouteAlternative:
    # ~420 mi west-to-east near latitude 40, one hour per ~47 mi segment.
    coords = [(-104.0 + 0.1 * i, 40.0) for i in range(90)]
    seg = [600.0] * (len(coords) - 1)  # 10 min each, keeps it inside the window
    return RouteAlternative(
        coords=coords, segment_seconds=seg, distance_m=676_000, duration_s=sum(seg)
    )


def short_route() -> RouteAlternative:
    coords = [(-104.0, 40.0), (-103.97, 40.0)]  # ~1.6 mi
    return RouteAlternative(
        coords=coords, segment_seconds=[120.0], distance_m=2575, duration_s=120.0
    )


def run(
    router: FakeRouter,
    weather: FakeWeather,
    *,
    load_lb=42000.0,
    interval=50,
    departure=BASE,
    geocoder=None,
):
    return plan(
        origin="A",
        destination="B",
        departure=departure,
        load_lb=load_lb,
        interval_miles=interval,
        freight_type="dry_van",
        apply_hos=True,
        geocoder=geocoder or FakeGeocoder(),
        router=router,
        weather=weather,
    )


class Alternatives(unittest.TestCase):
    def test_fewer_than_three_is_reported_not_faked(self) -> None:
        result = run(FakeRouter([long_route()]), FakeWeather([5.0] * HORIZON))
        self.assertEqual(len(result.routes), 1)
        self.assertIn("Only one route", result.reason)


class ShortRoute(unittest.TestCase):
    def test_route_under_one_interval_is_origin_plus_destination(self) -> None:
        result = run(
            FakeRouter([short_route()]), FakeWeather([5.0] * HORIZON), interval=50
        )
        self.assertEqual(len(result.routes[0].points), 2)


class ForecastWindow(unittest.TestCase):
    def test_departure_before_window_is_rejected(self) -> None:
        with self.assertRaises(ForecastWindowError):
            run(
                FakeRouter([long_route()]),
                FakeWeather([5.0] * HORIZON),
                departure=BASE - timedelta(hours=2),
            )

    def test_departure_beyond_window_is_rejected(self) -> None:
        with self.assertRaises(ForecastWindowError):
            run(
                FakeRouter([long_route()]),
                FakeWeather([5.0] * HORIZON),
                departure=BASE + timedelta(hours=80),
            )


class LoadOverride(unittest.TestCase):
    def test_zero_load_keeps_severe_and_does_not_escalate_to_no_travel(self) -> None:
        # 50 mph wind is Severe; the 45-54 + load>30k No-Travel override
        # must not fire at zero load.
        result = run(
            FakeRouter([long_route()]), FakeWeather([50.0] * HORIZON), load_lb=0.0
        )
        self.assertTrue(result.routes[0].drivable)
        self.assertGreater(result.routes[0].severe_miles, 0.0)

    def test_heavy_load_in_same_wind_becomes_no_travel(self) -> None:
        result = run(
            FakeRouter([long_route()]), FakeWeather([50.0] * HORIZON), load_lb=42000.0
        )
        self.assertFalse(result.routes[0].drivable)
        self.assertIsNotNone(result.no_travel_headline)


class DepartureAdvice(unittest.TestCase):
    def test_later_departure_clears_severe(self) -> None:
        # Severe for the first 3 forecast hours, calm after: a later
        # departure should clear it.
        wind = [50.0 if h < 3 else 5.0 for h in range(HORIZON)]
        result = run(
            FakeRouter([short_route()]), FakeWeather(wind), load_lb=0.0, interval=50
        )
        self.assertIn("removes all Severe miles", result.departure_line)


class ProviderFailures(unittest.TestCase):
    def test_geocode_failure_propagates(self) -> None:
        with self.assertRaises(GeocodingError):
            run(
                FakeRouter([long_route()]),
                FakeWeather([5.0] * HORIZON),
                geocoder=FakeGeocoder(fail=True),
            )

    def test_routing_failure_propagates(self) -> None:
        with self.assertRaises(RoutingError):
            run(FakeRouter([], fail=True), FakeWeather([5.0] * HORIZON))


if __name__ == "__main__":
    unittest.main()
