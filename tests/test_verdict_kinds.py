"""Tests for change, compare and rank claims on real World Bank data (issue #12)."""

from __future__ import annotations

import pytest

from recheck import verdict


@pytest.mark.parametrize(
    ("params", "expected"),
    [
        (
            {
                "kind": "change",
                "indicator": "gdp_usd",
                "country": "USA",
                "start_year": 2000,
                "end_year": 2023,
                "change_type": "multiple",
                "comparator": "gt",
                "value": 2,
            },
            "TRUE",
        ),
        (
            {
                "kind": "change",
                "indicator": "inflation",
                "country": "ARG",
                "start_year": 2022,
                "end_year": 2023,
                "change_type": "multiple",
                "comparator": "eq",
                "value": 2,
            },
            "MISLEADING",
        ),
        (
            {
                "kind": "change",
                "indicator": "population",
                "country": "PER",
                "start_year": 2013,
                "end_year": 2023,
                "change_type": "percent",
                "comparator": "eq",
                "value": 20,
            },
            "FALSE",
        ),
        (
            {
                "kind": "change",
                "indicator": "unemployment",
                "country": "BRA",
                "start_year": 2015,
                "end_year": 2023,
                "change_type": "absolute",
                "comparator": "lt",
                "value": 0,
            },
            "TRUE",
        ),
    ],
)
def test_change_claims(params: dict, expected: str) -> None:
    """Changes between two years are computed from both observations."""
    result = verdict.main(params)
    assert result["verdict"] == expected
    assert result["start"]["year"] == params["start_year"]
    assert result["end"]["year"] == params["end_year"]


def test_change_reports_the_computation() -> None:
    """The result carries both values and the computed change."""
    result = verdict.main(
        {
            "kind": "change",
            "indicator": "gdp_usd",
            "country": "USA",
            "start_year": 2000,
            "end_year": 2023,
            "change_type": "multiple",
            "comparator": "gt",
            "value": 2,
        }
    )
    assert result["actual"] == pytest.approx(2.713, abs=0.01)
    assert result["start"]["value"] < result["end"]["value"]


@pytest.mark.parametrize(
    ("params", "expected"),
    [
        (
            {
                "kind": "compare",
                "indicator": "inflation",
                "country": "PER",
                "other_country": "CHL",
                "year": 2022,
                "comparator": "gt",
                "value": 1,
            },
            "FALSE",
        ),
        (
            {
                "kind": "compare",
                "indicator": "population",
                "country": "IND",
                "other_country": "CHN",
                "year": 2023,
                "comparator": "gt",
                "value": 1,
            },
            "TRUE",
        ),
    ],
)
def test_compare_claims(params: dict, expected: str) -> None:
    """Two countries are compared on the same indicator and year."""
    result = verdict.main(params)
    assert result["verdict"] == expected
    assert {result["first"]["country"], result["second"]["country"]} == {
        params["country"],
        params["other_country"],
    }


@pytest.mark.parametrize(
    ("params", "expected", "leader"),
    [
        (
            {
                "kind": "rank",
                "indicator": "population",
                "country": "IND",
                "year": 2023,
                "position": 1,
                "order": "highest",
            },
            "TRUE",
            "IND",
        ),
        (
            {
                "kind": "rank",
                "indicator": "inflation",
                "country": "ARG",
                "year": 2023,
                "position": 1,
                "order": "highest",
            },
            "MISLEADING",
            "LBN",
        ),
        (
            {
                "kind": "rank",
                "indicator": "life_expectancy",
                "country": "JPN",
                "year": 2022,
                "position": 1,
                "order": "highest",
            },
            "FALSE",
            "MCO",
        ),
    ],
)
def test_rank_claims(params: dict, expected: str, leader: str) -> None:
    """Rank among countries (aggregates excluded); off by one is MISLEADING."""
    result = verdict.main(params)
    assert result["verdict"] == expected
    assert result["leader"]["country"] == leader
    assert result["countries"] > 150


def test_unknown_kind_cannot_verify() -> None:
    """A kind outside value, change, compare and rank is not guessed."""
    assert verdict.main({"kind": "forecast", "indicator": "inflation"})["verdict"] == (
        "CANNOT_VERIFY"
    )
