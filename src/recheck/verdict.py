"""Recompute a numeric claim on World Bank open data and judge it.

This module uses only the standard library on purpose: its source is copied
verbatim into the script that runs inside the Luxor sandbox, so the code
that is tested here is exactly the code that produces each verdict.

Claim kinds: value (one figure), change (between two years), compare (two
countries) and rank (position among all countries, aggregates excluded).
"""

from __future__ import annotations

import json
import urllib.request

WORLD_BANK_API = "https://api.worldbank.org/v2"
FETCH_TIMEOUT_SECONDS = 8
CLOSE_GAP = 0.05
EQUAL_TOLERANCE = 0.05
MISLEADING_TOLERANCE = 0.20

INDICATORS: dict[str, dict[str, str]] = {
    "inflation": {"code": "FP.CPI.TOTL.ZG", "label": "Inflation, consumer prices", "unit": "%"},
    "gdp_growth": {"code": "NY.GDP.MKTP.KD.ZG", "label": "GDP growth", "unit": "%"},
    "unemployment": {"code": "SL.UEM.TOTL.ZS", "label": "Unemployment rate", "unit": "%"},
    "population": {"code": "SP.POP.TOTL", "label": "Population", "unit": "people"},
    "gdp_usd": {"code": "NY.GDP.MKTP.CD", "label": "GDP", "unit": "current US$"},
    "gdp_per_capita_usd": {"code": "NY.GDP.PCAP.CD", "label": "GDP per capita", "unit": "US$"},
    "life_expectancy": {"code": "SP.DYN.LE00.IN", "label": "Life expectancy", "unit": "years"},
    "poverty": {"code": "SI.POV.DDAY", "label": "Extreme poverty rate", "unit": "%"},
}


class NoData(Exception):
    """The source has no observation for the request."""


def source_url(country: str, code: str, year: int | None) -> str:
    """Return the public World Bank API URL anyone can open to check the figure."""
    period = f"date={year}" if year else "mrnev=1"
    return f"{WORLD_BANK_API}/country/{country}/indicator/{code}?format=json&{period}"


def judge(comparator: str, claimed: float, actual: float) -> tuple[str, float]:
    """Compare the claimed and actual values; return the verdict and the relative gap."""
    gap = abs(actual - claimed) / max(abs(claimed), 1e-9)
    if comparator == "eq":
        if gap <= EQUAL_TOLERANCE:
            return "TRUE", gap
        return ("MISLEADING" if gap <= MISLEADING_TOLERANCE else "FALSE"), gap
    checks = {
        "gt": actual > claimed,
        "gte": actual >= claimed,
        "lt": actual < claimed,
        "lte": actual <= claimed,
    }
    if comparator not in checks:
        raise ValueError(f"unknown comparator: {comparator}")
    if checks[comparator]:
        return "TRUE", gap
    return ("MISLEADING" if gap <= CLOSE_GAP else "FALSE"), gap


def _get(url: str) -> list:
    """GET a World Bank URL and return its rows (empty when the API has none)."""
    with urllib.request.urlopen(url, timeout=FETCH_TIMEOUT_SECONDS) as response:
        payload = json.load(response)
    rows = payload[1] if isinstance(payload, list) and len(payload) > 1 else None
    return rows or []


def fetch_value(country: str, code: str, year: int | None) -> tuple[int, float] | None:
    """Fetch the observation for the year (or the latest one); None when absent."""
    rows = _get(source_url(country, code, year))
    if not rows or rows[0].get("value") is None:
        return None
    return int(rows[0]["date"]), float(rows[0]["value"])


def _observation(country: str, code: str, year: int | None) -> dict:
    """One observation as a dict, raising NoData when it is missing."""
    found = fetch_value(country, code, year)
    if found is None:
        raise NoData(f"no data for {country} in {year or 'the latest year'}")
    return {"country": country, "year": found[0], "value": found[1]}


def _value(params: dict, code: str) -> dict:
    """A single figure against a threshold."""
    obs = _observation(str(params["country"]).upper(), code, params.get("year"))
    label, gap = judge(str(params["comparator"]), float(params["value"]), obs["value"])
    return {
        "verdict": label,
        "actual": obs["value"],
        "year": obs["year"],
        "gap": round(gap, 4),
        "source": source_url(obs["country"], code, obs["year"]),
    }


def _change(params: dict, code: str) -> dict:
    """Change between two years: absolute, percent or multiple."""
    country = str(params["country"]).upper()
    start = _observation(country, code, int(params["start_year"]))
    end = _observation(country, code, int(params["end_year"]))
    kind = str(params.get("change_type", "percent"))
    if kind == "absolute":
        actual = end["value"] - start["value"]
    elif kind == "multiple":
        actual = end["value"] / start["value"]
    else:
        actual = (end["value"] - start["value"]) / abs(start["value"]) * 100
    label, gap = judge(str(params["comparator"]), float(params["value"]), actual)
    period = f"{start['year']}:{end['year']}"
    return {
        "verdict": label,
        "actual": actual,
        "change_type": kind,
        "start": start,
        "end": end,
        "gap": round(gap, 4),
        "source": f"{WORLD_BANK_API}/country/{country}/indicator/{code}?format=json&date={period}",
    }


def _compare(params: dict, code: str) -> dict:
    """First country against the second (times an optional factor)."""
    year = params.get("year")
    first = _observation(str(params["country"]).upper(), code, year)
    second = _observation(str(params["other_country"]).upper(), code, first["year"])
    factor = float(params.get("value") or 1)
    label, gap = judge(str(params["comparator"]), second["value"] * factor, first["value"])
    pair = f"{first['country']};{second['country']}"
    return {
        "verdict": label,
        "actual": first["value"],
        "first": first,
        "second": second,
        "factor": factor,
        "gap": round(gap, 4),
        "year": first["year"],
        "source": source_url(pair, code, first["year"]),
    }


def _countries() -> set[str]:
    """ISO3 codes of real countries (World Bank aggregates have region NA)."""
    rows = _get(f"{WORLD_BANK_API}/country?format=json&per_page=400")
    return {row["id"] for row in rows if row.get("region", {}).get("id") != "NA"}


def _rank(params: dict, code: str) -> dict:
    """Position of the country among all countries for one year."""
    year = int(params["year"])
    url = f"{WORLD_BANK_API}/country/all/indicator/{code}?format=json&date={year}&per_page=400"
    real = _countries()
    values = [
        (float(r["value"]), r["countryiso3code"])
        for r in _get(url)
        if r.get("value") is not None and r.get("countryiso3code") in real
    ]
    if not values:
        raise NoData(f"no ranking data for {year}")
    values.sort(reverse=params.get("order", "highest") != "lowest")
    order = [iso for _, iso in values]
    country = str(params["country"]).upper()
    if country not in order:
        raise NoData(f"no data for {country} in {year}")
    position = order.index(country) + 1
    claimed = int(params.get("position") or 1)
    offset = abs(position - claimed)
    label = "TRUE" if offset == 0 else "MISLEADING" if offset == 1 else "FALSE"
    return {
        "verdict": label,
        "actual": float(position),
        "position": position,
        "claimed_position": claimed,
        "countries": len(order),
        "year": year,
        "leader": {"country": order[0], "value": values[0][0]},
        "own": {"country": country, "value": values[position - 1][0]},
        "source": url,
    }


_KINDS = {"value": _value, "change": _change, "compare": _compare, "rank": _rank}


def main(params: dict) -> dict:
    """Recompute one claim; always return a JSON-serialisable result."""
    entry = INDICATORS.get(str(params.get("indicator")))
    handler = _KINDS.get(str(params.get("kind", "value")))
    if entry is None or handler is None or not params.get("country"):
        return {
            "verdict": "CANNOT_VERIFY",
            "reason": "claim type, indicator or country not covered",
        }
    try:
        result = handler(params, entry["code"])
    except NoData as exc:
        return {"verdict": "CANNOT_VERIFY", "reason": str(exc)}
    except Exception as exc:  # noqa: BLE001 - any failure means the claim cannot be checked
        return {"verdict": "CANNOT_VERIFY", "reason": type(exc).__name__}
    return {
        **result,
        "kind": params.get("kind", "value"),
        "indicator": entry["label"],
        "unit": entry["unit"],
    }
