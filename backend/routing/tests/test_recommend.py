"""Tests for the recommendation policy."""

from __future__ import annotations

import unittest
from datetime import datetime

from routing.recommend import (
    departure_line,
    earliest_offset_clearing_severe,
    format_hm,
    no_travel_headline,
    recommendation_reason,
)
from routing.risk import Risk
from routing.schema import ScoredPoint, ScoredRoute

DEP = datetime(2026, 1, 1, 0, 0, 0)


def point(
    index: int,
    lon: float,
    lat: float,
    mile: float,
    level: Risk,
    eta: datetime,
    wind: float = 0.0,
) -> ScoredPoint:
    return ScoredPoint(
        index=index,
        lon=lon,
        lat=lat,
        mile_marker=mile,
        segment_miles=10.0,
        eta=eta,
        eta_hour=eta,
        lead_hours=2.0,
        wind_mph=wind,
        gust_mph=wind,
        rain_in=0.0,
        snow_in=0.0,
        temp_f=50.0,
        level=level,
        rule="",
        wind_level=level,
        rain_level=Risk.LOW,
        snow_level=Risk.LOW,
    )


def route(
    index: int,
    dur: float,
    points: list[ScoredPoint],
    severe: float = 0.0,
    drivable: bool = True,
) -> ScoredRoute:
    return ScoredRoute(
        index=index,
        coords=[],
        points=points,
        rest_stops=[],
        distance_miles=500.0,
        duration_s=dur,
        severe_miles=severe,
        high_miles=0.0,
        avg_risk=0.0,
        drivable=drivable,
        advisory_count=0,
        truck_aware=False,
    )


class FormatHm(unittest.TestCase):
    def test_hours_and_minutes(self) -> None:
        self.assertEqual(format_hm(6000), "1h 40m")

    def test_whole_hours(self) -> None:
        self.assertEqual(format_hm(3600), "1h")

    def test_minutes_only(self) -> None:
        self.assertEqual(format_hm(2400), "40m")


class DepartureAdvice(unittest.TestCase):
    def test_earliest_offset_that_clears_severe(self) -> None:
        offset, after = earliest_offset_clearing_severe(
            42.0, lambda off: 0.0 if off >= 3 else 42.0
        )
        self.assertEqual((offset, after), (3, 0.0))

    def test_line_matches_brief_phrasing(self) -> None:
        line = departure_line(DEP, 42.0, lambda off: 0.0 if off >= 3 else 42.0)
        self.assertEqual(
            line,
            "Departing 03:00 instead of 00:00 removes all Severe miles (currently 42).",
        )

    def test_already_clear(self) -> None:
        self.assertIn("No Severe miles", departure_line(DEP, 0.0, lambda off: 0.0))

    def test_partial_reduction_when_never_clears(self) -> None:
        line = departure_line(DEP, 42.0, lambda off: 20.0 if off >= 2 else 42.0)
        self.assertIn("cuts Severe miles from 42 to 20", line)


class NoTravel(unittest.TestCase):
    def test_headline_matches_brief_phrasing(self) -> None:
        line = no_travel_headline(DEP, lambda off: off >= 5)
        self.assertEqual(
            line,
            "This trip should not depart at 00:00. Earliest safe departure: 05:00.",
        )

    def test_headline_when_nothing_clears(self) -> None:
        self.assertIn(
            "no departure in the next", no_travel_headline(DEP, lambda off: False)
        )


class Reason(unittest.TestCase):
    def test_slower_but_safer_names_the_time_and_place(self) -> None:
        fast_pt = point(
            5, -96.0, 40.0, 310.0, Risk.SEVERE, datetime(2026, 1, 1, 8, 0), wind=47.0
        )
        rec_pt = point(
            5, -96.0, 40.0, 308.0, Risk.LOW, datetime(2026, 1, 1, 10, 0), wind=10.0
        )
        fast = route(0, 50000.0, [fast_pt], severe=42.0)
        rec = route(1, 56000.0, [rec_pt], severe=0.0)
        reason = recommendation_reason(rec, fast, route_count=2)
        self.assertIn("Route 2 is 1h 40m slower and has 0 Severe miles.", reason)
        self.assertIn("near mile 310 about 2h earlier", reason)
        self.assertIn("wind is 47 mph (Severe)", reason)

    def test_recommended_is_also_fastest(self) -> None:
        pt = point(0, -96.0, 40.0, 0.0, Risk.LOW, DEP)
        r = route(0, 40000.0, [pt])
        reason = recommendation_reason(r, r, route_count=3)
        self.assertIn("both the safest and the fastest", reason)

    def test_single_route_has_nothing_to_compare(self) -> None:
        pt = point(0, -96.0, 40.0, 0.0, Risk.LOW, DEP)
        r = route(0, 40000.0, [pt])
        self.assertIn("Only one route", recommendation_reason(r, r, route_count=1))

    def test_no_shared_stretch_falls_back_without_fabricating(self) -> None:
        fast = route(
            0, 50000.0, [point(0, -90.0, 30.0, 0.0, Risk.SEVERE, DEP)], severe=20.0
        )
        rec = route(1, 56000.0, [point(0, -100.0, 45.0, 0.0, Risk.LOW, DEP)])
        reason = recommendation_reason(rec, fast, route_count=2)
        self.assertIn("is the fastest but carries 20 Severe miles", reason)
        self.assertNotIn("same stretch", reason)


if __name__ == "__main__":
    unittest.main()
