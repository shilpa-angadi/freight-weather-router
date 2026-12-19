# Changelog

Newest on top. Each line: date/time | files | what | why.

2026-12-17 22:15 | frontend/RouteMap.tsx | map fits combined route bounds on each plan; map created once (no teardown) | fitBounds showed all of North America; StrictMode remount stalled the recreated map's render loop
2026-12-17 22:10 | frontend/vite.config.ts | add preview proxy for /api | exercise the production build locally against Django without CORS
2026-12-17 21:50 | backend/providers.py | ORS alternative_routes share_factor 0.6 -> 0.4 | long corridors (Denver-Chicago) returned 2 routes; spec wants 3
2026-12-17 21:30 | backend/providers.py, config/settings.py | weather batches issued sequentially at 200/req; locmem MAX_ENTRIES 300 -> 50000 | corridor of ~335 points 502'd: concurrent bursts throttled by Open-Meteo, and the locmem default evicted a request's own earlier points before readback
2026-12-17 (build) | backend/* | risk engine, HOS sampler, ranker, ORS/OSRM/Open-Meteo providers, DRF API, recommendation policy (8 commits) | initial build per assessment brief; 73 tests, ruff/black/mypy clean
2026-12-17 (build) | frontend/* | React + MapLibre/deck.gl UI: plan form, route cards, checkpoint table, corridor heatmap with hour slider, recommendation panel | initial build per assessment brief
