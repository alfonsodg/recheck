"""Tests for the human explanation of each claim kind (issue #12)."""

from __future__ import annotations

from recheck import describe
from recheck.extractor import Claim


def test_value_sentence() -> None:
    """A value claim states the claim and the real figure."""
    claim = Claim(indicator="inflation", country="PER", year=2022, comparator="gt", value=8)
    result = {
        "indicator": "Inflation, consumer prices",
        "unit": "%",
        "actual": 8.3337,
        "year": 2022,
    }
    text = describe.explain(claim, result)
    assert "above 8.00 %" in text and "**8.33 %**" in text and "PER" in text


def test_change_sentence_shows_both_years_and_multiple() -> None:
    """A change claim shows start, end and the computed change."""
    claim = Claim(
        kind="change",
        indicator="gdp_usd",
        country="USA",
        start_year=2000,
        end_year=2023,
        change_type="multiple",
        comparator="gt",
        value=2,
    )
    result = {
        "indicator": "GDP",
        "unit": "current US$",
        "actual": 2.713,
        "change_type": "multiple",
        "start": {"year": 2000, "value": 1.025e13},
        "end": {"year": 2023, "value": 2.781e13},
    }
    text = describe.explain(claim, result)
    assert "2000" in text and "2023" in text
    assert "10.25 trillion current US$" in text and "27.81 trillion current US$" in text
    assert "**×2.71**" in text and "above ×2" in text


def test_change_percent_and_points() -> None:
    """Percent changes use %, absolute changes use the indicator unit."""
    base = {
        "indicator": "Unemployment rate",
        "unit": "%",
        "start": {"year": 2015, "value": 8.538},
        "end": {"year": 2023, "value": 7.947},
    }
    claim = Claim(
        kind="change",
        indicator="unemployment",
        country="BRA",
        start_year=2015,
        end_year=2023,
        change_type="absolute",
        comparator="lt",
        value=0,
    )
    assert "**-0.59 points**" in describe.explain(
        claim, {**base, "actual": -0.591, "change_type": "absolute"}
    )
    claim = claim.model_copy(update={"change_type": "percent", "comparator": "eq", "value": 20})
    assert "**-6.92 %**" in describe.explain(
        claim, {**base, "actual": -6.92, "change_type": "percent"}
    )


def test_compare_sentence_names_both_countries() -> None:
    """A comparison shows both figures."""
    claim = Claim(
        kind="compare",
        indicator="inflation",
        country="PER",
        other_country="CHL",
        year=2022,
        comparator="gt",
        value=1,
    )
    result = {
        "indicator": "Inflation, consumer prices",
        "unit": "%",
        "year": 2022,
        "first": {"country": "PER", "value": 8.33},
        "second": {"country": "CHL", "value": 11.64},
    }
    text = describe.explain(claim, result)
    assert "PER **8.33 %**" in text and "CHL **11.64 %**" in text


def test_rank_sentence_names_the_leader() -> None:
    """A ranking shows the real position and who is first."""
    claim = Claim(kind="rank", indicator="inflation", country="ARG", year=2023, position=1)
    result = {
        "indicator": "Inflation, consumer prices",
        "unit": "%",
        "year": 2023,
        "position": 2,
        "countries": 180,
        "leader": {"country": "LBN", "value": 221.3},
        "own": {"country": "ARG", "value": 133.5},
    }
    text = describe.explain(claim, result)
    assert "#2 of 180" in text and "LBN" in text and "highest" in text
