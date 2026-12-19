"""External provider adapters behind small interfaces.

Two seams: ``RoutingProvider`` (OpenRouteService, truck-aware; OSRM, keyless
fallback) and ``WeatherProvider`` (Open-Meteo, batched and cached). Geocoding has
its own ``Geocoder`` seam (ORS or Nominatim). The HTTP lives here; the response
shaping is in ``parsing`` and stays pure. Errors are raised, never faked.
"""

from __future__ import annotations

import hashlib
import json
import math
import time
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Protocol

from django.conf import settings
from django.core.cache import cache

from .parsing import (
    distance_proportional_seconds,
    ors_segment_seconds,
    osrm_segment_seconds,
)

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
    # Whether this route respected the truck profile and weight restriction.
    # ORS routes are truck-aware; OSRM fallback alternatives are not.
    truck_aware: bool = True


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
    # ORS migrated off api.openrouteservice.org (now HTTP 410) to HeiGIT.
    URL = "https://api.heigit.org/openrouteservice/v2/directions/driving-hgv/geojson"

    def __init__(self, api_key: str) -> None:
        self._key = api_key

    def alternatives(
        self, origin: GeocodeResult, dest: GeocodeResult, load_lb: float
    ) -> list[RouteAlternative]:
        base = {
            "coordinates": [[origin.lon, origin.lat], [dest.lon, dest.lat]],
            "instructions": True,  # needed for per-step durations (see parsing)
            "options": {
                # vehicle_type must be set for the weight restriction to apply
                "vehicle_type": "hgv",
                "profile_params": {"restrictions": {"weight": load_lb * LB_TO_TONNES}},
            },
        }
        with_alts = {
            **base,
            "alternative_routes": {
                "target_count": 3,
                "share_factor": 0.4,
                "weight_factor": 1.6,
            },
        }
        # ORS only returns alternative routes for trips under 100 km (error 2004
        # otherwise). Ask for alternatives first; on any failure fall back to the
        # single truck-aware route, which has no distance cap.
        try:
            data = self._post(with_alts)
        except RoutingError:
            data = self._post(base)
        routes = [self._to_route(f) for f in data.get("features", [])]
        if not routes:
            raise RoutingError("No route found between those points.")
        return routes

    def _post(self, body: dict) -> dict:
        try:
            return _post_json(self.URL, body, headers={"Authorization": self._key})
        except ProviderError as exc:
            raise RoutingError("Routing provider (ORS) failed.") from exc

    def route_via(
        self, coords: list[tuple[float, float]], load_lb: float
    ) -> RouteAlternative | None:
        """One truck-aware route through the given waypoints, or None if it
        cannot be routed (e.g. an offset waypoint lands off the network)."""
        body = {
            "coordinates": [[lon, lat] for lon, lat in coords],
            "instructions": True,
            "options": {
                "vehicle_type": "hgv",
                "profile_params": {"restrictions": {"weight": load_lb * LB_TO_TONNES}},
            },
        }
        try:
            data = self._post(body)
        except RoutingError:
            return None
        features = data.get("features", [])
        return self._to_route(features[0]) if features else None

    @staticmethod
    def _to_route(feature: dict) -> RouteAlternative:
        coords = [(c[0], c[1]) for c in feature["geometry"]["coordinates"]]
        steps: list[dict] = []
        for seg in feature["properties"]["segments"]:
            steps.extend(seg.get("steps", []))
        summary = feature["properties"]["summary"]
        seg_seconds = ors_segment_seconds(coords, steps)
        if sum(seg_seconds) <= 0:  # no usable step timing: fall back to distance
            seg_seconds = distance_proportional_seconds(coords, summary["duration"])
        return RouteAlternative(
            coords=coords,
            segment_seconds=seg_seconds,
            distance_m=summary["distance"],
            duration_s=summary["duration"],
        )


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
        return [self._to_route(r) for r in data["routes"]]

    def route_via(
        self, coords: list[tuple[float, float]], load_lb: float
    ) -> RouteAlternative | None:
        """One route through the given waypoints (not weight-restricted), or
        None if it cannot be routed."""
        path = ";".join(f"{lon},{lat}" for lon, lat in coords)
        query = urllib.parse.urlencode(
            {
                "alternatives": "false",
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
        except ProviderError:
            return None
        if data.get("code") != "Ok" or not data.get("routes"):
            return None
        return self._to_route(data["routes"][0])

    @staticmethod
    def _to_route(route: dict) -> RouteAlternative:
        coords = [(c[0], c[1]) for c in route["geometry"]["coordinates"]]
        durations: list[float] = []
        for leg in route["legs"]:
            durations.extend(leg["annotation"]["duration"])
        return RouteAlternative(
            coords=coords,
            segment_seconds=osrm_segment_seconds(durations),
            distance_m=route["distance"],
            duration_s=route["duration"],
            truck_aware=False,
        )


def _haversine_km(a: tuple[float, float], b: tuple[float, float]) -> float:
    r = 6371.0
    dlat = math.radians(b[1] - a[1])
    dlon = math.radians(b[0] - a[0])
    h = (
        math.sin(dlat / 2) ** 2
        + math.cos(math.radians(a[1]))
        * math.cos(math.radians(b[1]))
        * math.sin(dlon / 2) ** 2
    )
    return 2 * r * math.asin(math.sqrt(h))


def _distinct(a: RouteAlternative, b: RouteAlternative) -> bool:
    """Two routes count as different corridors if their midpoints are well
    apart, or their lengths differ by more than 5%."""
    mid_a = a.coords[len(a.coords) // 2]
    mid_b = b.coords[len(b.coords) // 2]
    if _haversine_km(mid_a, mid_b) >= 8.0:
        return True
    return bool(b.distance_m) and abs(a.distance_m - b.distance_m) / b.distance_m > 0.05


def _bearing(a: tuple[float, float], b: tuple[float, float]) -> float:
    lon1, lat1, lon2, lat2 = map(math.radians, (a[0], a[1], b[0], b[1]))
    dlon = lon2 - lon1
    y = math.sin(dlon) * math.cos(lat2)
    x = math.cos(lat1) * math.sin(lat2) - math.sin(lat1) * math.cos(lat2) * math.cos(
        dlon
    )
    return math.atan2(y, x)


def _offset(
    point: tuple[float, float], bearing: float, dist_km: float
) -> tuple[float, float]:
    r = 6371.0
    lon1, lat1 = math.radians(point[0]), math.radians(point[1])
    dr = dist_km / r
    lat2 = math.asin(
        math.sin(lat1) * math.cos(dr)
        + math.cos(lat1) * math.sin(dr) * math.cos(bearing)
    )
    lon2 = lon1 + math.atan2(
        math.sin(bearing) * math.sin(dr) * math.cos(lat1),
        math.cos(dr) - math.sin(lat1) * math.sin(lat2),
    )
    return (math.degrees(lon2), math.degrees(lat2))


def _via_waypoints(
    origin: tuple[float, float], dest: tuple[float, float]
) -> list[tuple[float, float]]:
    """Waypoints offset perpendicular to the origin->dest bearing, both sides,
    to coax a routing engine into genuinely different corridors."""
    mid = ((origin[0] + dest[0]) / 2, (origin[1] + dest[1]) / 2)
    brg = _bearing(origin, dest)
    points = []
    for dist_km in (50.0, 80.0):
        for side in (1, -1):
            points.append(_offset(mid, brg + side * math.pi / 2, dist_km))
    return points


class WaypointRouter(Protocol):
    """A routing provider that can also route through explicit waypoints."""

    truck_aware: bool

    def alternatives(
        self, origin: GeocodeResult, dest: GeocodeResult, load_lb: float
    ) -> list[RouteAlternative]: ...

    def route_via(
        self, coords: list[tuple[float, float]], load_lb: float
    ) -> RouteAlternative | None: ...


class CompositeRouter:
    """ORS truck route first, topped up with distinct OSRM alternatives.

    ORS returns alternative routes only for trips under 100 km, so on a long
    corridor it yields a single truck-aware route. Remaining slots are filled in
    two stages: first with distinct OSRM alternatives, then, if still short, with
    routes forced through perpendicular via-points off the direct corridor. Each
    route carries its own ``truck_aware`` flag from whichever engine served it.
    """

    name = "OpenRouteService (driving-hgv) + OSRM alternatives"
    truck_aware = True
    TARGET = 3

    def __init__(self, primary: WaypointRouter, filler: WaypointRouter) -> None:
        self._primary = primary
        self._filler = filler

    def alternatives(
        self, origin: GeocodeResult, dest: GeocodeResult, load_lb: float
    ) -> list[RouteAlternative]:
        routes = list(self._primary.alternatives(origin, dest, load_lb))
        # 1. Top up with distinct OSRM alternatives (free, no via-point cost).
        if len(routes) < self.TARGET:
            try:
                extra = self._filler.alternatives(origin, dest, load_lb)
            except RoutingError:
                extra = []
            for candidate in extra:
                if len(routes) >= self.TARGET:
                    break
                if all(_distinct(candidate, r) for r in routes):
                    routes.append(candidate)
        # 2. Still short (typical on long corridors where neither engine offers
        #    alternatives): force variety with perpendicular via-points. Prefer
        #    the truck-aware engine; fall back to OSRM if a waypoint won't route.
        if len(routes) < self.TARGET:
            o = (origin.lon, origin.lat)
            d = (dest.lon, dest.lat)
            for via in _via_waypoints(o, d):
                if len(routes) >= self.TARGET:
                    break
                detour = self._primary.route_via([o, via, d], load_lb)
                if detour is None:
                    detour = self._filler.route_via([o, via, d], load_lb)
                if detour is not None and all(_distinct(detour, r) for r in routes):
                    routes.append(detour)
        return routes


# --- Weather provider ----------------------------------------------------
class OpenMeteoWeatherProvider:
    BASE = "https://api.open-meteo.com/v1/forecast"
    # One request carries many coordinates; a 200-point request is ~4 KB of URL,
    # well inside limits, and returns in ~2 s. Batches are issued sequentially:
    # Open-Meteo's free tier accepts a large single request but throttles a burst
    # of concurrent ones, so firing them in parallel fails the whole corridor.
    BATCH = 200

    @staticmethod
    def _key(point: tuple[float, float]) -> str:
        return f"wx:{point[0]:.2f},{point[1]:.2f}"

    def hourly(self, coords: Sequence[tuple[float, float]]) -> list[HourlySeries]:
        rounded = [(round(lon, 2), round(lat, 2)) for lon, lat in coords]
        unique = list(dict.fromkeys(rounded))
        missing = [pt for pt in unique if cache.get(self._key(pt)) is None]
        for start in range(0, len(missing), self.BATCH):
            batch = missing[start : start + self.BATCH]
            series = self._fetch_batch(batch)
            if len(series) != len(batch):
                raise WeatherError("Weather provider returned an unexpected shape.")
            for point, one in zip(batch, series, strict=True):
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


class CachingGeocoder:
    """Memoise geocode results; addresses repeat across plan and corridor calls."""

    def __init__(self, inner: Geocoder) -> None:
        self._inner = inner

    def geocode(self, address: str) -> GeocodeResult:
        digest = hashlib.md5(address.strip().lower().encode()).hexdigest()
        key = f"geo:{digest}"
        hit = cache.get(key)
        if hit is not None:
            return hit
        result = self._inner.geocode(address)
        cache.set(key, result, settings.ROUTING_CACHE_TTL)
        return result


class CachingRouter:
    """Cache alternatives per rounded endpoints and load bucket (brief section 7)."""

    def __init__(self, inner: RoutingProvider) -> None:
        self._inner = inner
        self.name = inner.name
        self.truck_aware = inner.truck_aware

    def alternatives(
        self, origin: GeocodeResult, dest: GeocodeResult, load_lb: float
    ) -> list[RouteAlternative]:
        raw = (
            f"{self.name}:{origin.lon:.3f},{origin.lat:.3f}:"
            f"{dest.lon:.3f},{dest.lat:.3f}:{int(load_lb // 1000)}"
        )
        key = f"route:{hashlib.md5(raw.encode()).hexdigest()}"
        hit = cache.get(key)
        if hit is not None:
            return hit
        result = self._inner.alternatives(origin, dest, load_lb)
        cache.set(key, result, settings.ROUTING_CACHE_TTL)
        return result


def build_geocoder_and_router() -> tuple[Geocoder, RoutingProvider]:
    """ORS directions when a key is configured, else keyless OSRM.

    Geocoding is always Nominatim: OpenRouteService discontinued its geocoding
    endpoint (``/geocode/search`` now returns HTTP 410 Gone), so an ORS key buys
    truck-aware routing only, not place lookups.
    """
    key = settings.ORS_API_KEY
    geocoder: Geocoder = NominatimGeocoder()
    router: RoutingProvider
    if key:
        router = CompositeRouter(ORSRoutingProvider(key), OSRMRoutingProvider())
    else:
        router = OSRMRoutingProvider()
    return CachingGeocoder(geocoder), CachingRouter(router)
