"""Indicator registry.

Every published number comes from a registered definition. Definitions are
versioned: changing a method means a new version, so old results stay
interpretable.
"""

from __future__ import annotations

from dataclasses import dataclass

from ..envelope import HazardType


@dataclass(frozen=True)
class IndicatorSpec:
    indicator_id: str
    hazard_type: HazardType
    unit: str
    description: str
    method_id: str
    method_version: str
    default_threshold: float | None = None
    citation: str = ""


HEAT_SPEC = IndicatorSpec(
    indicator_id="hot_days_tmax_ge_35c",
    hazard_type="heat",
    unit="days",
    description="Number of days per calendar year with daily maximum temperature >= threshold",
    method_id="annual_extreme_day_count",
    method_version="1.0.0",
    default_threshold=35.0,
    citation="ETCCDI warm-day variant; threshold fixed at 35 degC (absolute, not percentile)",
)

POPULATION_SPEC = IndicatorSpec(
    indicator_id="population_count_worldpop",
    hazard_type="none",
    unit="persons",
    description="Resident population allocated to a scope from the WorldPop 1 km grid",
    method_id="worldpop_areal_allocation",
    method_version="1.0.0",
    citation="WorldPop 2020 UN-adjusted, 1 km aggregated, CC BY 4.0",
)

FLOOD_AREA_SPEC = IndicatorSpec(
    indicator_id="flood_exposed_area_pct",
    hazard_type="flood",
    unit="percent",
    description="Share of a scope's area with modelled inundation depth at or above the threshold",
    method_id="aqueduct_inundation_area_share",
    method_version="1.0.0",
    default_threshold=0.0,
    citation="WRI Aqueduct Floods v2 hazard maps; riverine and coastal only, never summed",
)

FLOOD_POPULATION_SPEC = IndicatorSpec(
    indicator_id="flood_exposed_population",
    hazard_type="flood",
    unit="persons",
    description=(
        "WorldPop persons in 1 km hazard cells with inundation depth at or above "
        "the threshold"
    ),
    method_id="aqueduct_population_in_zone",
    method_version="1.0.0",
    default_threshold=0.0,
    citation="WRI Aqueduct Floods v2 hazard maps; population areally interpolated from WorldPop",
)

PRECIPITATION_SPEC = IndicatorSpec(
    indicator_id="annual_precipitation_mm",
    hazard_type="drought",
    unit="mm",
    description="Calendar-year precipitation total, complete years only",
    method_id="annual_precipitation_sum",
    method_version="1.0.0",
    citation="ETCCDI PRCPTOT variant over a calendar year; ERA5 reanalysis via Open-Meteo",
)

DRY_SPELL_SPEC = IndicatorSpec(
    indicator_id="max_consecutive_dry_days",
    hazard_type="drought",
    unit="days",
    description="Longest run of consecutive days below 1 mm within a calendar year",
    method_id="max_consecutive_dry_days",
    method_version="1.0.0",
    citation="ETCCDI CDD, threshold 1 mm; runs do not cross the year boundary",
)

HOT_DAYS_TREND_SPEC = IndicatorSpec(
    indicator_id="hot_days_trend_per_decade",
    hazard_type="heat",
    unit="days per decade",
    description="Sen's slope of annual hot-day counts, with Mann-Kendall significance",
    method_id="sen_slope_mann_kendall",
    method_version="1.0.0",
    citation="Sen (1968) slope; Mann (1945) and Kendall (1975) trend test",
)

PRECIPITATION_TREND_SPEC = IndicatorSpec(
    indicator_id="precipitation_trend_per_decade",
    hazard_type="drought",
    unit="mm per decade",
    description="Sen's slope of annual precipitation totals",
    method_id="sen_slope_mann_kendall",
    method_version="1.0.0",
    citation="Sen (1968) slope; Mann (1945) and Kendall (1975) trend test",
)

DRY_SPELL_TREND_SPEC = IndicatorSpec(
    indicator_id="dry_days_trend_per_decade",
    hazard_type="drought",
    unit="days per decade",
    description="Sen's slope of the annual longest dry spell",
    method_id="sen_slope_mann_kendall",
    method_version="1.0.0",
    citation="Sen (1968) slope; Mann (1945) and Kendall (1975) trend test",
)

FIRE_SPEC = IndicatorSpec(
    indicator_id="fire_detections_per_km2",
    hazard_type="fire",
    unit="detections/km2/year",
    description="Active-fire detections per square kilometre in a calendar year",
    method_id="firms_point_in_ward_density",
    method_version="1.0.0",
    citation="NASA FIRMS VIIRS S-NPP 375 m, standard processing; detection counts, not fire counts",
)

REGISTRY: dict[str, IndicatorSpec] = {
    HEAT_SPEC.indicator_id: HEAT_SPEC,
    POPULATION_SPEC.indicator_id: POPULATION_SPEC,
    FLOOD_AREA_SPEC.indicator_id: FLOOD_AREA_SPEC,
    FLOOD_POPULATION_SPEC.indicator_id: FLOOD_POPULATION_SPEC,
    PRECIPITATION_SPEC.indicator_id: PRECIPITATION_SPEC,
    DRY_SPELL_SPEC.indicator_id: DRY_SPELL_SPEC,
    HOT_DAYS_TREND_SPEC.indicator_id: HOT_DAYS_TREND_SPEC,
    PRECIPITATION_TREND_SPEC.indicator_id: PRECIPITATION_TREND_SPEC,
    DRY_SPELL_TREND_SPEC.indicator_id: DRY_SPELL_TREND_SPEC,
    FIRE_SPEC.indicator_id: FIRE_SPEC,
}


def get(indicator_id: str) -> IndicatorSpec:
    try:
        return REGISTRY[indicator_id]
    except KeyError as exc:
        raise KeyError(f"indicator not registered: {indicator_id}") from exc
