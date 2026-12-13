"""Tests for the Our World in Data provider on real data (issue #17)."""

from __future__ import annotations

import pytest

from recheck import sources, verdict


def test_owid_entries_are_marked() -> None:
    """Every indicator names its provider."""
    providers = {entry["source"] for entry in sources.INDICATORS.values()}
    assert providers == {"wb", "owid"}
    assert len([e for e in sources.INDICATORS.values() if e["source"] == "owid"]) >= 5


def test_owid_table_has_countries_and_world() -> None:
    """The OWID CSV parses into per-country series including the world."""
    table = sources.owid_table("co2-emissions-per-capita")
    assert 2022 in table["PER"] and 2022 in table["OWID_WRL"]


@pytest.mark.parametrize(
    ("params", "expected"),
    [
        (
            {
                "indicator": "co2_per_capita",
                "country": "USA",
                "year": 2022,
                "comparator": "gt",
                "value": 10,
            },
            "TRUE",
        ),
        (
            {
                "indicator": "renewable_electricity",
                "country": "PER",
                "year": 2023,
                "comparator": "gt",
                "value": 50,
            },
            "TRUE",
        ),
        (
            {
                "indicator": "internet_users",
                "country": "PER",
                "year": 2023,
                "comparator": "lt",
                "value": 50,
            },
            "FALSE",
        ),
        (
            {
                "kind": "compare",
                "indicator": "co2_per_capita",
                "country": "CHN",
                "other_country": "USA",
                "year": 2022,
                "comparator": "gt",
                "value": 1,
            },
            "FALSE",
        ),
        (
            {
                "kind": "rank",
                "indicator": "co2_total",
                "country": "CHN",
                "year": 2022,
                "position": 1,
            },
            "TRUE",
        ),
        (
            {
                "kind": "change",
                "indicator": "co2_total",
                "country": "WLD",
                "start_year": 2000,
                "end_year": 2022,
                "change_type": "percent",
                "comparator": "gt",
                "value": 20,
            },
            "TRUE",
        ),
    ],
)
def test_owid_claims(params: dict, expected: str) -> None:
    """OWID-backed claims of every kind give the expected verdict on real data."""
    result = verdict.main(params)
    assert result["verdict"] == expected, result
    assert result["provider"] == "owid"
    assert result["source"].startswith("https://ourworldindata.org/grapher/")


def test_owid_missing_year_cannot_verify() -> None:
    """A year outside the series is CANNOT_VERIFY."""
    result = verdict.main(
        {
            "indicator": "homicide_rate",
            "country": "PER",
            "year": 1800,
            "comparator": "gt",
            "value": 1,
        }
    )
    assert result["verdict"] == "CANNOT_VERIFY"
