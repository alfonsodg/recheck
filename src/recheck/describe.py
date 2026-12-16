"""Plain-language explanation of a checked claim, one sentence per kind."""

from __future__ import annotations

from recheck.extractor import Claim
from recheck.i18n import tr

LABELS = {
    "TRUE": "✅ **TRUE**",
    "FALSE": "❌ **FALSE**",
    "MISLEADING": "⚠️ **MISLEADING**",
    "CANNOT_VERIFY": "❔ **CANNOT VERIFY**",
}
_WORDS = {"eq": "was", "gt": "above", "gte": "at least", "lt": "below", "lte": "at most"}


def label(verdict: str, lang: str = "en") -> str:
    """Verdict label in the answer language."""
    return tr(LABELS.get(verdict, LABELS["CANNOT_VERIFY"]), lang)


def format_number(value: float, unit: str, lang: str = "en") -> str:
    """Human-readable figure with its unit."""
    unit = tr(unit, lang)
    for size, word in ((1e12, "trillion"), (1e9, "billion"), (1e6, "million")):
        if abs(value) >= size:
            return f"{value / size:.2f} {tr(word, lang)} {unit}".strip()
    return f"{value:.2f} {unit}".strip()


def place(country: str, lang: str = "en") -> str:
    """Readable place name for World Bank aggregates; ISO codes stay as they are."""
    return tr("the world", lang) if country == "WLD" else country


_BARS = "▁▂▃▄▅▆▇█"
_PROVIDERS = {
    "wb": ("World Bank", "del Banco Mundial"),
    "owid": ("Our World in Data", "de Our World in Data"),
}


def sparkline(points: list[list[float]]) -> str:
    """Text bar chart of a yearly series: first year, bars, last year."""
    if len(points) < 2:
        return ""
    values = [float(value) for _, value in points]
    low, high = min(values), max(values)
    if high == low:
        bars = _BARS[3] * len(values)
    else:
        bars = "".join(_BARS[round((v - low) / (high - low) * (len(_BARS) - 1))] for v in values)
    return f"{int(points[0][0])} {bars} {int(points[-1][0])}"


def provider(result: dict, lang: str = "en") -> str:
    """Name of the data provider in the answer language."""
    names = _PROVIDERS.get(str(result.get("provider", "wb")), _PROVIDERS["wb"])
    return names[1] if lang == "es" else names[0]


def _with_trend(sentence: str, result: dict) -> str:
    """Append the series line when the result carries one."""
    line = sparkline(result.get("series") or [])
    return f"{sentence}\n\n`{line}`" if line else sentence


def _change_text(value: float, change_type: str, unit: str, lang: str = "en") -> str:
    """Render a change as ×N, N % or N points / units."""
    if change_type == "multiple":
        return f"×{value:g}" if value == int(value) else f"×{value:.2f}"
    if change_type == "percent":
        return f"{value:.2f} %"
    return f"{value:.2f} {tr('points', lang)}" if unit == "%" else format_number(value, unit, lang)


def _value(claim: Claim, result: dict) -> str:
    """Sentence for a single figure."""
    lang, unit = claim.language, str(result["unit"])
    word = tr(_WORDS[claim.comparator], lang)
    claimed = f"{word} {format_number(float(claim.value or 0), unit, lang)}"
    figure = format_number(float(result["actual"]), unit, lang)
    year = claim.year or tr("latest", lang)
    if lang == "es":
        return (
            f"Afirmación: {tr(result['indicator'], lang)} en {place(claim.country, lang)}, "
            f"{year}, {claimed}. Valor {provider(result, lang)} para {result['year']}: "
            f"**{figure}**."
        )
    return (
        f"Claim: {result['indicator']} in {place(claim.country)}, {year}, "
        f"{claimed}. {provider(result)} value for {result['year']}: **{figure}**."
    )


def _change(claim: Claim, result: dict) -> str:
    """Sentence for a change between two years."""
    lang, unit, kind = claim.language, str(result["unit"]), str(result["change_type"])
    start, end = result["start"], result["end"]
    claimed = _change_text(float(claim.value or 0), kind, unit, lang)
    actual = _change_text(float(result["actual"]), kind, unit, lang)
    a, b = format_number(start["value"], unit, lang), format_number(end["value"], unit, lang)
    word, name = tr(_WORDS[claim.comparator], lang), tr(result["indicator"], lang)
    if lang == "es":
        return (
            f"{name} en {place(claim.country, lang)}: {a} en {start['year']} → "
            f"{b} en {end['year']}. Cambio: **{actual}** (afirmación: {word} {claimed})."
        )
    return (
        f"{name} in {place(claim.country)}: {a} in {start['year']} → {b} in {end['year']}. "
        f"Change: **{actual}** (claim: {word} {claimed})."
    )


def _compare(claim: Claim, result: dict) -> str:
    """Sentence for two countries side by side."""
    lang, unit = claim.language, str(result["unit"])
    first, second = result["first"], result["second"]
    factor = float(claim.value or 1)
    times = f"{factor:g}× " if factor != 1 else ""
    word, name = tr(_WORDS[claim.comparator], lang), tr(result["indicator"], lang)
    one, two = place(first["country"], lang), place(second["country"], lang)
    va, vb = format_number(first["value"], unit, lang), format_number(second["value"], unit, lang)
    return (
        f"{name}, {result['year']}: {one} **{va}** {tr('vs', lang)} {two} **{vb}** "
        f"({tr('claim', lang)}: {word} {times}{two})."
    )


def _rank(claim: Claim, result: dict) -> str:
    """Sentence for a ranking among countries."""
    lang, unit, leader, own = claim.language, str(result["unit"]), result["leader"], result["own"]
    name, order = tr(result["indicator"], lang), tr(claim.order, lang)
    return (
        f"{name}, {result['year']}, {order}: {place(own['country'], lang)} "
        f"{'es' if lang == 'es' else 'is'} "
        f"**#{result['position']} {tr('of', lang)} {result['countries']}** "
        f"({format_number(own['value'], unit, lang)}); #1 "
        f"{'es' if lang == 'es' else 'is'} {place(leader['country'], lang)} "
        f"({format_number(leader['value'], unit, lang)}). "
        f"{tr('Claim', lang)}: #{claim.position}."
    )


_SENTENCES = {"value": _value, "change": _change, "compare": _compare, "rank": _rank}


def explain(claim: Claim, result: dict) -> str:
    """Explain the checked claim in one sentence, plus the trend when available."""
    return _with_trend(_SENTENCES[claim.kind](claim, result), result)
