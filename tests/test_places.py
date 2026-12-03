"""Places: name resolution and aggregation rules.

Hermetic on purpose. These tests ran against the real mart, which exists on a
developer's machine and does not exist in CI — so the suite passed locally and
failed on every push. The aggregation rules are pure logic over a handful of
rows, so they are tested against a database this file creates.

The rules are the point. Summing people is right; averaging twelve ward
percentages is wrong, and it is wrong in a way that looks plausible.
"""

from __future__ import annotations

from datetime import UTC, date, datetime

import pytest
from sqlalchemy import insert
from sqlalchemy.engine import Engine

from climate_resilience.envelope import (
    DatasetRef,
    EvidenceEnvelope,
    Period,
    Quality,
    RunRef,
    Scope,
)
from climate_resilience.mart.build import to_row
from climate_resilience.store import repository
from climate_resilience.store.models import boundary
from climate_resilience.tools import get_indicator, places, resolve_scope

DATASETS = [
    DatasetRef(
        id="worldpop",
        version="2020",
        checksum="abc",
        source_url="https://example.invalid",
        licence="CC BY 4.0",
    )
]
RUN = RunRef(
    git_commit="deadbeef",
    run_id="run-place",
    created_at=datetime(2026, 1, 1, tzinfo=UTC),
    inputs_hash="inputs",
)


def envelope(ward_id: str, value: float, indicator: str) -> EvidenceEnvelope:
    return EvidenceEnvelope(
        value=value,
        unit="persons" if indicator == "population_count_worldpop" else "percent",
        indicator_id=indicator,
        method_id="test_method",
        method_version="1.0.0",
        hazard_type="none" if indicator == "population_count_worldpop" else "flood",
        scope=Scope(level="ward", id=ward_id, name=ward_id),
        period=Period(
            start=date(2020, 1, 1), end=date(2020, 12, 31), basis="observation"
        ),
        datasets=DATASETS,
        quality=Quality(
            n_samples=1,
            coverage_pct=100.0,
            missing_pct=0.0,
            native_resolution="1 km",
            warnings=[],
        ),
        run=RUN,
    )


@pytest.fixture
def engine() -> Engine:
    """An in-memory mart seeded with just the wards Umlazi covers."""
    engine = repository.make_engine("sqlite://")
    repository.ensure_schema(engine)

    place = places.match("Umlazi")
    assert place is not None

    wards = [
        {
            "boundary_id": f"ethekwini-{number:03d}",
            "level": "ward",
            "name": f"eThekwini {number:03d}",
            "code": number,
            "parent_id": "ethekwini",
            "vintage": "adm4-2020",
            "dataset_id": "geoboundaries_zaf_adm4",
            "dataset_version": "adm4-2020",
            "crs": "EPSG:4326",
            "area_km2": 4.0,
            "geometry_wkt": "POLYGON ((0 0, 1 0, 1 1, 0 0))",
        }
        for number in place.wards
    ]
    with engine.begin() as connection:
        connection.execute(insert(boundary), wards)

    population = [
        to_row(envelope(ward["boundary_id"], 1000.0, "population_count_worldpop"))
        for ward in wards
    ]
    repository.replace_build(
        engine,
        population,
        indicator_id="population_count_worldpop",
        method_version="1.0.0",
    )
    return engine


def test_the_gazetteer_loads_and_names_its_source() -> None:
    loaded = places.load()

    assert "umlazi" in loaded
    assert loaded["umlazi"].wards
    assert loaded["umlazi"].area_km2 > 0


def test_a_place_matches_case_insensitively_and_nothing_else_does() -> None:
    assert places.match("UMlazi") is not None
    assert places.match("Atlantis") is None


def test_people_are_summed_across_the_wards_of_a_place(engine: Engine) -> None:
    place = places.match("Umlazi")
    assert place is not None

    aggregated = get_indicator(
        engine, indicator_id="population_count_worldpop", scope_id="place:umlazi"
    )

    assert aggregated.status == "ok"
    assert aggregated.envelopes[0].value == pytest.approx(1000.0 * len(place.wards))
    assert "summed" in aggregated.envelopes[0].quality.warnings[-2]


def test_a_percentage_is_area_weighted_not_a_mean_of_percentages() -> None:
    place = places.match("Umlazi")
    assert place is not None
    rows = [
        {"scope_id": f"ethekwini-{number:03d}", "value": 0.0}
        for number in place.wards
    ]
    rows[0]["value"] = 100.0
    areas = {row["scope_id"]: 1.0 for row in rows}
    areas[rows[0]["scope_id"]] = 10.0

    value, rule = places.aggregate(
        "flood_exposed_area_pct", rows, place=place, areas=areas
    )

    # One 10 km2 ward fully exposed, the rest 1 km2 and dry: 10/(10 + n - 1),
    # not the mean of the percentages, which would be 100/len(rows).
    total_area = 10.0 + (len(rows) - 1)
    assert value == pytest.approx(100.0 * 10 / total_area, abs=0.01)
    assert value != pytest.approx(100.0 / len(rows), abs=0.01)
    assert "area-weighted" in rule


def test_a_density_sums_detections_and_divides_by_total_area() -> None:
    place = places.match("Umlazi")
    assert place is not None
    rows = [
        {"scope_id": f"ethekwini-{number:03d}", "value": 2.0} for number in place.wards
    ]
    areas = {row["scope_id"]: 2.0 for row in rows}

    value, _ = places.aggregate(
        "fire_detections_per_km2", rows, place=place, areas=areas
    )

    assert value == pytest.approx(2.0)


def test_a_trend_is_refused_for_a_place_rather_than_invented(engine: Engine) -> None:
    result = get_indicator(
        engine, indicator_id="hot_days_trend_per_decade", scope_id="place:umlazi"
    )

    assert result.status == "insufficient"
    assert "not published per place" in (result.message or "")


def test_a_place_name_resolves_to_a_place_scope(engine: Engine) -> None:
    result = resolve_scope(engine, query="Umlazi")

    assert result.status == "ok"
    assert result.scopes[0].level == "place"
    assert result.scopes[0].id == "place:umlazi"
    assert result.scopes[0].area_km2 and result.scopes[0].area_km2 > 10


def test_an_unknown_place_is_refused_not_guessed(engine: Engine) -> None:
    result = resolve_scope(engine, query="Umzinto")

    assert result.status == "insufficient"
