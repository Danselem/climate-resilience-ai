"""Places: a name a planner says, resolved to the wards it covers.

"Umlazi" is not a ward. It is a group of adjacent wards, and a figure for it is
an aggregate with rules that differ by indicator:

* counts (people) are **summed**;
* percentages and densities are **area-weighted**, never averaged, because
  averaging twelve ward percentages gives every ward the same weight regardless
  of size — and a different answer from the same data.

The gazetteer is authored, committed and reviewable, with its source recorded
and its member wards printed wherever an aggregate is shown.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

PLACES_PATH = Path("data/catalogue/places.json")
# Indicators whose published value is a count and therefore sums.
SUMMED = {"population_count_worldpop", "flood_exposed_population"}
# Indicators that are a per-area rate: sum the numerator, divide by total area.
AREA_RATES = {"fire_detections_per_km2"}
# Percentages of area: area-weighted mean.
AREA_WEIGHTED = {"flood_exposed_area_pct"}


@dataclass(frozen=True)
class Place:
    name: str
    wards: tuple[int, ...]
    area_km2: float


def load(path: Path | None = None) -> dict[str, Place]:
    payload = json.loads((path or PLACES_PATH).read_text(encoding="utf-8"))
    places: dict[str, Place] = {}
    for name, entry in payload["places"].items():
        places[name.lower()] = Place(
            name=name,
            wards=tuple(int(ward) for ward in entry["wards"]),
            area_km2=float(entry["area_km2"]),
        )
    return places


def match(query: str, places: dict[str, Place] | None = None) -> Place | None:
    """Exact, case-insensitive match. No fuzzy fallback: a near-miss is a wrong ward."""
    places = places if places is not None else load()
    return places.get(query.strip().lower())


def can_aggregate(indicator_id: str) -> bool:
    return indicator_id in SUMMED | AREA_RATES | AREA_WEIGHTED


def aggregate(
    indicator_id: str,
    rows: list[dict[str, object]],
    *,
    place: Place,
    areas: dict[str, float],
) -> tuple[float, str]:
    """Combine ward rows into one value, with the rule named for the reader.

    Ward areas come from the boundary table, not from the mart row: the row
    records the value, and the weight is a property of the geometry.
    """
    values = [float(row["value"]) for row in rows]
    areas_by_row = [float(areas.get(str(row["scope_id"]), 0.0)) for row in rows]

    if indicator_id in SUMMED:
        return round(sum(values), 3), "summed over the place's wards"
    if indicator_id in AREA_RATES:
        total_area = sum(areas_by_row)
        if total_area <= 0:
            raise ValueError("no ward area to weight by")
        return round(
            sum(v * a for v, a in zip(values, areas_by_row, strict=True)) / total_area, 4
        ), (
            "detections summed and divided by the place's total area"
        )
    total_area = sum(areas_by_row)
    if total_area <= 0:
        raise ValueError("no ward area to weight by")
    return round(
        sum(v * a for v, a in zip(values, areas_by_row, strict=True)) / total_area, 3
    ), "area-weighted mean across the place's wards, not a mean of ward percentages"
