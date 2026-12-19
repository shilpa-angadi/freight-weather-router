"""Shape domain objects into the JSON the frontend consumes. No logic here."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from .plan import Corridor, PlanResult
from .schema import RestStopOut, ScoredPoint, ScoredRoute


def _iso(when: datetime) -> str:
    return f"{when.isoformat()}Z"  # departures and ETAs are computed in naive UTC


def _checkpoint(point: ScoredPoint) -> dict[str, Any]:
    return {
        "index": point.index,
        "lat": round(point.lat, 5),
        "lon": round(point.lon, 5),
        "mile_marker": round(point.mile_marker, 1),
        "eta": _iso(point.eta),
        "lead_hours": round(point.lead_hours, 1),
        "low_confidence": point.low_confidence,
        "wind_mph": round(point.wind_mph, 1),
        "gust_mph": round(point.gust_mph, 1),
        "rain_in": round(point.rain_in, 3),
        "snow_in": round(point.snow_in, 3),
        "temp_f": round(point.temp_f, 1),
        "risk": point.level.label,
        "risk_score": int(point.level),
        "rule": point.rule,
        "advisories": point.advisories,
    }


def _rest_stop(stop: RestStopOut) -> dict[str, Any]:
    return {
        "kind": stop.kind,
        "lat": round(stop.lat, 5),
        "lon": round(stop.lon, 5),
        "mile_marker": round(stop.mile_marker, 1),
        "arrive": _iso(stop.arrive),
        "depart": _iso(stop.depart),
        "duration_seconds": stop.duration_seconds,
    }


def _route(route: ScoredRoute, recommended_index: int) -> dict[str, Any]:
    return {
        "index": route.index,
        "recommended": route.index == recommended_index,
        "truck_aware": route.truck_aware,
        "geometry": [[round(lon, 5), round(lat, 5)] for lon, lat in route.coords],
        "summary": {
            "distance_miles": round(route.distance_miles, 1),
            "duration_s": round(route.duration_s, 0),
            "severe_miles": round(route.severe_miles, 1),
            "high_miles": round(route.high_miles, 1),
            "avg_risk": round(route.avg_risk, 2),
            "drivable": route.drivable,
            "advisories": route.advisory_count,
        },
        "checkpoints": [_checkpoint(p) for p in route.points],
        "rest_stops": [_rest_stop(r) for r in route.rest_stops],
    }


def serialize_plan(result: PlanResult) -> dict[str, Any]:
    return {
        "routes": [_route(r, result.recommended_index) for r in result.routes],
        "recommended_index": result.recommended_index,
        "reason": result.reason,
        "departure_line": result.departure_line,
        "no_travel_headline": result.no_travel_headline,
        "departure": _iso(result.departure),
        "truck_aware": result.truck_aware,
        "route_count": len(result.routes),
    }


def serialize_corridor(corridor: Corridor) -> dict[str, Any]:
    return {
        "points": [[round(lon, 5), round(lat, 5)] for lon, lat in corridor.points],
        "hours": corridor.hours,
        "wind_mph": corridor.wind_mph,
        "rain_in": corridor.rain_in,
        "snow_in": corridor.snow_in,
    }
