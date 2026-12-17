"""Weather risk classification for truck routing.

Pure functions, no I/O. Each threshold table is encoded exactly as given in the
brief. Boundary rule in one sentence: every band's lower bound is inclusive, and
the top "No Travel" cut is taken literally from the table, so a value that lands
on a round number belongs to the band that *starts* at it. The full numeric table
is in the README; the band edges are in the functions below.

Note the two different top cuts: wind's No Travel is ">= 55" (55 is No Travel),
while rain and snow are "> 1.00" and "> 3.0" (so 1.00 and 3.0 are still Severe).
These follow the table verbatim.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import IntEnum


class Risk(IntEnum):
    """Ordered risk levels. Higher is worse; the integer value doubles as the
    distance-weighting score used by the ranker."""

    LOW = 0
    MODERATE = 1
    HIGH = 2
    SEVERE = 3
    NO_TRAVEL = 4

    @property
    def label(self) -> str:
        return {
            Risk.LOW: "Low",
            Risk.MODERATE: "Moderate",
            Risk.HIGH: "High",
            Risk.SEVERE: "Severe",
            Risk.NO_TRAVEL: "No Travel",
        }[self]


def wind_risk(mph: float) -> Risk:
    if mph >= 55:
        return Risk.NO_TRAVEL
    if mph >= 45:
        return Risk.SEVERE
    if mph >= 35:
        return Risk.HIGH
    if mph >= 25:
        return Risk.MODERATE
    return Risk.LOW


def rain_risk(in_per_hr: float) -> Risk:
    if in_per_hr > 1.00:
        return Risk.NO_TRAVEL
    if in_per_hr >= 0.50:
        return Risk.SEVERE
    if in_per_hr >= 0.25:
        return Risk.HIGH
    if in_per_hr >= 0.10:
        return Risk.MODERATE
    return Risk.LOW


def snow_risk(in_per_hr: float) -> Risk:
    if in_per_hr > 3.0:
        return Risk.NO_TRAVEL
    if in_per_hr >= 2.0:
        return Risk.SEVERE
    if in_per_hr >= 1.0:
        return Risk.HIGH
    if in_per_hr >= 0.5:
        return Risk.MODERATE
    return Risk.LOW


@dataclass(frozen=True)
class Classification:
    """The risk level for a checkpoint and the single rule that produced it."""

    level: Risk
    rule: str


def classify(
    wind_mph: float, rain_in_hr: float, snow_in_hr: float, load_lb: float
) -> Classification:
    """Classify one checkpoint from its weather and the truck's load.

    The base level is the worst of wind, rain and snow. The load rules are then
    applied as an override that can only *raise* the level, never lower it.
    """
    factors = (
        (wind_risk(wind_mph), f"wind {wind_mph:g} mph"),
        (rain_risk(rain_in_hr), f"rain {rain_in_hr:g} in/hr"),
        (snow_risk(snow_in_hr), f"snow {snow_in_hr:g} in/hr"),
    )
    base_level, base_rule = max(factors, key=lambda f: f[0])
    best = Classification(base_level, f"{base_rule} ({base_level.label})")

    wl = wind_risk(wind_mph)
    if wl == Risk.NO_TRAVEL:
        best = _raise(
            best, Risk.NO_TRAVEL, f"wind {wind_mph:g} mph >= 55 (No Travel, any load)"
        )
    elif wl == Risk.SEVERE and load_lb > 30_000:
        best = _raise(
            best,
            Risk.NO_TRAVEL,
            f"wind {wind_mph:g} mph with load {load_lb:g} lb > 30,000 (No Travel)",
        )
    elif wl == Risk.HIGH and load_lb > 40_000:
        best = _raise(
            best,
            Risk.SEVERE,
            f"wind {wind_mph:g} mph with load {load_lb:g} lb > 40,000 (Severe)",
        )
    return best


def _raise(current: Classification, level: Risk, rule: str) -> Classification:
    """Return the override when it is strictly worse, else keep the current one."""
    if level > current.level:
        return Classification(level, rule)
    return current
