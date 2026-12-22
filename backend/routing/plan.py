"""Planning orchestration: geocode, route, sample, score, rank, explain.

This is the only module that both touches providers and holds the glue. The
decision logic it calls (risk, ranker, recommend, freight) is pure and tested on
its own; this layer wires them to live data and handles the edge cases the
business rules are strict about (section 10 of the brief).
"""

from __future__ import annotations

import math
import time
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from . import freight as freight_mod
from . import ranker, recommend
from .providers import (
    Geocoder,
    HourlySeries,
    RouteAlternative,
    RoutingProvider,
    WeatherProvider,
)
from .risk import Risk, classify, rain_risk, snow_risk, wind_risk
from .sampler import SampledRoute, haversine_miles, meters_to_miles, sample_route
from .schema import RestStopOut, ScoredPoint, ScoredRoute

INTERVAL_CHOICES = (10, 25, 50)


@contextmanager
def _stage(debug: dict | None, name: str) -> Iterator[None]:
    """Record wall-clock seconds for a stage into debug['timings'][name].

    A no-op unless a debug dict is passed (the ?debug=timing path only), so it
    adds nothing to the normal request. Diagnostics only; off by default.
    """
    if debug is None:
        yield
        return
    t0 = time.perf_counter()
    try:
        yield
    finally:
        timings = debug.setdefault("timings", {})
        timings[name] = timings.get(name, 0.0) + (time.perf_counter() - t0)


class ForecastWindowError(ValueError):
    """Departure (or its earliest checkpoint) falls outside the forecast window."""


@dataclass
class PlanResult:
    routes: list[ScoredRoute]
    recommended_index: int
    reason: str
    departure_line: str
    no_travel_headline: str | None
    departure: datetime
    truck_aware: bool


def parse_departure(raw: str) -> datetime:
    """Parse an ISO-8601 instant to naive UTC, which is how Open-Meteo reports."""
    text = raw.strip()
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError as exc:
        raise ValueError(f"Could not read departure time '{raw}'.") from exc
    if parsed.tzinfo is not None:
        parsed = parsed.astimezone(UTC).replace(tzinfo=None)
    return parsed


def _forecast_base(series: HourlySeries) -> datetime:
    return datetime.fromisoformat(series.time[0])


def _hour_index(base: datetime, when: datetime, horizon: int) -> int:
    idx = int(round((when - base).total_seconds() / 3600.0))
    return max(0, min(idx, horizon - 1))


def _level_at(
    series: HourlySeries, idx: int, load_lb: float
) -> tuple[Risk, str, Risk, Risk, Risk]:
    wind, rain, snow = series.wind_mph[idx], series.precip_in[idx], series.snow_in[idx]
    result = classify(wind, rain, snow, load_lb)
    return result.level, result.rule, wind_risk(wind), rain_risk(rain), snow_risk(snow)


@dataclass
class _PointContext:
    series: HourlySeries
    base_idx: int
    segment_miles: float


def _score_alternative(
    index: int,
    alt: RouteAlternative,
    sampled: SampledRoute,
    weather: list[HourlySeries],
    departure: datetime,
    now: datetime,
    load_lb: float,
    freight_type: str,
    truck_aware: bool,
) -> tuple[ScoredRoute, list[_PointContext]]:
    base = _forecast_base(weather[0])
    horizon = len(weather[0].time)
    points: list[ScoredPoint] = []
    context: list[_PointContext] = []
    for cp, series in zip(sampled.checkpoints, weather, strict=True):
        idx = _hour_index(base, cp.eta_hour, horizon)
        level, rule, wind_lvl, rain_lvl, snow_lvl = _level_at(series, idx, load_lb)
        temp = series.temp_f[idx]
        points.append(
            ScoredPoint(
                index=cp.index,
                lon=cp.lon,
                lat=cp.lat,
                mile_marker=cp.mile_marker,
                segment_miles=cp.segment_miles,
                eta=cp.eta,
                eta_hour=cp.eta_hour,
                lead_hours=(cp.eta - now).total_seconds() / 3600.0,
                wind_mph=series.wind_mph[idx],
                gust_mph=series.gust_mph[idx],
                rain_in=series.precip_in[idx],
                snow_in=series.snow_in[idx],
                temp_f=temp,
                level=level,
                rule=rule,
                wind_level=wind_lvl,
                rain_level=rain_lvl,
                snow_level=snow_lvl,
                advisories=freight_mod.advisories(
                    freight_type, wind_lvl, rain_lvl, temp
                ),
            )
        )
        context.append(
            _PointContext(series=series, base_idx=idx, segment_miles=cp.segment_miles)
        )

    distance_miles = meters_to_miles(alt.distance_m)
    duration_s = sampled.checkpoints[-1].cumulative_seconds
    scored = [ranker.ScoredCheckpoint(p.level, p.segment_miles) for p in points]
    summary = ranker.summarize(scored, distance_miles, duration_s)
    rest = [
        RestStopOut(
            r.kind, r.lon, r.lat, r.mile_marker, r.arrive, r.depart, r.duration_seconds
        )
        for r in sampled.rest_stops
    ]
    route = ScoredRoute(
        index=index,
        coords=alt.coords,
        points=points,
        rest_stops=rest,
        distance_miles=distance_miles,
        duration_s=duration_s,
        severe_miles=summary.severe_miles,
        high_miles=summary.high_miles,
        avg_risk=summary.avg_risk,
        drivable=summary.drivable,
        advisory_count=sum(len(p.advisories) for p in points),
        truck_aware=truck_aware,
    )
    return route, context


def _rescore_severe(
    context: list[_PointContext], load_lb: float, horizon: int, offset: int
) -> float:
    total = 0.0
    for ctx in context:
        idx = min(ctx.base_idx + offset, horizon - 1)
        level = classify(
            ctx.series.wind_mph[idx],
            ctx.series.precip_in[idx],
            ctx.series.snow_in[idx],
            load_lb,
        ).level
        if level == Risk.SEVERE:
            total += ctx.segment_miles
    return total


def _rescore_drivable(
    context: list[_PointContext], load_lb: float, horizon: int, offset: int
) -> bool:
    for ctx in context:
        idx = min(ctx.base_idx + offset, horizon - 1)
        level = classify(
            ctx.series.wind_mph[idx],
            ctx.series.precip_in[idx],
            ctx.series.snow_in[idx],
            load_lb,
        ).level
        if level == Risk.NO_TRAVEL:
            return False
    return True


def plan(
    *,
    origin: str,
    destination: str,
    departure: datetime,
    load_lb: float,
    interval_miles: int,
    freight_type: str,
    apply_hos: bool,
    geocoder: Geocoder,
    router: RoutingProvider,
    weather: WeatherProvider,
    debug: dict | None = None,
) -> PlanResult:
    with _stage(debug, "geocode"):
        start = geocoder.geocode(origin)
        end = geocoder.geocode(destination)
    with _stage(debug, "routing"):
        alternatives = router.alternatives(start, end, load_lb)

    # One batched, cached weather call for every checkpoint on every route.
    with _stage(debug, "weather"):
        sampled_per_route = [
            sample_route(
                a.coords, a.segment_seconds, interval_miles, departure, apply_hos
            )
            for a in alternatives
        ]
        all_coords = [
            (cp.lon, cp.lat) for s in sampled_per_route for cp in s.checkpoints
        ]
        all_series = weather.hourly(all_coords)
    if debug is not None:
        debug["checkpoints"] = len(all_coords)

    base = _forecast_base(all_series[0])
    horizon = len(all_series[0].time)
    if not (base <= departure <= base + timedelta(hours=horizon - 1)):
        last = (base + timedelta(hours=horizon - 1)).strftime("%Y-%m-%d %H:%M UTC")
        raise ForecastWindowError(
            f"Departure must be between {base:%Y-%m-%d %H:%M} UTC and {last}; "
            "the forecast only runs three days out."
        )

    _risk_t0 = time.perf_counter()
    now = datetime.utcnow()
    routes: list[ScoredRoute] = []
    contexts: list[list[_PointContext]] = []
    cursor = 0
    for i, alt in enumerate(alternatives):
        count = len(sampled_per_route[i].checkpoints)
        route, ctx = _score_alternative(
            i,
            alt,
            sampled_per_route[i],
            all_series[cursor : cursor + count],
            departure,
            now,
            load_lb,
            freight_type,
            alt.truck_aware,
        )
        cursor += count
        routes.append(route)
        contexts.append(ctx)

    summaries = [
        ranker.RouteSummary(
            r.distance_miles,
            r.duration_s,
            r.severe_miles,
            r.high_miles,
            r.avg_risk,
            r.drivable,
        )
        for r in routes
    ]
    order = ranker.rank(summaries)
    rec_idx = order[0]
    recommended = routes[rec_idx]
    fastest = min(routes, key=lambda r: r.duration_s)

    reason = recommend.recommendation_reason(recommended, fastest, len(routes))
    rec_ctx = contexts[rec_idx]
    dep_line = recommend.departure_line(
        departure,
        recommended.severe_miles,
        lambda off: _rescore_severe(rec_ctx, load_lb, horizon, off),
    )
    headline = None
    if not recommended.drivable:
        headline = recommend.no_travel_headline(
            departure, lambda off: _rescore_drivable(rec_ctx, load_lb, horizon, off)
        )

    result = PlanResult(
        routes=routes,
        recommended_index=rec_idx,
        reason=reason,
        departure_line=dep_line,
        no_travel_headline=headline,
        departure=departure,
        # True only when every route respected the truck profile. The hybrid
        # router fills long corridors with OSRM routes, so this is False unless
        # all routes are weight-restricted; per-route flags carry the detail.
        truck_aware=all(alt.truck_aware for alt in alternatives),
    )
    if debug is not None:
        debug.setdefault("timings", {})["risk"] = time.perf_counter() - _risk_t0
    return result


# --- Corridor for the heatmap (section 8) --------------------------------
MILES_PER_DEGREE = 69.0


@dataclass
class Corridor:
    points: list[tuple[float, float]]  # (lon, lat), recommended route plus flanks
    hours: list[str]  # full forecast timestamps, UTC
    wind_mph: list[list[float]]  # [point][hour]
    rain_in: list[list[float]]
    snow_in: list[list[float]]


def corridor_points(
    coords: list[tuple[float, float]],
    along_miles: float = 15.0,
    across_spacing_miles: float = 5.0,
    n_across: int = 5,
) -> list[tuple[float, float]]:
    """Sample the route every ``along_miles`` and fan ``n_across`` points out
    perpendicular to it, so the heatmap covers a corridor, not just the line."""
    cum = [0.0]
    for (lo_x, lo_y), (hi_x, hi_y) in zip(coords, coords[1:], strict=False):
        cum.append(cum[-1] + haversine_miles(lo_x, lo_y, hi_x, hi_y))
    total = cum[-1]
    flanks = [(i - (n_across - 1) / 2) * across_spacing_miles for i in range(n_across)]

    points: list[tuple[float, float]] = []
    mile = 0.0
    while mile <= total + 1e-9:
        hi = next((j for j, d in enumerate(cum) if d >= mile), len(cum) - 1)
        lo = max(hi - 1, 0)
        span = cum[hi] - cum[lo]
        frac = 0.0 if span == 0 else (mile - cum[lo]) / span
        lon = coords[lo][0] + frac * (coords[hi][0] - coords[lo][0])
        lat = coords[lo][1] + frac * (coords[hi][1] - coords[lo][1])
        east = (coords[hi][0] - coords[lo][0]) * math.cos(math.radians(lat))
        north = coords[hi][1] - coords[lo][1]
        mag = math.hypot(east, north) or 1.0
        perp_e, perp_n = -north / mag, east / mag  # unit vector across the route
        cos_lat = math.cos(math.radians(lat)) or 1.0
        for offset in flanks:
            dlat = (perp_n * offset) / MILES_PER_DEGREE
            dlon = (perp_e * offset) / (MILES_PER_DEGREE * cos_lat)
            points.append((lon + dlon, lat + dlat))
        mile += along_miles
    return points


def build_corridor(
    coords: list[tuple[float, float]], weather: WeatherProvider
) -> Corridor:
    points = corridor_points(coords)
    series = weather.hourly(points)
    return Corridor(
        points=points,
        hours=series[0].time,
        wind_mph=[s.wind_mph for s in series],
        rain_in=[s.precip_in for s in series],
        snow_in=[s.snow_in for s in series],
    )
