"""Freight-type advisories. Pure, no I/O.

These are advisory notes only. They never change the risk level or the load
rules, which are the spec and stay exact (brief section 6). An advisory speaks to
what is on the truck, not how the route is ranked.
"""

from __future__ import annotations

from .risk import Risk

DRY_VAN = "dry_van"
REEFER = "reefer"
FLATBED = "flatbed"
FREIGHT_TYPES = (DRY_VAN, REEFER, FLATBED)

REEFER_COLD_F = 20.0
REEFER_HOT_F = 95.0


def advisories(
    freight_type: str,
    wind_level: Risk,
    rain_level: Risk,
    temp_f: float | None,
) -> list[str]:
    """Advisory notes for one checkpoint given the freight on the truck."""
    notes: list[str] = []
    if freight_type == FLATBED:
        if wind_level >= Risk.MODERATE:
            notes.append("Open deck. Check tarp and securement before this stretch.")
        if rain_level >= Risk.MODERATE:
            notes.append("Open deck. Load exposed to rain from here.")
    elif freight_type == REEFER:
        if temp_f is not None and temp_f < REEFER_COLD_F:
            notes.append("Reefer unit under load in sustained cold.")
        elif temp_f is not None and temp_f > REEFER_HOT_F:
            notes.append("Reefer unit under load in sustained heat.")
    elif freight_type == DRY_VAN:
        if wind_level >= Risk.HIGH:
            notes.append("High-profile trailer in crosswinds.")
    return notes
