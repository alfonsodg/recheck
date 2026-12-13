"""Plain-language explanation of a checked claim, one sentence per kind."""

from __future__ import annotations

from recheck.extractor import Claim

LABELS = {
    "TRUE": "✅ **TRUE**",
    "FALSE": "❌ **FALSE**",
    "MISLEADING": "⚠️ **MISLEADING**",
    "CANNOT_VERIFY": "❔ **CANNOT VERIFY**",
}
_WORDS = {"eq": "was", "gt": "above", "gte": "at least", "lt": "below", "lte": "at most"}


def format_number(value: float, unit: str) -> str:
    """Human-readable figure with its unit."""
    for size, word in ((1e12, "trillion"), (1e9, "billion"), (1e6, "million")):
        if abs(value) >= size:
            return f"{value / size:.2f} {word} {unit}".strip()
    return f"{value:.2f} {unit}".strip()


def place(country: str) -> str:
    """Readable place name for World Bank aggregates; ISO codes stay as they are."""
    return "the world" if country == "WLD" else country


def _change_text(value: float, change_type: str, unit: str) -> str:
    """Render a change as ×N, N % or N points / units."""
    if change_type == "multiple":
        return f"×{value:g}" if value == int(value) else f"×{value:.2f}"
    if change_type == "percent":
        return f"{value:.2f} %"
    return f"{value:.2f} points" if unit == "%" else format_number(value, unit)


def _value(claim: Claim, result: dict) -> str:
    """Sentence for a single figure."""
    unit = str(result["unit"])
    claimed = f"{_WORDS[claim.comparator]} {format_number(float(claim.value or 0), unit)}"
    figure = format_number(float(result["actual"]), unit)
    return (
        f"Claim: {result['indicator']} in {place(claim.country)}, {claim.year or 'latest'}, "
        f"{claimed}. World Bank value for {result['year']}: **{figure}**."
    )


def _change(claim: Claim, result: dict) -> str:
    """Sentence for a change between two years."""
    unit, kind = str(result["unit"]), str(result["change_type"])
    start, end = result["start"], result["end"]
    claimed = _change_text(float(claim.value or 0), kind, unit)
    return (
        f"{result['indicator']} in {place(claim.country)}: "
        f"{format_number(start['value'], unit)} in {start['year']} → "
        f"{format_number(end['value'], unit)} in {end['year']}. "
        f"Change: **{_change_text(float(result['actual']), kind, unit)}** "
        f"(claim: {_WORDS[claim.comparator]} {claimed})."
    )


def _compare(claim: Claim, result: dict) -> str:
    """Sentence for two countries side by side."""
    unit = str(result["unit"])
    first, second = result["first"], result["second"]
    factor = float(claim.value or 1)
    times = f"{factor:g}× " if factor != 1 else ""
    return (
        f"{result['indicator']}, {result['year']}: {place(first['country'])} "
        f"**{format_number(first['value'], unit)}** vs {place(second['country'])} "
        f"**{format_number(second['value'], unit)}** "
        f"(claim: {_WORDS[claim.comparator]} {times}{place(second['country'])})."
    )


def _rank(claim: Claim, result: dict) -> str:
    """Sentence for a ranking among countries."""
    unit, leader, own = str(result["unit"]), result["leader"], result["own"]
    return (
        f"{result['indicator']}, {result['year']}, {claim.order}: {place(own['country'])} is "
        f"**#{result['position']} of {result['countries']}** "
        f"({format_number(own['value'], unit)}); #1 is {place(leader['country'])} "
        f"({format_number(leader['value'], unit)}). Claim: #{claim.position}."
    )


_SENTENCES = {"value": _value, "change": _change, "compare": _compare, "rank": _rank}


def explain(claim: Claim, result: dict) -> str:
    """Explain the checked claim in one sentence."""
    return _SENTENCES[claim.kind](claim, result)
