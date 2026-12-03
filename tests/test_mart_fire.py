"""Fire rows: counts, zeros and the caveats that make them readable.

The builder is the last step before publication: it decides what a ward-year
means. A zero must be published with the warning that says what it is, and a
detection must carry the warning that says it is not a fire.
"""

from __future__ import annotations

from datetime import UTC, datetime

import pandas as pd

from climate_resilience.envelope import DatasetRef, RunRef
from climate_resilience.indicators import FIRE_SPEC
from climate_resilience.mart.fire import build_fire_rows

DATASET = DatasetRef(
    id="firms_viirs",
    version="v1",
    checksum="abc",
    source_url="https://example.invalid",
    licence="NASA FIRMS open data",
)
RUN = RunRef(
    git_commit="deadbeef",
    run_id="run-fire",
    created_at=datetime(2026, 1, 1, tzinfo=UTC),
    inputs_hash="inputs",
)


def boundaries() -> list[dict]:
    return [
        {
            "boundary_id": "ethekwini-001",
            "level": "ward",
            "name": "eThekwini 001",
            "area_km2": 1.0,
            "geometry_wkt": "POLYGON ((0 0, 1 0, 1 1, 0 1, 0 0))",
        },
        {
            "boundary_id": "ethekwini-002",
            "level": "ward",
            "name": "eThekwini 002",
            "area_km2": 4.0,
            "geometry_wkt": "POLYGON ((2 0, 6 0, 6 1, 2 1, 2 0))",
        },
        {
            "boundary_id": "ethekwini",
            "level": "municipality",
            "name": "eThekwini",
            "area_km2": 5.0,
            "geometry_wkt": "POLYGON ((0 0, 6 0, 6 1, 0 1, 0 0))",
        },
    ]


def detections() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "lat": [0.5, 0.6],
            "lon": [0.5, 0.6],
            "acq_date": ["2025-08-01", "2025-08-02"],
        }
    )


def test_detections_are_counted_per_ward_and_per_square_kilometre() -> None:
    rows = build_fire_rows(
        detections(), boundary_rows=boundaries(), spec=FIRE_SPEC, dataset=DATASET, run=RUN
    )

    by_scope = {row["scope_id"]: row for row in rows}
    assert by_scope["ethekwini-001"]["value"] == 2.0  # 2 detections over 1 km2
    assert by_scope["ethekwini-002"]["value"] == 0.0  # none, published as zero
    assert by_scope["ethekwini"]["value"] == 0.4  # 2 over the 5 km2 municipality
    assert all(row["basis"] == "observation" for row in rows)


def test_every_row_carries_the_caveats_that_make_it_readable() -> None:
    rows = build_fire_rows(
        detections(), boundary_rows=boundaries(), spec=FIRE_SPEC, dataset=DATASET, run=RUN
    )

    warnings = rows[0]["envelope_json"]
    assert "detection is not a fire" in warnings
    assert "zero is a detection result" in warnings
    assert "VIIRS" in warnings


def test_a_ward_with_no_detections_still_gets_a_row() -> None:
    rows = build_fire_rows(
        detections(), boundary_rows=boundaries(), spec=FIRE_SPEC, dataset=DATASET, run=RUN
    )

    ward_rows = [row for row in rows if row["scope_level"] == "ward"]
    assert len(ward_rows) == 2


def test_no_detections_at_all_produces_no_rows_rather_than_zero_years() -> None:
    rows = build_fire_rows(
        pd.DataFrame({"lat": [], "lon": [], "acq_date": []}),
        boundary_rows=boundaries(),
        spec=FIRE_SPEC,
        dataset=DATASET,
        run=RUN,
    )

    assert rows == []
