"""Annual rainfall and dry-spell series, and trends over published series.

Two shapes of indicator live here:

* a *series* indicator, one value per calendar year per grid cell, aggregated to
  the municipality by area weight exactly as heat is;
* a *trend* indicator, one value per scope over the whole record, computed from
  rows that are already published. A trend is therefore reproducible from the
  mart without re-reading a raster.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import date
from typing import Any

import pandas as pd

from ..envelope import (
    DatasetRef,
    EvidenceEnvelope,
    Period,
    Quality,
    RunRef,
    Scope,
    Uncertainty,
)
from ..indicators import IndicatorSpec
from ..indicators.climate import sen_slope
from ..indicators.heat import area_weighted_mean
from ..spatial import native_resolution_label
from .build import GRID_WARNING, CellWeight, to_row

TREND_METHOD_ID = "sen_slope_mann_kendall"
TREND_METHOD_VERSION = "1.0.0"


def build_series_cell_rows(
    frame: pd.DataFrame,
    *,
    value_column: str,
    compute: Callable[[pd.Series], pd.DataFrame],
    spec: IndicatorSpec,
    weights: dict[str, CellWeight],
    datasets: list[DatasetRef],
    run: RunRef,
    min_coverage: float,
    cell_deg: float,
) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    resolution = native_resolution_label(cell_deg)

    for cell_key, group in frame.groupby("cell_id", sort=True):
        weight = weights.get(str(cell_key))
        if weight is None or weight.inside_fraction <= 0:
            continue

        series = group.set_index(pd.to_datetime(group["date"]))[value_column]
        annual = compute(series)

        warnings = [GRID_WARNING]
        if weight.inside_fraction < 0.999:
            warnings.append(
                f"grid cell {weight.inside_fraction:.3f} inside municipality; "
                "area weighting applied at aggregation"
            )

        for record in annual.itertuples(index=False):
            if record.status != "ok":
                continue
            envelope = EvidenceEnvelope(
                value=round(float(record.value), 3),
                unit=spec.unit,
                indicator_id=spec.indicator_id,
                method_id=spec.method_id,
                method_version=spec.method_version,
                hazard_type=spec.hazard_type,
                scope=Scope(
                    level="grid_cell",
                    id=str(cell_key),
                    name=f"ERA5 cell {weight.cell.lat:+.3f},{weight.cell.lon:+.3f}",
                    geometry_ref=None,
                ),
                period=_year_period(int(record.year)),
                datasets=datasets,
                quality=Quality(
                    n_samples=int(record.n_obs),
                    coverage_pct=round(float(record.coverage) * 100, 2),
                    missing_pct=round((1.0 - float(record.coverage)) * 100, 2),
                    native_resolution=resolution,
                    warnings=warnings,
                ),
                run=run,
            )
            rows.append(to_row(envelope))
    return rows


def build_series_municipality_rows(
    cell_rows: list[dict[str, Any]],
    *,
    spec: IndicatorSpec,
    weights: dict[str, CellWeight],
    municipality_name: str,
    datasets: list[DatasetRef],
    run: RunRef,
    cell_deg: float,
    years_total: int,
) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    if not cell_rows:
        return rows

    frame = pd.DataFrame(cell_rows)
    resolution = native_resolution_label(cell_deg)

    for year, group in frame.groupby(frame["period_start"].map(lambda d: d.year), sort=True):
        cell_ids = list(group["scope_id"])
        values = [float(v) for v in group["value"]]
        value = area_weighted_mean(values, [weights[c].area_km2 for c in cell_ids])

        withheld = years_total - len(cell_ids)
        warnings = [
            GRID_WARNING,
            "metro figure is an area-weighted mean across ERA5 grid cells, not a "
            "ward-level observation",
        ]
        if withheld > 0:
            warnings.append(f"{withheld} grid cell(s) withheld for low coverage in {year}")

        envelope = EvidenceEnvelope(
            value=round(value, 3),
            unit=spec.unit,
            indicator_id=spec.indicator_id,
            method_id=f"{spec.method_id}_area_weighted",
            method_version=spec.method_version,
            hazard_type=spec.hazard_type,
            scope=Scope(level="municipality", id="ethekwini", name=municipality_name),
            period=_year_period(int(year)),
            datasets=datasets,
            quality=Quality(
                n_samples=int(group["n_samples"].sum()),
                coverage_pct=round(float(group["coverage_pct"].mean()), 2),
                missing_pct=round(float(group["missing_pct"].mean()), 2),
                native_resolution=resolution,
                warnings=warnings,
            ),
            run=run,
        )
        row = to_row(envelope)
        row["basis"] = "derived"
        row["uncertainty_lower"] = round(min(values), 3)
        row["uncertainty_upper"] = round(max(values), 3)
        rows.append(row)
    return rows


def build_trend_rows(
    source_rows: list[dict[str, Any]],
    *,
    spec: IndicatorSpec,
    datasets: list[DatasetRef],
    run: RunRef,
    source_indicator_id: str,
) -> list[dict[str, Any]]:
    """Sen's slope and Mann–Kendall p for every scope that has a series.

    A non-significant slope is published with its p-value rather than withheld:
    "no detectable trend" is a finding, and withholding it would leave the
    question unanswerable rather than answered honestly.
    """
    rows: list[dict[str, Any]] = []
    if not source_rows:
        return rows

    frame = pd.DataFrame(source_rows)
    frame["year"] = frame["period_start"].map(lambda d: d.year)
    frame = frame.sort_values("year")

    for (level, scope_id), group in frame.groupby(["scope_level", "scope_id"], sort=True):
        if len(group) < 10:
            continue
        result = sen_slope(
            group["year"].to_numpy(), group["value"].astype(float).to_numpy()
        )
        warnings = [
            "Mann-Kendall p = "
            f"{result.p_value:.4f}"
            + ("" if result.significant else "; not significant at p < 0.05"),
            "no autocorrelation correction; annual series are treated as independent",
            f"trend over {result.n} complete years of reanalysis, not a forecast",
        ]
        envelope = EvidenceEnvelope(
            value=round(result.slope_per_decade, 4),
            unit=f"{group.iloc[0]['unit']} per decade",
            indicator_id=spec.indicator_id,
            method_id=TREND_METHOD_ID,
            method_version=TREND_METHOD_VERSION,
            hazard_type=spec.hazard_type,
            scope=Scope(
                level=str(level),
                id=str(scope_id),
                name=str(group.iloc[0]["scope_name"]),
            ),
            period=Period(
                start=date(int(group["year"].min()), 1, 1),
                end=date(int(group["year"].max()), 12, 31),
                basis="reanalysis",
            ),
            datasets=datasets,
            # The interval belongs in the envelope, not only in the row: it is
            # what a reader is told when the number is restated.
            uncertainty=Uncertainty(
                type="sen_slope_95_rank_interval",
                lower=round(result.lower, 4),
                upper=round(result.upper, 4),
            ),
            quality=Quality(
                n_samples=int(result.n),
                coverage_pct=100.0,
                missing_pct=0.0,
                native_resolution=str(group.iloc[0]["native_resolution"]),
                warnings=warnings,
            ),
            run=run,
        )
        row = to_row(envelope)
        row["basis"] = "derived"
        row["method_version"] = TREND_METHOD_VERSION
        row["indicator_id"] = spec.indicator_id
        row["source_indicator"] = source_indicator_id
        rows.append(row)
    return rows


def _year_period(year: int) -> Period:
    return Period(start=date(year, 1, 1), end=date(year, 12, 31), basis="reanalysis")
