"""Route ranking. Pure functions, no I/O.

A route is summarised from its classified checkpoints, then the three routes are
ordered by a single lexicographic key. Lower is better on every component:

    (has_no_travel, severe_miles, high_miles, avg_risk, duration_s)

``has_no_travel`` comes first so that any route with a No Travel checkpoint ranks
below every route that has none, whatever its severe miles. Among comparable
routes the brief's order applies: fewest severe miles, then fewest high miles,
then lowest distance-weighted average risk, then shortest travel time.

"Severe miles" is the sum of each Severe checkpoint's owned segment (see
``sampler``); "high miles" is the same for High. Average risk is the
distance-weighted mean of the per-checkpoint level scores (Low=0 .. No Travel=4).
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from .risk import Risk


@dataclass(frozen=True)
class ScoredCheckpoint:
    level: Risk
    segment_miles: float


@dataclass(frozen=True)
class RouteSummary:
    distance_miles: float
    duration_s: float
    severe_miles: float
    high_miles: float
    avg_risk: float
    drivable: bool

    @property
    def sort_key(self) -> tuple[bool, float, float, float, float]:
        return (
            not self.drivable,
            self.severe_miles,
            self.high_miles,
            self.avg_risk,
            self.duration_s,
        )


def summarize(
    checkpoints: Sequence[ScoredCheckpoint], distance_miles: float, duration_s: float
) -> RouteSummary:
    severe = sum(c.segment_miles for c in checkpoints if c.level == Risk.SEVERE)
    high = sum(c.segment_miles for c in checkpoints if c.level == Risk.HIGH)
    total_miles = sum(c.segment_miles for c in checkpoints)
    if total_miles > 0:
        avg = sum(int(c.level) * c.segment_miles for c in checkpoints) / total_miles
    else:
        avg = 0.0
    drivable = all(c.level != Risk.NO_TRAVEL for c in checkpoints)
    return RouteSummary(distance_miles, duration_s, severe, high, avg, drivable)


def rank(summaries: Sequence[RouteSummary]) -> list[int]:
    """Return route indices best-first."""
    return sorted(range(len(summaries)), key=lambda i: summaries[i].sort_key)


def recommended_index(summaries: Sequence[RouteSummary]) -> int:
    return rank(summaries)[0]
