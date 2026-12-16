"""Open-data providers: World Bank Indicators API and Our World in Data (stdlib only).

Copied into the Luxor VM together with `recheck.verdict`, so the providers that
are tested here are exactly the ones that fetch each figure.
"""

from __future__ import annotations

import csv
import io
import json
import urllib.request

WORLD_BANK_API = "https://api.worldbank.org/v2"
OWID_GRAPHER = "https://ourworldindata.org/grapher"
FETCH_TIMEOUT_SECONDS = 8
USER_AGENT = "Mozilla/5.0 (compatible; RecheckBot/1.0; +https://asi1.ai/ai/recheck-ai)"
OWID_WORLD = "OWID_WRL"


def _wb(code: str, label: str, unit: str) -> dict[str, str]:
    """Catalogue entry served by the World Bank."""
    return {"source": "wb", "code": code, "label": label, "unit": unit}


def _owid(slug: str, label: str, unit: str) -> dict[str, str]:
    """Catalogue entry served by Our World in Data."""
    return {"source": "owid", "code": slug, "label": label, "unit": unit}


INDICATORS: dict[str, dict[str, str]] = {
    "inflation": _wb("FP.CPI.TOTL.ZG", "Inflation, consumer prices", "%"),
    "gdp_growth": _wb("NY.GDP.MKTP.KD.ZG", "GDP growth", "%"),
    "unemployment": _wb("SL.UEM.TOTL.ZS", "Unemployment rate", "%"),
    "population": _wb("SP.POP.TOTL", "Population", "people"),
    "gdp_usd": _wb("NY.GDP.MKTP.CD", "GDP", "current US$"),
    "gdp_per_capita_usd": _wb("NY.GDP.PCAP.CD", "GDP per capita", "US$"),
    "life_expectancy": _wb("SP.DYN.LE00.IN", "Life expectancy", "years"),
    "poverty": _wb("SI.POV.DDAY", "Extreme poverty rate", "%"),
    "co2_per_capita": _owid("co2-emissions-per-capita", "CO2 emissions per capita", "t"),
    "co2_total": _owid("annual-co2-emissions-per-country", "Annual CO2 emissions", "t"),
    "renewable_electricity": _owid(
        "share-electricity-renewables", "Share of electricity from renewables", "%"
    ),
    "urban_population": _owid("share-of-population-urban", "Urban population share", "%"),
    "homicide_rate": _owid("homicide-rate-unodc", "Homicide rate", "per 100,000"),
    "child_mortality": _owid("child-mortality", "Child mortality (under 5)", "%"),
    "internet_users": _owid("share-of-individuals-using-the-internet", "Internet users share", "%"),
    "electricity_generation": _owid("electricity-generation", "Electricity generation", "TWh"),
}


class NoData(Exception):
    """The source has no observation for the request."""


CACHE: dict[str, str] | None = None  # url -> body; when set, nothing touches the network
RECORD: dict[str, str] | None = None  # url -> body of every real download


def _open(url: str) -> bytes:
    """Return a URL's body from the offline cache, or download it and record it."""
    if CACHE is not None:
        if url not in CACHE:
            raise NoData("data was not prefetched")
        return CACHE[url].encode("utf-8")
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(request, timeout=FETCH_TIMEOUT_SECONDS) as response:
        body = response.read()
    if RECORD is not None:
        RECORD[url] = body.decode("utf-8")
    return body


def record_fetches(work):
    """Run work() while recording every download; returns (result, {url: body})."""
    global RECORD
    _OWID_CACHE.clear()
    RECORD = {}
    try:
        return work(), dict(RECORD)
    finally:
        RECORD = None
        _OWID_CACHE.clear()


def source_url(country: str, code: str, year: int | None) -> str:
    """Public World Bank API URL anyone can open to check the figure."""
    period = f"date={year}" if year else "mrnev=1"
    return f"{WORLD_BANK_API}/country/{country}/indicator/{code}?format=json&{period}"


def _wb_rows(url: str) -> list:
    """Rows of a World Bank response (empty when the API has none)."""
    payload = json.loads(_open(url))
    rows = payload[1] if isinstance(payload, list) and len(payload) > 1 else None
    return rows or []


def fetch_value(country: str, code: str, year: int | None) -> tuple[int, float] | None:
    """World Bank observation for the year (or the latest one); None when absent."""
    rows = _wb_rows(source_url(country, code, year))
    if not rows or rows[0].get("value") is None:
        return None
    return int(rows[0]["date"]), float(rows[0]["value"])


def _wb_ranking(code: str, year: int) -> tuple[list[tuple[float, str]], str]:
    """All countries (aggregates excluded) for one World Bank indicator and year."""
    url = f"{WORLD_BANK_API}/country/all/indicator/{code}?format=json&date={year}&per_page=400"
    meta = _wb_rows(f"{WORLD_BANK_API}/country?format=json&per_page=400")
    real = {row["id"] for row in meta if row.get("region", {}).get("id") != "NA"}
    values = [
        (float(r["value"]), r["countryiso3code"])
        for r in _wb_rows(url)
        if r.get("value") is not None and r.get("countryiso3code") in real
    ]
    return values, url


_OWID_CACHE: dict[str, dict[str, dict[int, float]]] = {}


def owid_table(slug: str) -> dict[str, dict[int, float]]:
    """Our World in Data series as {iso3: {year: value}}; World is OWID_WRL."""
    if slug not in _OWID_CACHE:
        url = f"{OWID_GRAPHER}/{slug}.csv?v=1&csvType=full&useColumnShortNames=true"
        table: dict[str, dict[int, float]] = {}
        for row in list(csv.reader(io.StringIO(_open(url).decode("utf-8"))))[1:]:
            if len(row) > 3 and row[1] and row[3] not in ("", None):
                table.setdefault(row[1], {})[int(row[2])] = float(row[3])
        _OWID_CACHE[slug] = table
    return _OWID_CACHE[slug]


def owid_url(slug: str, country: str) -> str:
    """Public Our World in Data chart for the country."""
    return f"{OWID_GRAPHER}/{slug}?country=~{country}"


def _owid_value(country: str, slug: str, year: int | None) -> tuple[int, float] | None:
    """OWID observation for the year (or the latest one); None when absent."""
    series = owid_table(slug).get(OWID_WORLD if country == "WLD" else country, {})
    if not series:
        return None
    found = year if year else max(series)
    return (found, series[found]) if found in series else None


def observation(entry: dict, country: str, year: int | None) -> dict:
    """One observation with its public source URL, raising NoData when missing."""
    if entry["source"] == "owid":
        found = _owid_value(country, entry["code"], year)
        url = owid_url(entry["code"], country)
    else:
        found = fetch_value(country, entry["code"], year)
        url = source_url(country, entry["code"], found[0] if found else year)
    if found is None:
        raise NoData(f"no data for {country} in {year or 'the latest year'}")
    return {"country": country, "year": found[0], "value": found[1], "source": url}


def ranking(entry: dict, year: int) -> tuple[list[tuple[float, str]], str]:
    """All countries' values for one year and the public source URL."""
    if entry["source"] != "owid":
        return _wb_ranking(entry["code"], year)
    table = owid_table(entry["code"])
    values = [
        (series[year], iso)
        for iso, series in table.items()
        if year in series and len(iso) == 3 and not iso.startswith("OWID")
    ]
    return values, f"{OWID_GRAPHER}/{entry['code']}?tab=table&time={year}"


def series(entry: dict, country: str, end_year: int, span: int = 10) -> list[list[float]]:
    """Up to `span` yearly points ending at end_year, oldest first."""
    start = end_year - span + 1
    if entry["source"] == "owid":
        points = owid_table(entry["code"]).get(OWID_WORLD if country == "WLD" else country, {})
        return [[year, points[year]] for year in sorted(points) if start <= year <= end_year]
    url = f"{WORLD_BANK_API}/country/{country}/indicator/{entry['code']}?format=json&date={start}:{end_year}"
    rows = _wb_rows(url)
    return sorted([int(r["date"]), float(r["value"])] for r in rows if r.get("value") is not None)
