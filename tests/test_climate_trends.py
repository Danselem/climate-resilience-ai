"""Trend and rainfall methods, checked against series whose answer is known.

These tests are the load-bearing ones for the trend indicators: if the slope or
the p-value is wrong here, every published trend is wrong, and no amount of
integration testing would reveal it.
"""

from __future__ import annotations

import pandas as pd
import pytest

from climate_resilience.indicators.climate import (
    annual_dry_spell_lengths,
    annual_precipitation_totals,
    mann_kendall,
    sen_slope,
)


def daily(values: list[float], start: str = "2000-01-01") -> pd.Series:
    index = pd.date_range(start, periods=len(values), freq="D")
    return pd.Series(values, index=index)


def test_an_exact_linear_series_has_that_slope_per_decade() -> None:
    years = list(range(1980, 2026))
    values = [3.0 + 0.5 * (year - 1980) for year in years]

    result = sen_slope(years, values)

    assert result.slope_per_decade == pytest.approx(5.0)
    assert result.lower <= 5.0 <= result.upper
    assert result.p_value < 0.01


def test_a_flat_series_is_not_reported_as_a_trend() -> None:
    years = list(range(1980, 2026))
    values = [4.0] * len(years)

    result = sen_slope(years, values)

    assert result.slope_per_decade == pytest.approx(0.0)
    assert result.p_value > 0.05
    assert not result.significant


def test_one_outlier_does_not_dominate_the_slope() -> None:
    """Sen's slope is a median of pairwise slopes, so it resists one bad year."""
    years = list(range(1980, 2026))
    values = [10.0] * len(years)
    values[20] = 1000.0

    result = sen_slope(years, values)

    assert abs(result.slope_per_decade) < 1.0


def test_mann_kendall_detects_a_monotone_decline() -> None:
    values = [float(v) for v in range(40, 0, -1)]

    s, p = mann_kendall(values)

    assert s < 0
    assert p < 0.01


def test_mann_kendall_returns_no_evidence_for_a_short_series() -> None:
    s, p = mann_kendall([1.0, 2.0, 3.0])

    assert s == 0.0
    assert p == 1.0


def test_a_trend_needs_at_least_four_years() -> None:
    with pytest.raises(ValueError, match="four years"):
        sen_slope([2020, 2021, 2022], [1.0, 2.0, 3.0])


def test_annual_totals_sum_the_year_and_withhold_a_partial_one() -> None:
    full = daily([2.0] * 365, start="2001-01-01")
    partial = daily([2.0] * 100, start="2002-01-01")
    series = pd.concat([full, partial])

    totals = annual_precipitation_totals(series)

    ok = totals[totals["year"] == 2001].iloc[0]
    withheld = totals[totals["year"] == 2002].iloc[0]
    assert ok["value"] == pytest.approx(730.0)
    assert ok["status"] == "ok"
    assert withheld["status"] == "withheld"


def test_dry_spells_do_not_run_across_the_year_boundary() -> None:
    # 31 dry days in December 2001, 31 in January 2002: two spells of 31, not 62.
    december = daily([0.0] * 31, start="2001-12-01")
    january = daily([0.0] * 31, start="2002-01-01")
    series = pd.concat([december, january])

    spells = annual_dry_spell_lengths(series)

    assert spells[spells["year"] == 2001].iloc[0]["value"] == 31.0
    assert spells[spells["year"] == 2002].iloc[0]["value"] == 31.0


def test_a_wet_day_breaks_a_dry_run() -> None:
    values = [0.0] * 10 + [5.0] + [0.0] * 4
    series = daily(values)

    spells = annual_dry_spell_lengths(series)

    assert spells.iloc[0]["value"] == 10.0


def test_the_dry_threshold_is_inclusive_below_one_millimetre() -> None:
    values = [0.5] * 5 + [1.0] + [0.5] * 3

    spells = annual_dry_spell_lengths(daily(values))

    assert spells.iloc[0]["value"] == 5.0
