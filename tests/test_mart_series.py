"""Annual series and trend rows.

The indicator maths is tested elsewhere; this checks the projection into mart
rows — the part that decides what a citation actually says.
"""

from __future__ import annotations

from datetime import UTC, date, datetime

import pandas as pd
import pytest

from climate_resilience.envelope import DatasetRef, RunRef
from climate_resilience.indicators import DRY_SPELL_SPEC, PRECIPITATION_SPEC
from climate_resilience.indicators.climate import annual_precipitation_totals
from climate_resilience.mart.build import CellWeight
from climate_resilience.mart.series import build_series_cell_rows, build_trend_rows
from climate_resilience.spatial import Cell

DATASETS = [
    DatasetRef(
        id="era5_openmeteo_precip",
        version="v1",
        checksum="abc",
        source_url="https://example.invalid",
        licence="CC BY 4.0",
    )
]
RUN = RunRef(
    git_commit="deadbeef",
    run_id="run-1",
    created_at=datetime(2026, 1, 1, tzinfo=UTC),
    inputs_hash="x",
)


def make_cell() -> Cell:
    return Cell(cell_id="cell_test", lat=-29.9, lon=31.0, size_deg=0.25)


def weights() -> dict[str, CellWeight]:
    cell = make_cell()
    return {cell.cell_id: CellWeight(cell=cell, inside_fraction=1.0, area_km2=2500.0)}


def frame(days: int = 365, value: float = 2.0) -> pd.DataFrame:
    return pd.DataFrame(
        {
            "cell_id": [make_cell().cell_id] * days,
            "date": pd.date_range("2001-01-01", periods=days).date,
            "precip_mm": [value] * days,
        }
    )


def test_a_series_row_carries_its_scope_period_and_provenance() -> None:
    rows = build_series_cell_rows(
        frame(),
        value_column="precip_mm",
        compute=annual_precipitation_totals,
        spec=PRECIPITATION_SPEC,
        weights=weights(),
        datasets=DATASETS,
        run=RUN,
        min_coverage=0.9,
        cell_deg=0.25,
    )

    assert len(rows) == 1
    row = rows[0]
    assert row["indicator_id"] == "annual_precipitation_mm"
    assert row["scope_level"] == "grid_cell"
    assert row["value"] == pytest.approx(730.0)
    assert row["period_end"] == date(2001, 12, 31)
    assert row["unit"] == "mm"


def test_a_cell_outside_the_municipality_is_not_published() -> None:
    outside = weights()
    for weight in outside.values():
        weight_outside = CellWeight(weight.cell, inside_fraction=0.0, area_km2=0.0)
    outside = {key: weight_outside for key in outside}

    rows = build_series_cell_rows(
        frame(),
        value_column="precip_mm",
        compute=annual_precipitation_totals,
        spec=PRECIPITATION_SPEC,
        weights=outside,
        datasets=DATASETS,
        run=RUN,
        min_coverage=0.9,
        cell_deg=0.25,
    )

    assert rows == []


def source_rows(years: int = 20, slope: float = 0.5) -> list[dict]:
    return [
        {
            "scope_level": "municipality",
            "scope_id": "ethekwini",
            "scope_name": "eThekwini",
            "period_start": date(2000 + index, 1, 1),
            "period_end": date(2000 + index, 12, 31),
            "value": 10.0 + slope * index,
            "unit": "days",
            "native_resolution": "0.25 deg",
        }
        for index in range(years)
    ]


def test_a_trend_row_states_slope_interval_and_significance() -> None:
    rows = build_trend_rows(
        source_rows(),
        spec=DRY_SPELL_SPEC,
        datasets=DATASETS,
        run=RUN,
        source_indicator_id="max_consecutive_dry_days",
    )

    assert len(rows) == 1
    row = rows[0]
    assert row["value"] == pytest.approx(5.0, abs=0.01)
    assert row["unit"] == "days per decade"
    assert row["method_version"] == "1.0.0"
    envelope = row["envelope_json"]
    assert "sen_slope_mann_kendall" in envelope
    assert "sen_slope_95_rank_interval" in envelope
    assert "not significant" not in envelope


def test_a_flat_series_is_published_as_not_significant() -> None:
    rows = build_trend_rows(
        source_rows(slope=0.0),
        spec=DRY_SPELL_SPEC,
        datasets=DATASETS,
        run=RUN,
        source_indicator_id="max_consecutive_dry_days",
    )

    assert rows
    assert "not significant at p < 0.05" in rows[0]["envelope_json"]


def test_a_scope_with_too_few_years_gets_no_trend() -> None:
    rows = build_trend_rows(
        source_rows(years=4),
        spec=DRY_SPELL_SPEC,
        datasets=DATASETS,
        run=RUN,
        source_indicator_id="max_consecutive_dry_days",
    )

    assert rows == []


def test_no_source_rows_is_not_an_error_but_produces_nothing() -> None:
    assert build_trend_rows(
        [],
        spec=DRY_SPELL_SPEC,
        datasets=DATASETS,
        run=RUN,
        source_indicator_id="max_consecutive_dry_days",
    ) == []
