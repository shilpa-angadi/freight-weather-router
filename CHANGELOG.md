# Changelog

Newest on top. Each line: date/time | files | what | why.

2026-12-19 | .github/workflows/ci.yml | add CI: backend job (install, manage.py test, ruff, black --check, mypy) + frontend job (npm ci, tsc --noEmit) on push/PR to main | repo had no CI; building from the committed tree only would have caught the gitignore swallow on the commit that caused it
2026-12-19 | .gitignore, backend/routing/plan.py, frontend/src/components/PlanForm.tsx | anchor NOTES*/PLAN*/TODO* to repo root (/NOTES* etc) and force-add the two files they swallowed | unanchored PLAN* matched backend/routing/plan.py and PlanForm.tsx at depth on a case-insensitive FS, so both were never committed; a clean clone died with ImportError
2026-12-19 | backend/routing/plan.py, frontend/src/App.tsx, frontend/src/components/RouteCards.tsx | plan-level truck_aware = all(per-route flags), not router default; per-route "Truck-aware"/"OSRM alt" chips; banner names which routes are truck-aware in the mixed case | plan reported truck_aware=True while OSRM fills were not weight-restricted
2026-12-19 | backend/routing/providers.py, backend/routing/tests/test_composite.py | CompositeRouter adds via-point generation: when <3 distinct routes, route through waypoints offset 50-80km perpendicular to the corridor, both sides, prefer ORS then OSRM; per-route truck_aware from serving engine; +3 tests | long corridors genuinely returned 2 routes; brief requires 3 (a requirement gap, not a doc note)
2026-12-19 | backend/pyproject.toml, backend/requirements-dev.txt, README.md | wire pytest + pytest-django (dev dep + config) so `pytest` runs the Django suite; document both runners | user verifies with `python -m pytest`; repo had no pytest config (manage.py test only)
2026-12-17 22:15 | frontend/RouteMap.tsx | map fits combined route bounds on each plan; map created once (no teardown) | fitBounds showed all of North America; StrictMode remount stalled the recreated map's render loop
2026-12-17 22:10 | frontend/vite.config.ts | add preview proxy for /api | exercise the production build locally against Django without CORS
2026-12-17 21:50 | backend/providers.py | ORS alternative_routes share_factor 0.6 -> 0.4 | long corridors (Denver-Chicago) returned 2 routes; spec wants 3
2026-12-17 21:30 | backend/providers.py, config/settings.py | weather batches issued sequentially at 200/req; locmem MAX_ENTRIES 300 -> 50000 | corridor of ~335 points 502'd: concurrent bursts throttled by Open-Meteo, and the locmem default evicted a request's own earlier points before readback
2026-12-17 (build) | backend/* | risk engine, HOS sampler, ranker, ORS/OSRM/Open-Meteo providers, DRF API, recommendation policy (8 commits) | initial build per assessment brief; 73 tests, ruff/black/mypy clean
2026-12-17 (build) | frontend/* | React + MapLibre/deck.gl UI: plan form, route cards, checkpoint table, corridor heatmap with hour slider, recommendation panel | initial build per assessment brief
