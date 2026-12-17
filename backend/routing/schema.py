"""Internal scored structures shared across the planning pipeline.

Pure dataclasses: they depend only on the risk enum and the standard library, so
the ranker, the freight advisories and the recommendation policy can be unit
tested without touching a provider.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime

from .risk import Risk


@dataclass
class ScoredPoint:
    index: int
    lon: float
    lat: float
    mile_marker: float
    segment_miles: float  # stretch this checkpoint owns, to the next checkpoint
    eta: datetime
    eta_hour: datetime
    lead_hours: float  # eta minus now; the honest proxy for forecast confidence
    wind_mph: float
    gust_mph: float
    rain_in: float
    snow_in: float
    temp_f: float
    level: Risk
    rule: str
    wind_level: Risk
    rain_level: Risk
    snow_level: Risk
    advisories: list[str] = field(default_factory=list)

    @property
    def low_confidence(self) -> bool:
        return self.lead_hours > 24.0


@dataclass
class RestStopOut:
    kind: str
    lon: float
    lat: float
    mile_marker: float
    arrive: datetime
    depart: datetime
    duration_seconds: float


@dataclass
class ScoredRoute:
    index: int
    coords: list[tuple[float, float]]
    points: list[ScoredPoint]
    rest_stops: list[RestStopOut]
    distance_miles: float
    duration_s: float
    severe_miles: float
    high_miles: float
    avg_risk: float
    drivable: bool
    advisory_count: int
    truck_aware: bool
