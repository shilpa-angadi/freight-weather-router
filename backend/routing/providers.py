"""External provider adapters behind small interfaces.

Two seams: ``RoutingProvider`` (OpenRouteService, truck-aware; OSRM, keyless
fallback) and ``WeatherProvider`` (Open-Meteo, batched and cached). Geocoding has
its own ``Geocoder`` seam (ORS or Nominatim). The HTTP lives here; the response
shaping is in ``parsing`` and stays pure. Errors are raised, never faked.
"""

from __future__ import annotations

import json
import time
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from typing import Protocol

from django.conf import settings
from django.core.cache import cache

from .parsing import ors_segment_seconds, osrm_segment_seconds

USER_AGENT = "weather-aware-truck-routing/1.0"
LB_TO_TONNES = 0.000453592
HOURLY_VARS = "wind_speed_10m,wind_gusts_10m,precipitation,snowfall,temperature_2m"


class ProviderError(RuntimeError):
    """Base for provider failures; carries a user-facing message."""


class GeocodingError(ProviderError):
    pass


class RoutingError(ProviderError):
    pass


class WeatherError(ProviderError):
    pass


@dataclass(frozen=True)
class GeocodeResult:
    lon: float
    lat: float
    label: str


@dataclass(frozen=True)
class RouteAlternative:
    coords: list[tuple[float, float]]
    segment_seconds: list[float]
    distance_m: float
    duration_s: float


@dataclass(frozen=True)
class HourlySeries:
    time: list[str]
    wind_mph: list[float]
    gust_mph: list[float]
    precip_in: list[float]
    snow_in: list[float]
    temp_f: list[float]


class Geocoder(Protocol):
    def geocode(self, address: str) -> GeocodeResult: ...


class RoutingProvider(Protocol):
    name: str
    truck_aware: bool

    def alternatives(
        self, origin: GeocodeResult, dest: GeocodeResult, load_lb: float
    ) -> list[RouteAlternative]: ...


class WeatherProvider(Protocol):
    def hourly(self, coords: Sequence[tuple[float, float]]) -> list[HourlySeries]: ...


# --- HTTP ----------------------------------------------------------------
def _request(
    url: str, *, data: bytes | None = None, headers: dict[str, str] | None = None
) -> dict:
    req = urllib.request.Request(
        url, data=data, headers={"User-Agent": USER_AGENT, **(headers or {})}
    )
    try:
        with urllib.request.urlopen(req, timeout=settings.HTTP_TIMEOUT) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:  # noqa: PERF203
        raise ProviderError(f"Upstream returned HTTP {exc.code}.") from exc
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
        raise ProviderError("Upstream request failed.") from exc


def _get(url: str, headers: dict[str, str] | None = None) -> dict:
    return _request(url, headers=headers)


def _post_json(url: str, body: dict, headers: dict[str, str] | None = None) -> dict:
    payload = json.dumps(body).encode("utf-8")
    merged = {"Content-Type": "application/json", **(headers or {})}
    return _request(url, data=payload, headers=merged)


# --- Geocoders -----------------------------------------------------------
class ORSGeocoder:
    def __init__(self, api_key: str) -> None:
        self._key = api_key

    def geocode(self, address: str) -> GeocodeResult:
        params = urllib.parse.urlencode(
            {"api_key": self._key, "text": address, "boundary.country": "US", "size": 1}
        )
        try:
            data = _get(f"https://api.openrouteservice.org/geocode/search?{params}")
        except ProviderError as exc:
            raise GeocodingError(f"Could not look up '{address}'.") from exc
        features = data.get("features") or []
        if not features:
            raise GeocodingError(f"Address not found: '{address}'.")
        lon, lat = features[0]["geometry"]["coordinates"]
        label = features[0].get("properties", {}).get("label", address)
        return GeocodeResult(lon=lon, lat=lat, label=label)


class NominatimGeocoder:
    def geocode(self, address: str) -> GeocodeResult:
        params = urllib.parse.urlencode(
            {"q": address, "format": "json", "countrycodes": "us", "limit": 1}
        )
        try:
            data = _get(f"https://nominatim.openstreetmap.org/search?{params}")
        except ProviderError as exc:
            raise GeocodingError(f"Could not look up '{address}'.") from exc
        time.sleep(1.0)  # Nominatim asks for at most one request per second
        if not data:
            raise GeocodingError(f"Address not found: '{address}'.")
        first = data[0]
        return GeocodeResult(
            lon=float(first["lon"]),
            lat=float(first["lat"]),
            label=first.get("display_name", address),
        )


# --- Routing providers ---------------------------------------------------
class ORSRoutingProvider:
    name = "OpenRouteService (driving-hgv)"
    truck_aware = True

    def __init__(self, api_key: str) -> None:
        self._key = api_key

    def alternatives(
        self, origin: GeocodeResult, dest: GeocodeResult, load_lb: float
    ) -> list[RouteAlternative]:
        body = {
            "coordinates": [[origin.lon, origin.lat], [dest.lon, dest.lat]],
            "alternative_routes": {
                "target_count": 3,
                "share_factor": 0.6,
                "weight_factor": 1.6,
            },
            "instructions": True,  # needed for per-step durations (see parsing)
            "options": {
                "profile_params": {"restrictions": {"weight": load_lb * LB_TO_TONNES}}
            },
        }
        try:
            data = _post_json(
                "https://api.openrouteservice.org/v2/directions/driving-hgv/geojson",
                body,
                headers={"Authorization": self._key},
            )
        except ProviderError as exc:
            raise RoutingError("Routing provider (ORS) failed.") from exc
        routes: list[RouteAlternative] = []
        for feature in data.get("features", []):
            coords = [(c[0], c[1]) for c in feature["geometry"]["coordinates"]]
            steps: list[dict] = []
            for seg in feature["properties"]["segments"]:
                steps.extend(seg.get("steps", []))
            summary = feature["properties"]["summary"]
            routes.append(
                RouteAlternative(
                    coords=coords,
                    segment_seconds=ors_segment_seconds(coords, steps),
                    distance_m=summary["distance"],
                    duration_s=summary["duration"],
                )
            )
        if not routes:
            raise RoutingError("No route found between those points.")
        return routes


class OSRMRoutingProvider:
    name = "OSRM (driving, keyless)"
    truck_aware = False

    def alternatives(
        self, origin: GeocodeResult, dest: GeocodeResult, load_lb: float
    ) -> list[RouteAlternative]:
        path = f"{origin.lon},{origin.lat};{dest.lon},{dest.lat}"
        query = urllib.parse.urlencode(
            {
                "alternatives": 3,
                "overview": "full",
                "geometries": "geojson",
                "annotations": "duration,distance",
                "steps": "false",
            }
        )
        try:
            data = _get(
                f"https://router.project-osrm.org/route/v1/driving/{path}?{query}"
            )
        except ProviderError as exc:
            raise RoutingError("Routing provider (OSRM) failed.") from exc
        if data.get("code") != "Ok" or not data.get("routes"):
            raise RoutingError("No route found between those points.")
        routes: list[RouteAlternative] = []
        for route in data["routes"]:
            coords = [(c[0], c[1]) for c in route["geometry"]["coordinates"]]
            durations: list[float] = []
            for leg in route["legs"]:
                durations.extend(leg["annotation"]["duration"])
            routes.append(
                RouteAlternative(
                    coords=coords,
                    segment_seconds=osrm_segment_seconds(durations),
                    distance_m=route["distance"],
                    duration_s=route["duration"],
                )
            )
        return routes


# --- Weather provider ----------------------------------------------------
class OpenMeteoWeatherProvider:
    BASE = "https://api.open-meteo.com/v1/forecast"
    BATCH = 100
    MAX_WORKERS = 4

    @staticmethod
    def _key(point: tuple[float, float]) -> str:
        return f"wx:{point[0]:.2f},{point[1]:.2f}"

    def hourly(self, coords: Sequence[tuple[float, float]]) -> list[HourlySeries]:
        rounded = [(round(lon, 2), round(lat, 2)) for lon, lat in coords]
        unique = list(dict.fromkeys(rounded))
        missing = [pt for pt in unique if cache.get(self._key(pt)) is None]
        batches = [
            missing[i : i + self.BATCH] for i in range(0, len(missing), self.BATCH)
        ]
        if batches:
            with ThreadPoolExecutor(max_workers=self.MAX_WORKERS) as pool:
                fetched = pool.map(self._fetch_batch, batches)
                for batch, series in zip(batches, fetched, strict=False):
                    for point, one in zip(batch, series, strict=False):
                        cache.set(self._key(point), one, settings.WEATHER_CACHE_TTL)
        out: list[HourlySeries] = []
        for point in rounded:
            series = cache.get(self._key(point))
            if series is None:
                raise WeatherError("Weather is unavailable for part of the corridor.")
            out.append(series)
        return out

    def _fetch_batch(self, batch: list[tuple[float, float]]) -> list[HourlySeries]:
        params = urllib.parse.urlencode(
            {
                "latitude": ",".join(f"{lat}" for _, lat in batch),
                "longitude": ",".join(f"{lon}" for lon, _ in batch),
                "hourly": HOURLY_VARS,
                "wind_speed_unit": "mph",
                "precipitation_unit": "inch",
                "temperature_unit": "fahrenheit",
                "forecast_days": 3,
                "timezone": "UTC",
            }
        )
        try:
            data = _get(f"{self.BASE}?{params}")
        except ProviderError as exc:
            raise WeatherError("Weather provider failed.") from exc
        items = data if isinstance(data, list) else [data]
        series: list[HourlySeries] = []
        for item in items:
            h = item["hourly"]
            series.append(
                HourlySeries(
                    time=h["time"],
                    wind_mph=h["wind_speed_10m"],
                    gust_mph=h["wind_gusts_10m"],
                    precip_in=h["precipitation"],
                    snow_in=h["snowfall"],
                    temp_f=h["temperature_2m"],
                )
            )
        return series


def build_geocoder_and_router() -> tuple[Geocoder, RoutingProvider]:
    """ORS when a key is configured, else the keyless OSRM + Nominatim pair."""
    key = settings.ORS_API_KEY
    if key:
        return ORSGeocoder(key), ORSRoutingProvider(key)
    return NominatimGeocoder(), OSRMRoutingProvider()
