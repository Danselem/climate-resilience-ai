"""Fire assignment and density.

The point of fire being ward-level is that a detection falls inside a boundary
or it does not; these tests hold that line, including the detections that fall
outside every ward.
"""

from __future__ import annotations

import pandas as pd
from shapely.geometry import box

from climate_resilience.indicators.fire import Ward, annual_density, assign_wards


def wards() -> list[Ward]:
    return [
        Ward("ethekwini-001", "eThekwini 001", 100.0, box(0, 0, 1, 1)),
        Ward("ethekwini-002", "eThekwini 002", 200.0, box(1, 0, 3, 1)),
    ]


def detections(rows: list[tuple[float, float, str]]) -> pd.DataFrame:
    return pd.DataFrame(
        {
            "lat": [lat for lat, _, _ in rows],
            "lon": [lon for _, lon, _ in rows],
            "acq_date": [day for _, _, day in rows],
        }
    )


def test_a_detection_is_assigned_to_the_ward_that_contains_it() -> None:
    frame = detections([(0.5, 0.5, "2025-08-01"), (0.5, 2.0, "2025-08-01")])

    assigned = assign_wards(frame, wards())

    assert list(assigned["ward_id"]) == ["ethekwini-001", "ethekwini-002"]


def test_a_detection_outside_the_municipality_gets_no_ward() -> None:
    frame = detections([(5.0, 5.0, "2025-08-01")])

    assigned = assign_wards(frame, wards())

    assert assigned["ward_id"].isna().all()


def test_density_is_detections_per_square_kilometre_for_every_ward_year() -> None:
    frame = detections(
        [
            (0.5, 0.5, "2025-08-01"),
            (0.5, 0.6, "2025-08-02"),
            (0.5, 2.0, "2024-07-01"),
        ]
    )

    table = annual_density(frame, wards(), municipality_area_km2=400.0)

    ward_2025 = table[
        (table["scope_id"] == "ethekwini-001") & (table["year"] == 2025)
    ].iloc[0]
    ward_2024 = table[
        (table["scope_id"] == "ethekwini-001") & (table["year"] == 2024)
    ].iloc[0]
    metro_2025 = table[
        (table["scope_id"] == "ethekwini") & (table["year"] == 2025)
    ].iloc[0]

    assert ward_2025["detections"] == 2
    assert ward_2025["value"] == 0.02  # 2 detections over 100 km2
    # A ward with no detections in a year is published as zero, not omitted.
    assert ward_2024["detections"] == 0
    assert metro_2025["detections"] == 2
    assert metro_2025["value"] == 0.005


def test_an_empty_year_produces_no_rows_rather_than_a_zero_year() -> None:
    empty = pd.DataFrame({"lat": [], "lon": [], "acq_date": []})

    table = annual_density(empty, wards(), municipality_area_km2=400.0)

    assert table.empty
