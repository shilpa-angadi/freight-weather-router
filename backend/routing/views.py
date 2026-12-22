"""HTTP endpoints. Thin layer: parse input, call the pure logic and providers,
shape the response. No business rules live here."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any

from rest_framework import status
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from . import plan as planning
from . import serializers
from .freight import DRY_VAN, FREIGHT_TYPES
from .plan import INTERVAL_CHOICES, ForecastWindowError, build_corridor
from .providers import (
    GeocodingError,
    OpenMeteoWeatherProvider,
    RoutingError,
    WeatherError,
    build_geocoder_and_router,
)


class HealthView(APIView):
    def get(self, request: Request) -> Response:
        return Response({"status": "ok"})


@dataclass
class PlanRequest:
    origin: str
    destination: str
    departure: datetime
    load_lb: float
    interval_miles: int
    freight_type: str
    apply_hos: bool


def _parse_request(data: dict[str, Any]) -> PlanRequest:
    origin = str(data.get("origin", "")).strip()
    destination = str(data.get("destination", "")).strip()
    if not origin or not destination:
        raise ValueError("Both origin and destination are required.")

    departure = planning.parse_departure(str(data.get("departure_time", "")))

    try:
        load_lb = float(data.get("load_lb", 0))
    except (TypeError, ValueError) as exc:
        raise ValueError("Load weight must be a number.") from exc
    if load_lb < 0:
        raise ValueError("Load weight cannot be negative.")

    try:
        interval_miles = int(data.get("interval_miles", 25))
    except (TypeError, ValueError) as exc:
        raise ValueError("Interval must be a whole number of miles.") from exc
    if interval_miles not in INTERVAL_CHOICES:
        raise ValueError(f"Interval must be one of {INTERVAL_CHOICES}.")

    freight_type = str(data.get("freight_type", DRY_VAN)).strip() or DRY_VAN
    if freight_type not in FREIGHT_TYPES:
        raise ValueError(f"Freight type must be one of {FREIGHT_TYPES}.")

    apply_hos = str(data.get("apply_hos", "true")).lower() not in ("false", "0", "no")

    return PlanRequest(
        origin=origin,
        destination=destination,
        departure=departure,
        load_lb=load_lb,
        interval_miles=interval_miles,
        freight_type=freight_type,
        apply_hos=apply_hos,
    )


# Each provider error maps to the HTTP status that tells the dispatcher what broke.
_ERROR_STATUS = {
    GeocodingError: status.HTTP_422_UNPROCESSABLE_ENTITY,
    RoutingError: status.HTTP_502_BAD_GATEWAY,
    WeatherError: status.HTTP_502_BAD_GATEWAY,
}


def _error(exc: Exception, code: int) -> Response:
    return Response({"error": str(exc)}, status=code)


class PlanView(APIView):
    def post(self, request: Request) -> Response:
        try:
            req = _parse_request(request.data)
        except (ValueError, ForecastWindowError) as exc:
            return _error(exc, status.HTTP_400_BAD_REQUEST)

        # Off-by-default diagnostics. ?debug=timing adds a per-stage breakdown to
        # the response; &fresh=1 additionally bypasses the caches so the numbers
        # reflect a cold start. Neither changes the normal response shape.
        debug_on = request.query_params.get("debug") == "timing"
        fresh = debug_on and request.query_params.get("fresh") == "1"
        geocoder, router = build_geocoder_and_router(cached=not fresh)
        weather = OpenMeteoWeatherProvider(use_cache=not fresh)
        debug: dict | None = {} if debug_on else None
        try:
            result = planning.plan(
                origin=req.origin,
                destination=req.destination,
                departure=req.departure,
                load_lb=req.load_lb,
                interval_miles=req.interval_miles,
                freight_type=req.freight_type,
                apply_hos=req.apply_hos,
                geocoder=geocoder,
                router=router,
                weather=weather,
                debug=debug,
            )
        except ForecastWindowError as exc:
            return _error(exc, status.HTTP_400_BAD_REQUEST)
        except (GeocodingError, RoutingError, WeatherError) as exc:
            return _error(exc, _ERROR_STATUS[type(exc)])
        payload = serializers.serialize_plan(result)
        if debug is not None:
            timings = debug.get("timings", {})
            payload = {
                **payload,
                "debug": {
                    "timings_s": {k: round(v, 3) for k, v in timings.items()},
                    "total_s": round(sum(timings.values()), 3),
                    "checkpoints": debug.get("checkpoints"),
                    "weather_requests": weather.request_count,
                    "cached": not fresh,
                },
            }
        return Response(payload)


class CorridorView(APIView):
    def get(self, request: Request) -> Response:
        try:
            req = _parse_request(request.query_params)
        except (ValueError, ForecastWindowError) as exc:
            return _error(exc, status.HTTP_400_BAD_REQUEST)

        geocoder, router = build_geocoder_and_router()
        weather = OpenMeteoWeatherProvider()
        try:
            result = planning.plan(
                origin=req.origin,
                destination=req.destination,
                departure=req.departure,
                load_lb=req.load_lb,
                interval_miles=req.interval_miles,
                freight_type=req.freight_type,
                apply_hos=req.apply_hos,
                geocoder=geocoder,
                router=router,
                weather=weather,
            )
            recommended = result.routes[result.recommended_index]
            corridor = build_corridor(recommended.coords, weather)
        except ForecastWindowError as exc:
            return _error(exc, status.HTTP_400_BAD_REQUEST)
        except (GeocodingError, RoutingError, WeatherError) as exc:
            return _error(exc, _ERROR_STATUS[type(exc)])
        return Response(serializers.serialize_corridor(corridor))
