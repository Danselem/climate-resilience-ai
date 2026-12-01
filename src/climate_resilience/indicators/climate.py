"""Trend estimation and annual rainfall/dry-spell indicators.

Mann–Kendall and Sen's slope, not ordinary least squares:

* Sen's slope is the median of all pairwise slopes, so one anomalous year moves
  it less than it moves a regression coefficient.
* Mann–Kendall is rank-based, so it tests for a monotone trend without assuming
  the residuals are normal — annual rainfall is not.

Both assume observations are independent. Annual series are close enough to
that for a caveat, not close enough to ignore: the p-value is reported with the
caveat rather than corrected for autocorrelation, which would be a different
method (see ADR-013).

A year is published only when it is complete and meets the coverage threshold,
using the same rule as the heat indicator.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np
import pandas as pd

SERIES_COLUMNS = ["year", "value", "n_obs", "coverage", "complete", "status"]

DRY_DAY_THRESHOLD_MM = 1.0


@dataclass(frozen=True)
class TrendResult:
    slope_per_decade: float
    lower: float
    upper: float
    p_value: float
    n: int

    @property
    def significant(self) -> bool:
        return self.p_value < 0.05


def annual_precipitation_totals(
    daily_precip: pd.Series, *, min_coverage: float = 0.90
) -> pd.DataFrame:
    """Calendar-year rainfall totals, withholding incomplete years."""
    return _annual(
        daily_precip,
        aggregate=lambda series: float(series.sum()),
        min_coverage=min_coverage,
    )


def annual_dry_spell_lengths(
    daily_precip: pd.Series,
    *,
    threshold_mm: float = DRY_DAY_THRESHOLD_MM,
    min_coverage: float = 0.90,
) -> pd.DataFrame:
    """Longest run of consecutive days below ``threshold_mm`` in each year.

    Runs are computed within a calendar year, not across the boundary: a dry
    spell spanning New Year is two spells. That is the definition used by the
    ETCCDI CDD index, and it is stated here because the alternative is
    defensible and would give different numbers.
    """
    return _annual(
        daily_precip,
        aggregate=lambda series: float(_longest_dry_run(series, threshold_mm)),
        min_coverage=min_coverage,
    )


def _annual(
    series: pd.Series,
    *,
    aggregate,  # type: ignore[no-untyped-def]
    min_coverage: float,
) -> pd.DataFrame:
    if series.empty:
        return pd.DataFrame(columns=SERIES_COLUMNS)
    if not isinstance(series.index, pd.DatetimeIndex):
        raise TypeError("the series must have a DatetimeIndex")

    values = pd.to_numeric(series, errors="coerce").sort_index()
    if values.index.has_duplicates:
        duplicates = list(values.index[values.index.duplicated()].unique()[:5])
        raise ValueError(f"duplicate dates in daily series: {duplicates}")

    frame = pd.DataFrame({"value": values, "year": values.index.year})
    grouped = frame.groupby("year", sort=True)["value"]

    result = pd.DataFrame(
        {
            "value": grouped.apply(aggregate),
            "n_obs": grouped.apply(lambda s: int(s.notna().sum())),
            "complete": grouped.apply(
                lambda s: (s.index.min().month, s.index.min().day) == (1, 1)
                and (s.index.max().month, s.index.max().day) == (12, 31)
            ),
        }
    ).reset_index()

    result["days_in_year"] = result["year"].apply(
        lambda year: 366 if _leap(int(year)) else 365
    )
    result["coverage"] = result["n_obs"] / result["days_in_year"]
    result["status"] = np.where(
        result["complete"] & (result["coverage"] >= min_coverage), "ok", "withheld"
    )
    return result[SERIES_COLUMNS]


def _longest_dry_run(series: pd.Series, threshold_mm: float) -> int:
    dry = series < threshold_mm
    longest = current = 0
    for is_dry in dry.to_numpy():
        if bool(is_dry):
            current += 1
            longest = max(longest, current)
        else:
            current = 0
    return longest


def _leap(year: int) -> bool:
    return year % 4 == 0 and (year % 100 != 0 or year % 400 == 0)


def mann_kendall(values: list[float] | np.ndarray) -> tuple[float, float]:
    """Return (S statistic, two-sided p-value) with the tie correction."""
    data = np.asarray([v for v in values if v is not None and not math.isnan(v)], dtype=float)
    n = len(data)
    if n < 4:
        return 0.0, 1.0

    s = 0.0
    for i in range(n - 1):
        s += float(np.sum(np.sign(data[i + 1 :] - data[i])))

    _, counts = np.unique(data, return_counts=True)
    ties = float(np.sum(counts * (counts - 1) * (2 * counts + 5)))
    variance = (n * (n - 1) * (2 * n + 5) - ties) / 18.0
    if variance <= 0:
        return s, 1.0

    if s > 0:
        z = (s - 1) / math.sqrt(variance)
    elif s < 0:
        z = (s + 1) / math.sqrt(variance)
    else:
        z = 0.0
    # Two-sided normal tail, without pulling in scipy for one erfc.
    p = math.erfc(abs(z) / math.sqrt(2))
    return s, p


def sen_slope(years: list[int] | np.ndarray, values: list[float] | np.ndarray) -> TrendResult:
    """Sen's slope in units per decade, with a 95% rank-based interval."""
    x = np.asarray(years, dtype=float)
    y = np.asarray(values, dtype=float)
    keep = ~np.isnan(y)
    x, y = x[keep], y[keep]
    n = len(y)
    if n < 4:
        raise ValueError("a trend needs at least four years")

    slopes = []
    for i in range(n - 1):
        dx = x[i + 1 :] - x[i]
        dy = y[i + 1 :] - y[i]
        slopes.extend((dy / dx).tolist())
    slopes.sort()
    slope = float(np.median(slopes)) * 10.0

    # Gilbert's rank-based confidence interval for Sen's slope.
    s, _ = mann_kendall(y)
    _, counts = np.unique(y, return_counts=True)
    ties = float(np.sum(counts * (counts - 1) * (2 * counts + 5)))
    variance = (n * (n - 1) * (2 * n + 5) - ties) / 18.0
    c = 1.96 * math.sqrt(max(variance, 0.0))
    count = len(slopes)
    low_index = int((count - c) / 2)
    high_index = int((count + c) / 2)
    low = slopes[max(0, min(low_index, count - 1))]
    high = slopes[max(0, min(high_index, count - 1))]

    _, p_value = mann_kendall(y)
    return TrendResult(
        slope_per_decade=slope,
        lower=float(low) * 10.0,
        upper=float(high) * 10.0,
        p_value=float(p_value),
        n=n,
    )
