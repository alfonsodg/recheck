"""Tests for the series proof (issue #14) and the provider name in answers."""

from __future__ import annotations

from recheck import describe, sources, verdict
from recheck.extractor import Claim


def test_sparkline_scales_values_to_bars() -> None:
    """Lowest value gets the shortest bar, highest the tallest, years at both ends."""
    line = describe.sparkline([[2019, 1.0], [2020, 2.0], [2021, 3.0]])
    assert line == "2019 ▁▅█ 2021"


def test_sparkline_flat_and_short_series() -> None:
    """A flat series renders mid bars; fewer than two points renders nothing."""
    assert describe.sparkline([[2020, 5.0], [2021, 5.0]]) == "2020 ▄▄ 2021"
    assert describe.sparkline([[2021, 5.0]]) == ""


def test_world_bank_series_is_ascending_and_bounded() -> None:
    """The World Bank series ends at the year asked and spans at most ten years."""
    entry = sources.INDICATORS["inflation"]
    series = sources.series(entry, "PER", 2022)
    years = [year for year, _ in series]
    assert years == sorted(years) and years[-1] == 2022 and len(years) <= 10


def test_owid_series() -> None:
    """The OWID series comes from the cached table."""
    series = sources.series(sources.INDICATORS["co2_per_capita"], "PER", 2022)
    assert series[-1][0] == 2022 and len(series) == 10


def test_value_and_change_results_carry_a_series() -> None:
    """Value and change verdicts attach the series computed in the VM."""
    value = verdict.main(
        {"indicator": "inflation", "country": "PER", "year": 2022, "comparator": "gt", "value": 8}
    )
    change = verdict.main(
        {
            "kind": "change",
            "indicator": "population",
            "country": "PER",
            "start_year": 2013,
            "end_year": 2023,
            "change_type": "percent",
            "comparator": "eq",
            "value": 20,
        }
    )
    assert value["series"][-1][0] == 2022
    assert change["series"][0][0] == 2013 and change["series"][-1][0] == 2023


def test_explain_names_the_provider_and_shows_the_trend() -> None:
    """An OWID figure is not called a World Bank value; the trend line is shown."""
    claim = Claim(indicator="co2_per_capita", country="USA", year=2022, comparator="gt", value=10)
    result = {
        "indicator": "CO2 emissions per capita",
        "unit": "t",
        "actual": 14.9,
        "year": 2022,
        "provider": "owid",
        "series": [[2021, 14.5], [2022, 14.9]],
    }
    text = describe.explain(claim, result)
    assert "Our World in Data value for 2022" in text
    assert "World Bank" not in text
    assert "2021 ▁█ 2022" in text


def test_series_failure_keeps_the_verdict(monkeypatch) -> None:
    """The trend is optional: a failing series request leaves the verdict intact."""

    def broken(*_args: object, **_kwargs: object) -> list:
        """Simulate the series endpoint being unreachable."""
        raise OSError("network down")

    monkeypatch.setattr(verdict, "series", broken)
    result = verdict.main(
        {"indicator": "inflation", "country": "PER", "year": 2022, "comparator": "gt", "value": 8}
    )
    assert result["verdict"] == "TRUE" and result["series"] == []
