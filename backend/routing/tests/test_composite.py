"""CompositeRouter: ORS primary, OSRM fill, then perpendicular via-points.

Covers the gap where a long corridor would otherwise yield fewer than the three
route options the brief asks for, and the case where an offset waypoint cannot
be routed and must be skipped without failing the whole plan.
"""

from __future__ import annotations

import unittest

from routing.providers import (
    CompositeRouter,
    GeocodeResult,
    RouteAlternative,
)

# A genuinely long corridor (Denver-ish to Chicago-ish): neither engine offers
# alternatives over 100 km, so only via-points can reach three routes.
ORIGIN = GeocodeResult(lon=-104.99, lat=39.74, label="origin")
DEST = GeocodeResult(lon=-87.63, lat=41.88, label="dest")


def _route(mid: tuple[float, float], *, truck: bool, dist: float) -> RouteAlternative:
    """A three-point route whose middle vertex is ``mid`` (what _distinct keys
    on), so routes through different via-points read as distinct corridors."""
    coords = [(ORIGIN.lon, ORIGIN.lat), mid, (DEST.lon, DEST.lat)]
    return RouteAlternative(
        coords=coords,
        segment_seconds=[3600.0, 3600.0],
        distance_m=dist,
        duration_s=7200.0,
        truck_aware=truck,
    )


class FakeProvider:
    """A routing provider that returns a fixed base set and, for via requests,
    either a route through the waypoint or None (unroutable)."""

    truck_aware = True

    def __init__(
        self,
        base: list[RouteAlternative],
        *,
        via_truck: bool = True,
        via_routes: bool = True,
    ) -> None:
        self._base = base
        self._via_truck = via_truck
        self._via_routes = via_routes
        self.via_calls: list[tuple[float, float]] = []

    def alternatives(self, origin, dest, load_lb, allow_alternatives=True):  # type: ignore[no-untyped-def]
        self.allow_alternatives_seen = allow_alternatives
        return list(self._base)

    def route_via(self, coords, load_lb):  # type: ignore[no-untyped-def]
        via = coords[1]
        self.via_calls.append(via)
        if not self._via_routes:
            return None
        # distance keyed off the waypoint so successive vias are distinct
        return _route(via, truck=self._via_truck, dist=1_000_000 + abs(via[1]) * 1000)


class CompositeRouterTests(unittest.TestCase):
    def test_long_corridor_reaches_three_via_waypoints(self) -> None:
        # ORS gives one truck route; OSRM gives nothing; via-points fill 2 more.
        primary = FakeProvider([_route((-96.0, 40.8), truck=True, dist=1_600_000)])
        filler = FakeProvider([])
        router = CompositeRouter(primary, filler)

        routes = router.alternatives(ORIGIN, DEST, load_lb=42000.0)

        self.assertEqual(len(routes), 3)
        self.assertTrue(primary.via_calls, "via-point routing should be attempted")
        # The two filled routes came from the truck-aware engine.
        self.assertTrue(all(r.truck_aware for r in routes))

    def test_via_routes_take_provider_truck_flag(self) -> None:
        # ORS cannot serve the via-points (None); OSRM can, and those are not
        # weight-restricted, so the filled routes must read truck_aware=False.
        primary = FakeProvider(
            [_route((-96.0, 40.8), truck=True, dist=1_600_000)], via_routes=False
        )
        filler = FakeProvider([], via_truck=False)
        router = CompositeRouter(primary, filler)

        routes = router.alternatives(ORIGIN, DEST, load_lb=42000.0)

        self.assertEqual(len(routes), 3)
        self.assertTrue(routes[0].truck_aware)  # the ORS base route
        self.assertFalse(routes[1].truck_aware)  # OSRM via fills
        self.assertFalse(routes[2].truck_aware)

    def test_concurrent_via_fill_order_is_deterministic(self) -> None:
        # Via-points are now routed concurrently; the filled routes must still
        # come back in a fixed waypoint order, so repeated runs are identical.
        def run() -> list[float]:
            primary = FakeProvider([_route((-96.0, 40.8), truck=True, dist=1_600_000)])
            router = CompositeRouter(primary, FakeProvider([]))
            return [r.distance_m for r in router.alternatives(ORIGIN, DEST, 42000.0)]

        first = run()
        self.assertEqual(len(first), 3)
        for _ in range(5):
            self.assertEqual(run(), first)  # stable across repeated concurrent runs

    def test_long_lane_skips_the_guaranteed_fail_ors_alternatives(self) -> None:
        # ORIGIN->DEST is ~1500 km: ORS cannot return alternatives, so the
        # composite must not even ask for them (saves a wasted ORS round-trip).
        primary = FakeProvider([_route((-96.0, 40.8), truck=True, dist=1_600_000)])
        CompositeRouter(primary, FakeProvider([])).alternatives(ORIGIN, DEST, 42000.0)
        self.assertFalse(primary.allow_alternatives_seen)

    def test_short_lane_still_requests_ors_alternatives(self) -> None:
        near = GeocodeResult(lon=-104.95, lat=39.70, label="near")  # ~5 km away
        primary = FakeProvider([_route((-104.97, 39.72), truck=True, dist=8000)])
        CompositeRouter(primary, FakeProvider([])).alternatives(ORIGIN, near, 42000.0)
        self.assertTrue(primary.allow_alternatives_seen)

    def test_unroutable_waypoints_are_skipped_not_fatal(self) -> None:
        # No engine can route any via-point: return what we have, no exception.
        primary = FakeProvider(
            [_route((-96.0, 40.8), truck=True, dist=1_600_000)], via_routes=False
        )
        filler = FakeProvider([], via_routes=False)
        router = CompositeRouter(primary, filler)

        routes = router.alternatives(ORIGIN, DEST, load_lb=42000.0)

        self.assertEqual(len(routes), 1)
        # Every candidate waypoint was tried before giving up.
        self.assertEqual(len(primary.via_calls), 4)
        self.assertEqual(len(filler.via_calls), 4)


if __name__ == "__main__":
    unittest.main()
