"""Recompute a numeric claim on World Bank open data and judge it.

This module uses only the standard library on purpose: its source is copied
verbatim into the script that runs inside the Luxor sandbox, so the code
that is tested here is exactly the code that produces each verdict.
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


def fetch_value(country: str, code: str, year: int | None) -> tuple[int, float] | None:
    """Fetch the observation for the year (or the latest one); None when absent."""
    url = source_url(country, code, year)
    with urllib.request.urlopen(url, timeout=FETCH_TIMEOUT_SECONDS) as response:
        payload = json.load(response)
    rows = payload[1] if isinstance(payload, list) and len(payload) > 1 else None
    if not rows or rows[0].get("value") is None:
        return None
    return int(rows[0]["date"]), float(rows[0]["value"])


def main(params: dict) -> dict:
    """Recompute one claim; always return a JSON-serialisable result."""
    entry = INDICATORS.get(str(params.get("indicator")))
    country = str(params.get("country") or "").upper()
    year = params.get("year")
    if entry is None or not country:
        return {"verdict": "CANNOT_VERIFY", "reason": "indicator or country not covered"}
    url = source_url(country, entry["code"], year)
    try:
        observation = fetch_value(country, entry["code"], year)
    except Exception as exc:  # noqa: BLE001 - any failure means the claim cannot be checked
        return {"verdict": "CANNOT_VERIFY", "reason": type(exc).__name__, "source": url}
    if observation is None:
        return {"verdict": "CANNOT_VERIFY", "reason": "no data for that year", "source": url}
    found_year, actual = observation
    label, gap = judge(str(params["comparator"]), float(params["value"]), actual)
    return {
        "verdict": label,
        "actual": actual,
        "year": found_year,
        "gap": round(gap, 4),
        "indicator": entry["label"],
        "unit": entry["unit"],
        "source": url,
    }
