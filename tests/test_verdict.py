"""Tests for the verdict rules and the World Bank catalogue (issue #8)."""

from __future__ import annotations

import pytest

from recheck import verdict


@pytest.mark.parametrize(
    ("comparator", "claimed", "actual", "expected"),
    [
        ("gt", 8, 8.33, "TRUE"),
        ("gt", 8e9, 7.9886e9, "MISLEADING"),
        ("lt", 4, 3.638, "TRUE"),
        ("lt", 3, 3.638, "FALSE"),
        ("eq", 3.1, 3.1068, "TRUE"),
        ("eq", 3.5, 3.1068, "MISLEADING"),
        ("eq", 10, 3.1068, "FALSE"),
        ("gte", 83.99, 83.99, "TRUE"),
        ("lte", 100, 133.49, "FALSE"),
    ],
)
def test_judge(comparator: str, claimed: float, actual: float, expected: str) -> None:
    """Comparator rules give TRUE, MISLEADING or FALSE from real World Bank values."""
    assert verdict.judge(comparator, claimed, actual)[0] == expected


def test_judge_rejects_unknown_comparator() -> None:
    """An unknown comparator is a programming error."""
    with pytest.raises(ValueError, match="comparator"):
        verdict.judge("about", 1, 1)


def test_catalogue_codes_are_unique() -> None:
    """Every indicator key maps to a distinct World Bank code."""
    codes = [entry["code"] for entry in verdict.INDICATORS.values()]
    assert len(codes) == len(set(codes))


def test_source_url_format() -> None:
    """The public source URL points at the World Bank API for country, code and year."""
    url = verdict.source_url("PER", "FP.CPI.TOTL.ZG", 2022)
    assert url == (
        "https://api.worldbank.org/v2/country/PER/indicator/FP.CPI.TOTL.ZG?format=json&date=2022"
    )
    assert verdict.source_url("PER", "FP.CPI.TOTL.ZG", None).endswith("&mrnev=1")


@pytest.mark.parametrize(
    ("params", "verdict_expected", "year"),
    [
        (
            {
                "indicator": "inflation",
                "country": "PER",
                "year": 2022,
                "comparator": "gt",
                "value": 8,
            },
            "TRUE",
            2022,
        ),
        (
            {
                "indicator": "population",
                "country": "WLD",
                "year": 2022,
                "comparator": "gt",
                "value": 8e9,
            },
            "MISLEADING",
            2022,
        ),
        (
            {
                "indicator": "unemployment",
                "country": "USA",
                "year": 2023,
                "comparator": "lt",
                "value": 4,
            },
            "TRUE",
            2023,
        ),
        (
            {
                "indicator": "inflation",
                "country": "ARG",
                "year": 2023,
                "comparator": "lt",
                "value": 100,
            },
            "FALSE",
            2023,
        ),
        (
            {
                "indicator": "gdp_growth",
                "country": "MEX",
                "year": 2023,
                "comparator": "eq",
                "value": 3.1,
            },
            "TRUE",
            2023,
        ),
    ],
)
def test_main_with_real_open_data(params: dict, verdict_expected: str, year: int) -> None:
    """End to end against the real World Bank API with the five v1 example claims."""
    result = verdict.main(params)
    assert result["verdict"] == verdict_expected
    assert result["year"] == year
    assert result["source"].startswith("https://api.worldbank.org/")


def test_main_cannot_verify_unknown_country() -> None:
    """An invalid country code yields CANNOT_VERIFY instead of a guess."""
    params = {
        "indicator": "inflation",
        "country": "XXX",
        "year": 2022,
        "comparator": "gt",
        "value": 8,
    }
    assert verdict.main(params)["verdict"] == "CANNOT_VERIFY"


def test_main_cannot_verify_unknown_indicator() -> None:
    """An indicator outside the catalogue yields CANNOT_VERIFY."""
    params = {"indicator": "crime", "country": "PER", "year": 2022, "comparator": "gt", "value": 1}
    assert verdict.main(params)["verdict"] == "CANNOT_VERIFY"
