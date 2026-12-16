"""Tests for answering in the language of the user (issue #15)."""

from __future__ import annotations

from recheck import pipeline
from recheck.extractor import Claim, Extraction
from recheck.sandbox import SandboxRun

RESULT = {
    "verdict": "TRUE",
    "actual": 7.99e9,
    "year": 2022,
    "indicator": "Population",
    "unit": "people",
    "source": "https://api.worldbank.org/x",
}


def _render(language: object) -> str:
    """Render the same population claim in the given language."""
    claim = Claim.model_validate(
        {
            "indicator": "population",
            "country": "WLD",
            "year": 2022,
            "comparator": "gt",
            "value": 8e9,
            "language": language,
        }
    )
    run = SandboxRun("s1", 0, 100, "", "", RESULT)
    return pipeline.render(claim, Extraction(claim, "m", 100, 10), run)


def test_spanish_claim_gets_spanish_answer_with_same_verdict() -> None:
    """The Spanish answer keeps the verdict and figure of the English one."""
    text = _render("es")
    assert "VERDADERO" in text and "Afirmación" in text and "el mundo" in text
    assert "7.99 mil millones personas" in text
    assert "Fuente:" in text


def test_unknown_language_falls_back_to_english() -> None:
    """Unsupported or missing language codes give the English answer."""
    for code in ("fr", None, "klingon"):
        text = _render(code)
        assert "TRUE" in text and "Claim:" in text


def test_new_indicator_labels_have_spanish() -> None:
    """Every catalogue label has a Spanish rendering."""
    from recheck.i18n import ES
    from recheck.sources import INDICATORS

    missing = [e["label"] for e in INDICATORS.values() if e["label"] not in ES]
    assert missing == []


def test_spanish_provider_phrase_uses_the_article() -> None:
    """'Valor del Banco Mundial', not 'Valor de Banco Mundial'."""
    from recheck import describe
    from recheck.extractor import Claim

    claim = Claim(
        indicator="inflation", country="ARG", year=2023, comparator="lt", value=100, language="es"
    )
    result = {
        "indicator": "Inflation, consumer prices",
        "unit": "%",
        "actual": 133.49,
        "year": 2023,
        "provider": "wb",
    }
    assert "Valor del Banco Mundial para 2023" in describe.explain(claim, result)
    result["provider"] = "owid"
    assert "Valor de Our World in Data para 2023" in describe.explain(claim, result)
