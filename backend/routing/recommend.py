"""The recommendation policy: why a route won, and what a later departure buys.

Pure. The mechanics of re-scoring at a later hour live in the orchestrator, which
passes in callables; this module decides which offset matters and phrases the
answer in time, not just distance (brief section 6).
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime, timedelta

from .risk import Risk
from .sampler import haversine_miles
from .schema import ScoredPoint, ScoredRoute

NEAR_MILES = 15.0
MAX_OFFSET_HOURS = 12


def format_hm(seconds: float) -> str:
    total = int(round(seconds / 60.0))
    hours, minutes = divmod(total, 60)
    if hours and minutes:
        return f"{hours}h {minutes:02d}m"
    if hours:
        return f"{hours}h"
    return f"{minutes}m"


def earliest_offset_clearing_severe(
    current_severe: float, rescore_severe: Callable[[int], float]
) -> tuple[int | None, float]:
    """Earliest +1..+12h offset that drops Severe miles to zero. If none clears,
    return the offset that reduces them most (or ``None`` if nothing helps)."""
    if current_severe <= 0:
        return 0, 0.0
    best_offset: int | None = None
    best_severe = current_severe
    for offset in range(1, MAX_OFFSET_HOURS + 1):
        severe = rescore_severe(offset)
        if severe <= 0:
            return offset, 0.0
        if severe < best_severe:
            best_offset, best_severe = offset, severe
    return best_offset, best_severe


def earliest_drivable_offset(rescore_drivable: Callable[[int], bool]) -> int | None:
    """Earliest +1..+12h offset at which the route has no No-Travel checkpoint."""
    for offset in range(1, MAX_OFFSET_HOURS + 1):
        if rescore_drivable(offset):
            return offset
    return None


def departure_line(
    departure: datetime, current_severe: float, rescore_severe: Callable[[int], float]
) -> str:
    if current_severe <= 0:
        return "No Severe miles at the planned departure time."
    offset, severe_after = earliest_offset_clearing_severe(
        current_severe, rescore_severe
    )
    if not offset:
        return (
            f"No departure in the next {MAX_OFFSET_HOURS} hours removes the "
            f"{current_severe:.0f} Severe miles."
        )
    later = (departure + timedelta(hours=offset)).strftime("%H:%M")
    now = departure.strftime("%H:%M")
    if severe_after <= 0:
        return (
            f"Departing {later} instead of {now} removes all Severe miles "
            f"(currently {current_severe:.0f})."
        )
    return (
        f"Departing {later} instead of {now} cuts Severe miles from "
        f"{current_severe:.0f} to {severe_after:.0f}."
    )


def no_travel_headline(
    departure: datetime, rescore_drivable: Callable[[int], bool]
) -> str:
    now = departure.strftime("%H:%M")
    offset = earliest_drivable_offset(rescore_drivable)
    if offset is None:
        return (
            f"This trip should not depart at {now}, and no departure in the next "
            f"{MAX_OFFSET_HOURS} hours clears it."
        )
    safe = (departure + timedelta(hours=offset)).strftime("%H:%M")
    return f"This trip should not depart at {now}. Earliest safe departure: {safe}."


def _driving_variable(point: ScoredPoint) -> str:
    if point.wind_level == point.level and point.level >= Risk.MODERATE:
        return f"wind is {point.wind_mph:.0f} mph"
    if point.rain_level == point.level and point.level >= Risk.MODERATE:
        return f"rain is {point.rain_in:.2f} in/hr"
    if point.snow_level == point.level and point.level >= Risk.MODERATE:
        return f"snow is {point.snow_in:.2f} in/hr"
    return point.level.label.lower()


def nearest_worse_point(
    recommended: ScoredRoute, fastest: ScoredRoute
) -> tuple[ScoredPoint, ScoredPoint] | None:
    """A stretch both routes cross where the fastest route is the riskier one.

    Returns ``(recommended_point, fastest_point)`` with the largest risk gap in
    the fastest route's disfavour, or ``None`` if no such shared stretch exists."""
    best: tuple[ScoredPoint, ScoredPoint] | None = None
    best_gap = 0
    for rec_pt in recommended.points:
        for fast_pt in fastest.points:
            if (
                haversine_miles(rec_pt.lon, rec_pt.lat, fast_pt.lon, fast_pt.lat)
                > NEAR_MILES
            ):
                continue
            gap = int(fast_pt.level) - int(rec_pt.level)
            if gap > best_gap:
                best, best_gap = (rec_pt, fast_pt), gap
    return best


def recommendation_reason(
    recommended: ScoredRoute, fastest: ScoredRoute, route_count: int
) -> str:
    if recommended.index == fastest.index:
        if route_count == 1:
            return (
                "Only one route was returned for this pair, so there is nothing to "
                f"compare it against. It carries {recommended.severe_miles:.0f} "
                "Severe miles."
            )
        return (
            f"Route {recommended.index + 1} is both the safest and the fastest of "
            f"the {route_count} options, with {recommended.severe_miles:.0f} Severe "
            "miles."
        )

    gap_seconds = recommended.duration_s - fastest.duration_s
    slower = format_hm(abs(gap_seconds))
    lead = f"Route {recommended.index + 1} is {slower} slower"
    if gap_seconds < 0:
        lead = f"Route {recommended.index + 1} is {slower} faster"
    lead += f" and has {recommended.severe_miles:.0f} Severe miles."

    pair = nearest_worse_point(recommended, fastest)
    if pair is None:
        return (
            f"{lead} Route {fastest.index + 1} is the fastest but carries "
            f"{fastest.severe_miles:.0f} Severe miles."
        )
    rec_pt, fast_pt = pair
    earlier = format_hm((rec_pt.eta - fast_pt.eta).total_seconds())
    return (
        f"{lead} Route {fastest.index + 1} is faster but reaches the same stretch "
        f"near mile {fast_pt.mile_marker:.0f} about {earlier} earlier, while "
        f"{_driving_variable(fast_pt)} ({fast_pt.level.label})."
    )
