"""Fire detections per ward.

The only hazard in the pilot that can be published per ward without inventing
resolution: a detection is a point, and a point is inside a boundary or it is
not. That is why fire is ward-level while heat and rainfall are not.

A detection is not a fire. One fire produces several detections across
overpasses, small fires are missed, and cloud or smoke suppresses detection. The
indicator counts detections, divides by ward area, and says so.
"""

from __future__ import annotations

from dataclasses import dataclass

import pandas as pd
from shapely import wkt
from shapely.geometry import Point
from shapely.strtree import STRtree


@dataclass(frozen=True)
class Ward:
    ward_id: str
    name: str
    area_km2: float
    geometry: object


def load_wards(rows: list[dict[str, object]]) -> list[Ward]:
    """Build ward polygons from boundary rows, dropping unusable geometry."""
    wards: list[Ward] = []
    for row in rows:
        geometry_wkt = row.get("geometry_wkt")
        if not geometry_wkt:
            continue
        geometry = wkt.loads(str(geometry_wkt))
        if geometry.is_empty:
            continue
        wards.append(
            Ward(
                ward_id=str(row["boundary_id"]).lower(),
                name=str(row["name"]),
                area_km2=float(row["area_km2"]),
                geometry=geometry,
            )
        )
    return wards


def assign_wards(frame: pd.DataFrame, wards: list[Ward]) -> pd.DataFrame:
    """Attach a ward id to each detection, or None when it falls outside.

    A spatial index over 110 polygons for a decade of detections is the
    difference between seconds and minutes.
    """
    if frame.empty or not wards:
        return frame.assign(ward_id=pd.Series(dtype="object"))

    geometries = [ward.geometry for ward in wards]
    index = STRtree(geometries)
    ward_ids: list[str | None] = []
    for lat, lon in zip(frame["lat"], frame["lon"], strict=True):
        point = Point(float(lon), float(lat))
        hits = index.query(point)
        assigned: str | None = None
        for position in hits:
            if geometries[int(position)].covers(point):
                assigned = wards[int(position)].ward_id
                break
        ward_ids.append(assigned)
    return frame.assign(ward_id=ward_ids)


def annual_density(
    detections: pd.DataFrame, wards: list[Ward], *, municipality_area_km2: float
) -> pd.DataFrame:
    """One row per ward-year, plus a municipal row named ``ethekwini``.

    Wards with no detections in a year are published as zero, because "no
    detection here" is a measurement. The envelope's warnings say what a zero
    means; withholding it would make the ranking silently incomplete.
    """
    frame = assign_wards(detections, wards)
    frame = frame[frame["ward_id"].notna()].copy()
    frame["year"] = pd.to_datetime(frame["acq_date"]).dt.year

    areas = {ward.ward_id: ward.area_km2 for ward in wards}
    names = {ward.ward_id: ward.name for ward in wards}

    years = sorted(int(year) for year in frame["year"].unique()) if not frame.empty else []
    rows: list[dict[str, object]] = []
    counts = (
        frame.groupby(["ward_id", "year"]).size().to_dict() if not frame.empty else {}
    )
    for ward_id, area in areas.items():
        for year in years:
            count = int(counts.get((ward_id, year), 0))
            rows.append(
                {
                    "scope_level": "ward",
                    "scope_id": ward_id,
                    "scope_name": names[ward_id],
                    "year": year,
                    "detections": count,
                    "area_km2": area,
                    "value": round(count / area, 4) if area else 0.0,
                }
            )
    for year in years:
        count = int(frame[frame["year"] == year].shape[0]) if not frame.empty else 0
        rows.append(
            {
                "scope_level": "municipality",
                "scope_id": "ethekwini",
                "scope_name": "eThekwini",
                "year": year,
                "detections": count,
                "area_km2": municipality_area_km2,
                "value": round(count / municipality_area_km2, 4)
                if municipality_area_km2
                else 0.0,
            }
        )
    return pd.DataFrame(rows)
