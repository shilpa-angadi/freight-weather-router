# Weather-Aware Truck Routing

Plan a loaded truck trip, score the weather risk at every checkpoint along each
route, respect Hours-of-Service rest rules in the ETA, and rank the options so a
dispatcher can see which route is safest and when it is safe to leave.

Live demo: https://freight-weather-router-uhq5.onrender.com (free instance; the
first request after it has been idle can take up to a minute to wake).

![Planning a Denver to Chicago run: three route options, weather risk at each
checkpoint, a corridor heatmap, and a forecast time slider](docs/demo.gif)

## What it does

- Geocodes an origin and destination and fetches up to three driving routes.
- Samples each route at a chosen interval and computes a per-segment ETA (not an
  average-speed guess), interpolating within the segment the checkpoint falls in.
- Inserts FMCSA Hours-of-Service rest stops into the timeline (30-minute break
  after 8 hours driving; 10-hour reset at 11 hours driving or a 14-hour window).
- Pulls the hourly forecast at each checkpoint at its arrival time and classifies
  wind, rain and snow into Low / Moderate / High / Severe / No-Travel.
- Applies load-based overrides that can only raise risk, never lower it.
- Ranks the routes and writes a plain-language recommendation, including advice on
  when to depart if the planned time has Severe miles.
- Draws a corridor heatmap around the route with an hour slider, so you can scrub
  the forecast across the next two days.

## Quick start

Backend (Python 3.11):

```
cd backend
python -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt
# optional: echo "ORS_API_KEY=your_key" > .env   (truck-aware routing; see below)
python manage.py runserver
```

Frontend (Node 18+):

```
cd frontend
npm install
npm run dev       # http://localhost:5173, proxies /api to Django on :8000
```

Without an ORS key the app still runs end to end on keyless providers (OSRM for
routing, Nominatim for geocoding, Open-Meteo for weather).

## Architecture

- Backend: Django 5.2 + Django REST Framework. No database models; routing and
  weather are computed per request and cached in memory. The logic is plain,
  tested Python split by concern: `risk` (classification), `sampler` (ETA + HOS),
  `ranker` (ordering), `recommend` (the recommendation policy), `providers`
  (external APIs behind small interfaces), `plan` (orchestration).
- Frontend: React + TypeScript + Vite, Material UI, MapLibre GL with a deck.gl
  overlay for the route lines, checkpoints and heatmap.
- One service in production: Django serves the built React bundle through
  WhiteNoise, so the frontend calls `/api` on its own origin with no CORS.

## API

- `POST /api/plan/` - body: origin, destination, departure_time, load_lb,
  interval_miles, freight_type, apply_hos. Returns scored routes with checkpoints,
  rest stops, a recommendation and ranking.
- `GET /api/corridor/` - same query, returns the heatmap corridor: points offset
  perpendicular to the route, each with an hourly series, fetched once and scrubbed
  client-side by index.

## Risk model

Base risk is the worst of the three hazards at a checkpoint:

| Level      | Wind (mph) | Rain (in/hr) | Snow (in/hr) |
|------------|------------|--------------|--------------|
| Low        | < 25       | < 0.10       | < 0.5        |
| Moderate   | 25 - 34    | 0.10 - 0.25  | 0.5 - 1.0    |
| High       | 35 - 44    | 0.25 - 0.50  | 1.0 - 2.0    |
| Severe     | 45 - 54    | 0.50 - 1.00  | 2.0 - 3.0    |
| No-Travel  | >= 55      | > 1.00       | > 3.0        |

Boundaries: lower bounds are inclusive, so 25 mph is Moderate and 35 mph is High.
Wind at or above 55 is No-Travel. The rain and snow top bands are strict `>`.

Load overrides (raise only, from the brief's rules): wind >= 55 is No-Travel;
wind 45 - 54 with load over 30,000 lb is No-Travel; wind 35 - 44 with load over
40,000 lb is Severe. These change the risk class, not the route.

## ETA, HOS and ranking

ETA is cumulative per segment and interpolated inside the segment a checkpoint
lands in. HOS rest stops are inserted into that timeline and marked on the map and
in the checkpoint table; the toggle is on by default.

Routes are ranked lexicographically by `(not drivable, severe_miles, high_miles,
avg_risk, duration)`. A route with any No-Travel checkpoint ranks below every
drivable route. Severe-miles is distance-attributed: each checkpoint owns the
stretch of road forward to the next checkpoint, so the per-level miles sum to the
route length. `avg_risk` is the distance-weighted mean risk level.

## Routing note (truck-aware vs three options)

The brief asks for truck-aware routing (`driving-hgv` with the load weight applied)
and for three route options. OpenRouteService's free tier only returns alternative
routes for trips under 100 km, so on a real corridor it returns a single route.

The composite router fills the three slots in order, stopping once it has three
distinct corridors:

1. The OpenRouteService `driving-hgv` route with the weight restriction applied
   (pounds converted to metric tonnes). On short trips ORS returns all three here,
   all truck-aware.
2. Distinct OSRM alternatives, when ORS returned fewer than three.
3. If still short (the usual case on a long corridor), routes forced through a
   waypoint offset 50-80 km perpendicular to the direct line, tried on both sides.
   These are served by whichever engine can route them and prefer ORS, so a long
   corridor can still return three truck-aware routes.

Each route reports its own `truck_aware` flag, and the plan-level flag is true
only when every route is truck-aware. The UI labels each route and, in the mixed
case, names which routes are weight-restricted. This satisfies the requirement:
three genuinely different corridors to compare, with the brief's load rules
governing risk classification on every route regardless of which engine served it.

## External providers

- Routing: OpenRouteService `driving-hgv` (truck-aware, needs a key), OSRM
  (keyless) for alternatives and as the no-key fallback. ORS now lives on the
  HeiGIT host; the old `api.openrouteservice.org` is retired.
- Geocoding: Nominatim (keyless). ORS discontinued its geocoding endpoint.
- Weather: Open-Meteo (keyless), requested in batches and cached.

Keys live only in the Django environment; the frontend never calls these APIs.

## Limitations

- Forecast horizon is three days, so departures beyond that are rejected with a
  clear message.
- Nominatim and OSRM are shared public endpoints with rate limits; a key for
  routing and a paid geocoder would be the production choice.
- Risk thresholds are the brief's fixed bands, not a calibrated model.

## Tests

```
cd backend && . .venv/bin/activate && python manage.py test routing
```

`pytest` works too, once the dev dependencies are installed:

```
cd backend && . .venv/bin/activate && pip install -r requirements-dev.txt && pytest
```

Covers the risk boundaries, the HOS insertion, the ranker's No-Travel precedence,
the recommendation policy, the provider parsing, the composite router's via-point
fill on long corridors, and the plan edge cases (route shorter than the interval,
departure outside the window, fewer than three alternatives, zero load, boundary
values).

## How this was built

Built with Claude Code as a pair. I made the engineering decisions, reviewed every
line, and own the result. The parts worth reading are the risk engine, the
HOS-aware sampler and the ranker, which is where the thinking is.
