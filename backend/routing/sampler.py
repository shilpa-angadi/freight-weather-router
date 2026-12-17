"""Checkpoint sampling and ETA interpolation along a route.

Pure functions, no I/O. Given a route's LineString geometry (GeoJSON order,
``(lon, lat)``) and the per-segment durations the routing API reports between
consecutive vertices, place a checkpoint every ``interval_miles`` and always keep
the origin and destination.

ETA model (stated in the README): we do **not** use a single average speed. We
build cumulative distance (haversine over the geometry) and cumulative seconds
(from the API's per-segment durations) together, then interpolate within the one
segment a checkpoint falls in. So a checkpoint on slow city road gets a later ETA
than a point the same distance along fast highway, which is the point of sampling
weather at arrival time.

Segment attribution for "severe miles" (§6): each checkpoint owns the stretch of
road from itself to the next checkpoint, so the per-checkpoint miles sum exactly
to the route length. The destination owns zero (it has no next stretch).
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta

EARTH_RADIUS_MI = 3958.7613
_METERS_PER_MILE = 1609.344


def haversine_miles(lon1: float, lat1: float, lon2: float, lat2: float) -> float:
    rlat1, rlat2 = math.radians(lat1), math.radians(lat2)
    dlat = rlat2 - rlat1
    dlon = math.radians(lon2 - lon1)
    a = (
        math.sin(dlat / 2) ** 2
        + math.cos(rlat1) * math.cos(rlat2) * math.sin(dlon / 2) ** 2
    )
    return 2 * EARTH_RADIUS_MI * math.asin(math.sqrt(a))


@dataclass(frozen=True)
class Checkpoint:
    index: int
    lon: float
    lat: float
    mile_marker: float
    cumulative_seconds: float
    eta: datetime
    eta_hour: datetime
    segment_miles: float


def _cumulative_miles(coords: Sequence[tuple[float, float]]) -> list[float]:
    acc = [0.0]
    for (lon1, lat1), (lon2, lat2) in zip(coords, coords[1:], strict=False):
        acc.append(acc[-1] + haversine_miles(lon1, lat1, lon2, lat2))
    return acc


def _cumulative_seconds(segment_seconds: Sequence[float]) -> list[float]:
    acc = [0.0]
    for s in segment_seconds:
        acc.append(acc[-1] + s)
    return acc


def _locate(
    coords: Sequence[tuple[float, float]],
    cum_mi: list[float],
    cum_s: list[float],
    target_mi: float,
) -> tuple[float, float, float]:
    """Return ``(lon, lat, cumulative_seconds)`` at ``target_mi`` miles along the
    geometry, interpolating position and time within the bracketing segment."""
    if target_mi <= 0:
        return coords[0][0], coords[0][1], cum_s[0]
    if target_mi >= cum_mi[-1]:
        return coords[-1][0], coords[-1][1], cum_s[-1]
    hi = next(i for i, d in enumerate(cum_mi) if d >= target_mi)
    lo = hi - 1
    span = cum_mi[hi] - cum_mi[lo]
    frac = 0.0 if span == 0 else (target_mi - cum_mi[lo]) / span
    lon = coords[lo][0] + frac * (coords[hi][0] - coords[lo][0])
    lat = coords[lo][1] + frac * (coords[hi][1] - coords[lo][1])
    seconds = cum_s[lo] + frac * (cum_s[hi] - cum_s[lo])
    return lon, lat, seconds


def _round_to_hour(when: datetime) -> datetime:
    floored = when.replace(minute=0, second=0, microsecond=0)
    return floored + timedelta(hours=1) if when.minute >= 30 else floored


def sample_route(
    coords: Sequence[tuple[float, float]],
    segment_seconds: Sequence[float],
    interval_miles: float,
    departure: datetime,
) -> list[Checkpoint]:
    """Place checkpoints every ``interval_miles`` plus origin and destination.

    ``segment_seconds[i]`` is the API's travel time from ``coords[i]`` to
    ``coords[i+1]``; its length must be ``len(coords) - 1``.
    """
    if len(coords) < 2:
        raise ValueError("A route needs at least two coordinates.")
    if len(segment_seconds) != len(coords) - 1:
        raise ValueError("segment_seconds must have one entry per coordinate gap.")
    if interval_miles <= 0:
        raise ValueError("interval_miles must be positive.")

    cum_mi = _cumulative_miles(coords)
    cum_s = _cumulative_seconds(segment_seconds)
    total_miles = cum_mi[-1]

    marks: list[float] = []
    d = 0.0
    while d < total_miles:
        marks.append(d)
        d += interval_miles
    marks.append(total_miles)  # always include the destination

    checkpoints: list[Checkpoint] = []
    for i, mile in enumerate(marks):
        lon, lat, seconds = _locate(coords, cum_mi, cum_s, mile)
        eta = departure + timedelta(seconds=seconds)
        segment = marks[i + 1] - mile if i < len(marks) - 1 else 0.0
        checkpoints.append(
            Checkpoint(
                index=i,
                lon=lon,
                lat=lat,
                mile_marker=mile,
                cumulative_seconds=seconds,
                eta=eta,
                eta_hour=_round_to_hour(eta),
                segment_miles=segment,
            )
        )
    return checkpoints


def meters_to_miles(meters: float) -> float:
    return meters / _METERS_PER_MILE
