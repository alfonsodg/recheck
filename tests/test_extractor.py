"""Tests for the Nebius claim extractor (issue #6).

Real-endpoint tests need NEBIUS_API_KEY and NEBIUS_MODEL_ID and run on the
validation node; they are skipped elsewhere.
"""

from __future__ import annotations

import os

import pytest

from recheck import extractor

needs_nebius = pytest.mark.skipif(
    not (os.getenv("NEBIUS_API_KEY") and os.getenv("NEBIUS_MODEL_ID")),
    reason="Nebius credentials not set",
)


def test_parse_claim_accepts_valid_json() -> None:
    """A well-formed model answer becomes a validated Claim."""
    claim = extractor.parse_claim(
        '{"indicator": "inflation", "country": "per", "year": 2022, "comparator": "gt", "value": 8}'
    )
    assert claim is not None
    assert claim.country == "PER" and claim.comparator == "gt" and claim.value == 8


@pytest.mark.parametrize(
    "raw",
    [
        "not json",
        '{"indicator": null, "country": "PER", "year": 2022, "comparator": "gt", "value": 8}',
        '{"indicator": "crime", "country": "PER", "year": 2022, "comparator": "gt", "value": 8}',
        (
            '{"indicator": "inflation", "country": "PER", "year": 2022, "comparator": "about", '
            '"value": 8}'
        ),
        '{"indicator": "inflation", "country": "PER", "year": 2022, "comparator": "gt"}',
    ],
)
def test_parse_claim_rejects_unusable_answers(raw: str) -> None:
    """Anything outside the catalogue or schema yields None (cannot verify)."""
    assert extractor.parse_claim(raw) is None


def test_settings_require_model_from_env(monkeypatch: pytest.MonkeyPatch) -> None:
    """The model id is never a literal: it must come from NEBIUS_MODEL_ID."""
    monkeypatch.delenv("NEBIUS_MODEL_ID", raising=False)
    with pytest.raises(extractor.ExtractorConfigError, match="NEBIUS_MODEL_ID"):
        extractor.Settings.from_env()


def test_prompt_lists_every_indicator() -> None:
    """The system prompt offers exactly the catalogue keys."""
    from recheck.verdict import INDICATORS

    prompt = extractor.system_prompt()
    assert all(key in prompt for key in INDICATORS)


@needs_nebius
async def test_real_extraction_with_telemetry() -> None:
    """The live open model extracts the Peru claim and reports model and latency."""
    extraction = await extractor.extract("Inflation in Peru was above 8% in 2022")
    assert extraction.claim is not None
    assert extraction.claim.indicator == "inflation"
    assert extraction.claim.country == "PER"
    assert extraction.claim.year == 2022
    assert extraction.claim.comparator in {"gt", "gte"}
    assert extraction.claim.value == 8
    assert extraction.model == os.environ["NEBIUS_MODEL_ID"]
    assert extraction.latency_ms > 0 and extraction.completion_tokens > 0


@needs_nebius
async def test_real_extraction_scales_population() -> None:
    """Population in billions is converted to people."""
    extraction = await extractor.extract("The world population passed 8 billion in 2022")
    assert extraction.claim is not None
    assert extraction.claim.country == "WLD"
    assert extraction.claim.value == pytest.approx(8e9)


@pytest.mark.parametrize(
    "raw",
    [
        (
            '{"kind": "change", "indicator": "gdp_usd", "country": "USA", "start_year": 2000, '
            '"end_year": 2023, "change_type": "multiple", "comparator": "gt", "value": 2}'
        ),
        (
            '{"kind": "compare", "indicator": "inflation", "country": "PER", '
            '"other_country": "CHL", "year": 2022, "comparator": "gt", "value": 1}'
        ),
        (
            '{"kind": "rank", "indicator": "population", "country": "IND", "year": 2023, '
            '"position": 1, "order": "highest"}'
        ),
    ],
)
def test_parse_claim_accepts_new_kinds(raw: str) -> None:
    """Change, compare and rank claims validate with their own required fields."""
    assert extractor.parse_claim(raw) is not None


@pytest.mark.parametrize(
    "raw",
    [
        (
            '{"kind": "change", "indicator": "gdp_usd", "country": "USA", "end_year": 2023, '
            '"change_type": "multiple", "comparator": "gt", "value": 2}'
        ),
        (
            '{"kind": "compare", "indicator": "inflation", "country": "PER", "year": 2022, '
            '"comparator": "gt"}'
        ),
        '{"kind": "rank", "indicator": "population", "country": "IND"}',
    ],
)
def test_parse_claim_rejects_incomplete_kinds(raw: str) -> None:
    """A kind without its required fields cannot be verified."""
    assert extractor.parse_claim(raw) is None


@needs_nebius
@pytest.mark.parametrize(
    ("text", "kind"),
    [
        ("US GDP more than doubled between 2000 and 2023", "change"),
        ("Peru had higher inflation than Chile in 2022", "compare"),
        ("India was the most populous country in 2023", "rank"),
    ],
)
async def test_real_extraction_of_new_kinds(text: str, kind: str) -> None:
    """The live model recognises each claim kind."""
    extraction = await extractor.extract(text)
    assert extraction.claim is not None
    assert extraction.claim.kind == kind


def test_max_tokens_from_env(monkeypatch: pytest.MonkeyPatch) -> None:
    """LLM_MAX_TOKENS bounds the completion; reasoning models need headroom."""
    monkeypatch.setenv("NEBIUS_API_KEY", "k")
    monkeypatch.setenv("NEBIUS_BASE_URL", "https://example.invalid/v1")
    monkeypatch.setenv("NEBIUS_MODEL_ID", "m")
    monkeypatch.setenv("LLM_MAX_TOKENS", "900")
    assert extractor.Settings.from_env().max_tokens == 900


@pytest.mark.parametrize(
    ("raw", "kind"),
    [
        (
            (
                '{"indicator": "gdp_usd", "country": "USA", "start_year": 2000, "end_year": 2023, '
                '"change_type": "multiple", "comparator": "gt", "value": 2}'
            ),
            "change",
        ),
        (
            (
                '{"indicator": "inflation", "country": "PER", "other_country": "CHL", "year": 2022, '
                '"comparator": "gt"}'
            ),
            "compare",
        ),
        ('{"indicator": "population", "country": "IND", "year": 2023, "position": 1}', "rank"),
        (
            (
                '{"indicator": "inflation", "country": "PER", "year": 2022, "comparator": "gt", '
                '"value": 8}'
            ),
            "value",
        ),
    ],
)
def test_missing_kind_is_inferred_from_fields(raw: str, kind: str) -> None:
    """Models sometimes drop 'kind'; the fields that are present decide it."""
    claim = extractor.parse_claim(raw)
    assert claim is not None and claim.kind == kind


def test_parse_claims_keeps_quotes_and_drops_bad_items() -> None:
    """Valid claims keep their quote; invalid ones are dropped; the limit applies."""
    raw = (
        '{"claims": [{"quote": "Inflation hit 8.3% in 2022.", "kind": "value", '
        '"indicator": "inflation", "country": "PER", "year": 2022, "comparator": "eq", '
        '"value": 8.3}, {"quote": "Crime rose.", "indicator": "crime", "country": "PER"}, '
        '{"quote": "India leads.", "kind": "rank", "indicator": "population", '
        '"country": "IND", "year": 2023, "position": 1}]}'
    )
    items = extractor.parse_claims(raw, limit=5)
    assert [quote for quote, _ in items] == ["Inflation hit 8.3% in 2022.", "India leads."]
    assert len(extractor.parse_claims(raw, limit=1)) == 1
    assert extractor.parse_claims("not json", limit=3) == []


ARTICLE = (
    "Peru's economy faced pressure last year. Inflation in Peru reached 8.3% in 2022, the "
    "highest level in decades, while neighbouring Chile saw prices rise 11.6%. Meanwhile "
    "India overtook China as the most populous country in 2023. Analysts expect growth to "
    "recover next year."
)


@needs_nebius
async def test_real_article_extraction() -> None:
    """The live model lists the checkable claims of a short article with quotes."""
    extraction = await extractor.extract_article(ARTICLE)
    assert 2 <= len(extraction.items) <= 3
    assert all(quote for quote, _ in extraction.items)
    assert {claim.indicator for _, claim in extraction.items} <= {"inflation", "population"}


def test_article_settings_use_their_own_model_and_budget(monkeypatch: pytest.MonkeyPatch) -> None:
    """Articles may use another model and a larger token budget; both fall back."""
    monkeypatch.setenv("NEBIUS_API_KEY", "k")
    monkeypatch.setenv("NEBIUS_BASE_URL", "https://example.invalid/v1")
    monkeypatch.setenv("NEBIUS_MODEL_ID", "single-model")
    monkeypatch.delenv("NEBIUS_ARTICLE_MODEL_ID", raising=False)
    monkeypatch.delenv("LLM_ARTICLE_MAX_TOKENS", raising=False)
    assert extractor.Settings.for_article().model_id == "single-model"
    monkeypatch.setenv("NEBIUS_ARTICLE_MODEL_ID", "article-model")
    monkeypatch.setenv("LLM_ARTICLE_MAX_TOKENS", "2500")
    cfg = extractor.Settings.for_article()
    assert cfg.model_id == "article-model" and cfg.max_tokens == 2500


def test_parse_claims_skips_projections() -> None:
    """Figures for the current or a future year are projections and are dropped."""
    raw = (
        '{"claims": [{"quote": "GDP growth 3.0% (2026)", "kind": "value", '
        '"indicator": "gdp_growth", "country": "PER", "year": 2026, "comparator": "eq", '
        '"value": 3}, {"quote": "Population 33.7 million (2023)", "kind": "value", '
        '"indicator": "population", "country": "PER", "year": 2023, "comparator": "eq", '
        '"value": 33700000}]}'
    )
    items = extractor.parse_claims(raw, limit=3, current_year=2026)
    assert [claim.year for _, claim in items] == [2023]


def test_is_projection_checks_every_year_field() -> None:
    """Change claims ending in the current year are projections too."""
    claim = extractor.Claim(
        kind="change",
        indicator="gdp_usd",
        country="USA",
        start_year=2000,
        end_year=2026,
        change_type="multiple",
        comparator="gt",
        value=2,
    )
    assert extractor.is_projection(claim, current_year=2026)
    assert not extractor.is_projection(claim.model_copy(update={"end_year": 2023}), 2026)


def test_prompt_explains_tonnes_and_new_indicators() -> None:
    """The prompt tells the model how to write tonnes and lists the OWID keys."""
    prompt = extractor.system_prompt()
    assert "tonnes" in prompt and "co2_per_capita" in prompt and "renewable_electricity" in prompt
