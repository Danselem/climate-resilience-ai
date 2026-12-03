"""Fire rows in the mart.

Counts come from assigned detections; the envelope carries the caveats that make
the number interpretable. Zero is published, because a ward with no detections in
a year is a measurement, not a gap — but the warning says what it means.
"""

from __future__ import annotations

from datetime import date
from typing import Any

import pandas as pd
from sqlalchemy import Engine, select

from ..envelope import DatasetRef, EvidenceEnvelope, Period, Quality, RunRef, Scope
from ..indicators import IndicatorSpec
from ..indicators.fire import Ward, annual_density, load_wards
from ..spatial import native_resolution_label
from ..store.models import boundary
from .build import to_row

FIRE_WARNINGS = [
    "a detection is not a fire: one fire appears in several overpasses",
    "VIIRS 375 m; low-confidence detections excluded, so small or brief fires are missed",
    "cloud and smoke suppress detection; a zero is a detection result, not proof there was no fire",
]
RESOLUTION = "375 m (VIIRS active fire)"


def ward_rows(engine: Engine) -> list[dict[str, Any]]:
    with engine.connect() as connection:
        rows = connection.execute(
            select(
                boundary.c.boundary_id,
                boundary.c.name,
                boundary.c.level,
                boundary.c.area_km2,
                boundary.c.geometry_wkt,
            )
        )
        return [dict(row._mapping) for row in rows]


def build_fire_rows(
    detections: pd.DataFrame,
    *,
    boundary_rows: list[dict[str, Any]],
    spec: IndicatorSpec,
    dataset: DatasetRef,
    run: RunRef,
    cell_deg: float = 0.25,
) -> list[dict[str, Any]]:
    wards: list[Ward] = load_wards([row for row in boundary_rows if row["level"] == "ward"])
    metro = next(
        (row for row in boundary_rows if row["level"] == "municipality"), None
    )
    if metro is None or not wards:
        raise RuntimeError("fire rows need ward and municipality boundaries")

    table = annual_density(
        detections, wards, municipality_area_km2=float(metro["area_km2"])
    )
    rows: list[dict[str, Any]] = []
    for record in table.itertuples(index=False):
        envelope = EvidenceEnvelope(
            value=float(record.value),
            unit=spec.unit,
            indicator_id=spec.indicator_id,
            method_id=spec.method_id,
            method_version=spec.method_version,
            hazard_type=spec.hazard_type,
            scope=Scope(
                level=str(record.scope_level),  # type: ignore[arg-type]
                id=str(record.scope_id),
                name=str(record.scope_name),
            ),
            period=Period(
                start=date(int(record.year), 1, 1),
                end=date(int(record.year), 12, 31),
                basis="observation",
            ),
            datasets=[dataset],
            quality=Quality(
                n_samples=int(record.detections),
                coverage_pct=100.0,
                missing_pct=0.0,
                native_resolution=RESOLUTION
                if record.scope_level == "ward"
                else native_resolution_label(cell_deg),
                warnings=list(FIRE_WARNINGS),
            ),
            run=run,
        )
        row = to_row(envelope)
        row["basis"] = "observation"
        rows.append(row)
    return rows
