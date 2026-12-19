"""Pure helpers that turn a routing provider's response into the per-segment
driving seconds the sampler needs. No I/O.

Both providers give timing aligned to the geometry, but in different shapes:
OSRM annotates every consecutive vertex pair directly, while ORS reports timed
steps that each span a run of vertices. We reduce both to one list with one entry
per coordinate gap (``len(coords) - 1``).
"""

from __future__ import annotations

from collections.abc import Sequence

from .sampler import haversine_miles


def osrm_segment_seconds(annotation_durations: Sequence[float]) -> list[float]:
    """OSRM ``annotation.duration`` is already one value per vertex gap."""
    return [float(d) for d in annotation_durations]


def distance_proportional_seconds(
    coords: Sequence[tuple[float, float]], total_seconds: float
) -> list[float]:
    """Spread one route-level duration across the gaps by great-circle length.

    A safety net for when a provider gives no usable per-step timing: ETA then
    still reflects where the distance is, though not road-class speed changes.
    """
    lengths = [
        haversine_miles(coords[i][0], coords[i][1], coords[i + 1][0], coords[i + 1][1])
        for i in range(len(coords) - 1)
    ]
    total = sum(lengths)
    if total <= 0:
        return [0.0] * len(lengths)
    return [total_seconds * length / total for length in lengths]


def ors_segment_seconds(
    coords: Sequence[tuple[float, float]], steps: Sequence[dict]
) -> list[float]:
    """Spread each ORS step's duration across the vertex gaps it spans, in
    proportion to each gap's great-circle length.

    ``steps`` are ORS ``segments[].steps[]`` dicts with ``way_points`` (``[start,
    end]`` indices into ``coords``) and ``duration`` in seconds.
    """
    seg = [0.0] * (len(coords) - 1)
    for step in steps:
        a, b = step["way_points"]
        if b <= a:
            continue
        lengths = [
            haversine_miles(
                coords[i][0], coords[i][1], coords[i + 1][0], coords[i + 1][1]
            )
            for i in range(a, b)
        ]
        total = sum(lengths)
        duration = float(step["duration"])
        for offset, i in enumerate(range(a, b)):
            frac = lengths[offset] / total if total > 0 else 1.0 / len(lengths)
            seg[i] += duration * frac
    return seg
