"""Recompute a numeric claim on open data and judge it.

Standard library only: this module and `recheck.sources` are copied verbatim
into the script that runs inside the Luxor sandbox, so the tested code is
exactly the code that produces each verdict.

Claim kinds: value (one figure), change (between two years), compare (two
countries) and rank (position among all countries, aggregates excluded).
"""

from __future__ import annotations

from recheck.sources import (  # noqa: F401 - re-exported for callers and tests
    INDICATORS,
    NoData,
    fetch_value,
    observation,
    ranking,
    series,
    source_url,
)

CLOSE_GAP = 0.05
EQUAL_TOLERANCE = 0.05
MISLEADING_TOLERANCE = 0.20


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


def _trend(entry: dict, country: str, end_year: int, span: int = 10) -> list:
    """Optional series for the answer; any failure returns an empty trend."""
    try:
        return series(entry, country, end_year, span)
    except Exception:  # noqa: BLE001 - the trend must never cost the verdict
        return []


def _value(params: dict, entry: dict) -> dict:
    """A single figure against a threshold."""
    obs = observation(entry, str(params["country"]).upper(), params.get("year"))
    label, gap = judge(str(params["comparator"]), float(params["value"]), obs["value"])
    return {
        "verdict": label,
        "actual": obs["value"],
        "year": obs["year"],
        "gap": round(gap, 4),
        "source": obs["source"],
        "series": _trend(entry, obs["country"], obs["year"]),
    }


def _change(params: dict, entry: dict) -> dict:
    """Change between two years: absolute, percent or multiple."""
    country = str(params["country"]).upper()
    start = observation(entry, country, int(params["start_year"]))
    end = observation(entry, country, int(params["end_year"]))
    kind = str(params.get("change_type", "percent"))
    if kind == "absolute":
        actual = end["value"] - start["value"]
    elif kind == "multiple":
        actual = end["value"] / start["value"]
    else:
        actual = (end["value"] - start["value"]) / abs(start["value"]) * 100
    label, gap = judge(str(params["comparator"]), float(params["value"]), actual)
    source = end["source"]
    if entry["source"] == "wb":
        source = source.replace(f"date={end['year']}", f"date={start['year']}:{end['year']}")
    span = min(max(end["year"] - start["year"] + 1, 2), 30)
    return {
        "series": _trend(entry, country, end["year"], span),
        "verdict": label,
        "actual": actual,
        "change_type": kind,
        "start": start,
        "end": end,
        "gap": round(gap, 4),
        "source": source,
    }


def _compare(params: dict, entry: dict) -> dict:
    """First country against the second (times an optional factor)."""
    first = observation(entry, str(params["country"]).upper(), params.get("year"))
    second = observation(entry, str(params["other_country"]).upper(), first["year"])
    factor = float(params.get("value") or 1)
    label, gap = judge(str(params["comparator"]), second["value"] * factor, first["value"])
    source = first["source"]
    if entry["source"] == "wb":
        pair = f"{first['country']};{second['country']}"
        source = source_url(pair, entry["code"], first["year"])
    else:
        source = f"{source}~{second['country']}"
    return {
        "verdict": label,
        "actual": first["value"],
        "first": first,
        "second": second,
        "factor": factor,
        "gap": round(gap, 4),
        "year": first["year"],
        "source": source,
    }


def _rank(params: dict, entry: dict) -> dict:
    """Position of the country among all countries for one year."""
    year = int(params["year"])
    values, url = ranking(entry, year)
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
        result = handler(params, entry)
    except NoData as exc:
        return {"verdict": "CANNOT_VERIFY", "reason": str(exc)}
    except Exception as exc:  # noqa: BLE001 - any failure means the claim cannot be checked
        return {"verdict": "CANNOT_VERIFY", "reason": type(exc).__name__}
    return {
        **result,
        "kind": params.get("kind", "value"),
        "indicator": entry["label"],
        "unit": entry["unit"],
        "provider": entry["source"],
    }
