"""Places: name resolution and aggregation rules.

The rules are the point. Summing people is right; averaging twelve ward
percentages is wrong, and it is wrong in a way that looks plausible.
"""

from __future__ import annotations

import pytest
from sqlalchemy import Engine

from climate_resilience.store import repository
from climate_resilience.tools import get_indicator, places, resolve_scope

MART = "data/mart.db"


@pytest.fixture(scope="module")
def engine() -> Engine:
    return repository.make_engine(f"sqlite:///{MART}")


def test_the_gazetteer_loads_and_names_its_source() -> None:
    loaded = places.load()

    assert "umlazi" in loaded
    assert loaded["umlazi"].wards
    assert loaded["umlazi"].area_km2 > 0


def test_a_place_matches_case_insensitively_and_nothing_else_does() -> None:
    assert places.match("UMlazi") is not None
    assert places.match("Atlantis") is None


def test_people_are_summed_across_the_wards_of_a_place(engine) -> None:
    place = places.match("Umlazi")
    assert place is not None
    ward_ids = [f"ethekwini-{number:03d}" for number in place.wards]

    aggregated = get_indicator(
        engine, indicator_id="population_count_worldpop", scope_id="place:umlazi"
    )
    individual = sum(
        get_indicator(
            engine, indicator_id="population_count_worldpop", scope_id=ward
        ).envelopes[0].value
        for ward in ward_ids
    )

    assert aggregated.status == "ok"
    assert aggregated.envelopes[0].value == pytest.approx(individual, abs=1.0)


def test_a_percentage_is_area_weighted_not_a_mean_of_percentages(engine) -> None:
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


def test_a_density_sums_detections_and_divides_by_total_area(engine) -> None:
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


def test_a_trend_is_refused_for_a_place_rather_than_invented(engine) -> None:
    result = get_indicator(
        engine, indicator_id="hot_days_trend_per_decade", scope_id="place:umlazi"
    )

    assert result.status == "insufficient"
    assert "not published per place" in (result.message or "")


def test_a_place_name_resolves_to_a_place_scope(engine) -> None:
    result = resolve_scope(engine, query="Umlazi")

    assert result.status == "ok"
    assert result.scopes[0].level == "place"
    assert result.scopes[0].id == "place:umlazi"
    assert result.scopes[0].area_km2 and result.scopes[0].area_km2 > 10


def test_an_unknown_place_is_refused_not_guessed(engine) -> None:
    result = resolve_scope(engine, query="Umzinto")

    assert result.status == "insufficient"
