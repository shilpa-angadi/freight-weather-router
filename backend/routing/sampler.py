"""Checkpoint sampling, per-segment ETA, and Hours-of-Service rest insertion.

Pure functions, no I/O.

ETA model (README): we do not use a single average speed. Cumulative distance
(haversine over the geometry) and cumulative driving seconds (from the routing
API's per-segment durations) are built together, then interpolated within the one
segment a checkpoint falls in, so a checkpoint on slow road gets a later ETA than
the same distance along fast highway.

Hours of Service (README): a property-carrying driver is modelled under FMCSA
limits. A 30-minute break is inserted after 8 cumulative hours of driving; a
10-hour reset after 11 hours of driving or once the 14-hour on-duty window is
exhausted, whichever comes first; counters reset after the 10-hour rest. Every
checkpoint after an inserted stop carries that stop's duration, so a ~15-hour
Denver-Chicago run arrives over 24 hours out, not 15. Honest simplifications:
70-hour/8-day cycle, sleeper-berth splits, fuel and detention are not modelled,
and the driver starts with a full 11 and 14 available.

Severe-miles attribution (§6): each checkpoint owns the stretch to the next
checkpoint, so per-checkpoint miles sum exactly to route length; the destination
owns zero.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta

EARTH_RADIUS_MI = 3958.7613
_METERS_PER_MILE = 1609.344

# FMCSA property-carrying limits, in seconds.
BREAK_AFTER_DRIVING_S = 8 * 3600
BREAK_DURATION_S = 30 * 60
DRIVE_LIMIT_S = 11 * 3600
ON_DUTY_WINDOW_S = 14 * 3600
REST_DURATION_S = 10 * 3600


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
    driving_seconds: float
    cumulative_seconds: float  # driving time plus any HOS stops taken before here
    eta: datetime
    eta_hour: datetime
    segment_miles: float


@dataclass(frozen=True)
class RestStop:
    kind: str  # "break" (30 min) or "rest" (10 h)
    lon: float
    lat: float
    mile_marker: float
    arrive: datetime
    depart: datetime
    duration_seconds: float


@dataclass(frozen=True)
class SampledRoute:
    checkpoints: list[Checkpoint]
    rest_stops: list[RestStop]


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


def _interp(
    coords: Sequence[tuple[float, float]],
    cum_mi: list[float],
    cum_drive: list[float],
    target_mi: float,
) -> tuple[float, float, float]:
    """Return ``(lon, lat, driving_seconds)`` at ``target_mi`` miles along."""
    if target_mi <= 0:
        return coords[0][0], coords[0][1], cum_drive[0]
    if target_mi >= cum_mi[-1]:
        return coords[-1][0], coords[-1][1], cum_drive[-1]
    hi = next(i for i, d in enumerate(cum_mi) if d >= target_mi)
    lo = hi - 1
    span = cum_mi[hi] - cum_mi[lo]
    frac = 0.0 if span == 0 else (target_mi - cum_mi[lo]) / span
    lon = coords[lo][0] + frac * (coords[hi][0] - coords[lo][0])
    lat = coords[lo][1] + frac * (coords[hi][1] - coords[lo][1])
    seconds = cum_drive[lo] + frac * (cum_drive[hi] - cum_drive[lo])
    return lon, lat, seconds


def _mile_at_driving(
    cum_mi: list[float], cum_drive: list[float], target_drive: float
) -> float:
    """Inverse of the ETA interpolation: miles reached at a driving-second mark."""
    if target_drive <= 0:
        return 0.0
    if target_drive >= cum_drive[-1]:
        return cum_mi[-1]
    hi = next(i for i, s in enumerate(cum_drive) if s >= target_drive)
    lo = hi - 1
    span = cum_drive[hi] - cum_drive[lo]
    frac = 0.0 if span == 0 else (target_drive - cum_drive[lo]) / span
    return cum_mi[lo] + frac * (cum_mi[hi] - cum_mi[lo])


def _round_to_hour(when: datetime) -> datetime:
    floored = when.replace(minute=0, second=0, microsecond=0)
    return floored + timedelta(hours=1) if when.minute >= 30 else floored


def _hos_stops(total_driving_s: float) -> list[tuple[float, float, str]]:
    """Return inserted stops as ``(at_driving_seconds, duration_seconds, kind)``.

    ``at_driving_seconds`` is the driving-time mark where the stop occurs; the
    stop's wall-clock cost is added to every later checkpoint.
    """
    stops: list[tuple[float, float, str]] = []
    drive = since_break = since_reset = window = 0.0
    eps = 1e-6
    while drive < total_driving_s - eps:
        step = min(
            BREAK_AFTER_DRIVING_S - since_break,
            DRIVE_LIMIT_S - since_reset,
            ON_DUTY_WINDOW_S - window,
            total_driving_s - drive,
        )
        drive += step
        since_break += step
        since_reset += step
        window += step
        if drive >= total_driving_s - eps:
            break
        if since_reset >= DRIVE_LIMIT_S - eps or window >= ON_DUTY_WINDOW_S - eps:
            stops.append((drive, REST_DURATION_S, "rest"))
            since_break = since_reset = window = 0.0
        elif since_break >= BREAK_AFTER_DRIVING_S - eps:
            stops.append((drive, BREAK_DURATION_S, "break"))
            since_break = 0.0
            window += BREAK_DURATION_S
    return stops


def sample_route(
    coords: Sequence[tuple[float, float]],
    segment_seconds: Sequence[float],
    interval_miles: float,
    departure: datetime,
    apply_hos: bool = True,
) -> SampledRoute:
    """Place checkpoints every ``interval_miles`` plus origin and destination,
    with ETAs that account for per-segment speed and (optionally) HOS stops.

    ``segment_seconds[i]`` is the API's driving time from ``coords[i]`` to
    ``coords[i+1]``; its length must be ``len(coords) - 1``.
    """
    if len(coords) < 2:
        raise ValueError("A route needs at least two coordinates.")
    if len(segment_seconds) != len(coords) - 1:
        raise ValueError("segment_seconds must have one entry per coordinate gap.")
    if interval_miles <= 0:
        raise ValueError("interval_miles must be positive.")

    cum_mi = _cumulative_miles(coords)
    cum_drive = _cumulative_seconds(segment_seconds)
    total_miles = cum_mi[-1]

    stops = _hos_stops(cum_drive[-1]) if apply_hos else []

    def offset_before(drive_s: float) -> float:
        return sum(dur for at, dur, _ in stops if at < drive_s - 1e-6)

    marks: list[float] = []
    d = 0.0
    while d < total_miles:
        marks.append(d)
        d += interval_miles
    marks.append(total_miles)

    checkpoints: list[Checkpoint] = []
    for i, mile in enumerate(marks):
        lon, lat, drive_s = _interp(coords, cum_mi, cum_drive, mile)
        wall = drive_s + offset_before(drive_s)
        eta = departure + timedelta(seconds=wall)
        segment = marks[i + 1] - mile if i < len(marks) - 1 else 0.0
        checkpoints.append(
            Checkpoint(
                index=i,
                lon=lon,
                lat=lat,
                mile_marker=mile,
                driving_seconds=drive_s,
                cumulative_seconds=wall,
                eta=eta,
                eta_hour=_round_to_hour(eta),
                segment_miles=segment,
            )
        )

    rest_stops: list[RestStop] = []
    for at, dur, kind in stops:
        mile = _mile_at_driving(cum_mi, cum_drive, at)
        lon, lat, _ = _interp(coords, cum_mi, cum_drive, mile)
        arrive = departure + timedelta(seconds=at + offset_before(at))
        rest_stops.append(
            RestStop(
                kind=kind,
                lon=lon,
                lat=lat,
                mile_marker=mile,
                arrive=arrive,
                depart=arrive + timedelta(seconds=dur),
                duration_seconds=dur,
            )
        )

    return SampledRoute(checkpoints=checkpoints, rest_stops=rest_stops)


def meters_to_miles(meters: float) -> float:
    return meters / _METERS_PER_MILE
