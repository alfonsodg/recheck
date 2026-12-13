"""Turn free text into a structured claim with an open-weights model on Nebius.

The model id, base URL and key come only from the environment. Every call
reports the live model name, latency and tokens per second, which the reply
shows as runtime proof.
"""

from __future__ import annotations

import os
import time
from dataclasses import dataclass
from typing import Literal

import structlog
from openai import AsyncOpenAI
from pydantic import BaseModel, ValidationError, field_validator, model_validator

from recheck.verdict import INDICATORS

log = structlog.get_logger("recheck.extractor")


class ExtractorConfigError(RuntimeError):
    """Required Nebius configuration is missing."""


class Claim(BaseModel):
    """A numeric claim the verdict module can check (value, change, compare, rank)."""

    kind: Literal["value", "change", "compare", "rank"] = "value"
    indicator: str
    country: str
    year: int | None = None
    comparator: Literal["eq", "gt", "gte", "lt", "lte"] = "eq"
    value: float | None = None
    other_country: str | None = None
    start_year: int | None = None
    end_year: int | None = None
    change_type: Literal["percent", "absolute", "multiple"] | None = None
    position: int | None = None
    order: Literal["highest", "lowest"] = "highest"

    @model_validator(mode="before")
    @classmethod
    def _infer_kind(cls, data: object) -> object:
        """Deduce a missing kind from the fields the model did return."""
        if not isinstance(data, dict) or data.get("kind"):
            return data
        if data.get("start_year") is not None and data.get("end_year") is not None:
            kind = "change"
        elif data.get("other_country"):
            kind = "compare"
        elif data.get("position") is not None:
            kind = "rank"
        else:
            kind = "value"
        return {**data, "kind": kind}

    @field_validator("indicator")
    @classmethod
    def _known_indicator(cls, value: str) -> str:
        """Only catalogue indicators are accepted."""
        if value not in INDICATORS:
            raise ValueError("indicator outside the catalogue")
        return value

    @field_validator("country", "other_country")
    @classmethod
    def _iso3(cls, value: str | None) -> str | None:
        """Country codes are three-letter ISO or World Bank aggregate codes."""
        if value is None:
            return None
        code = value.strip().upper()
        if len(code) != 3 or not code.isalpha():
            raise ValueError("country must be a 3-letter code")
        return code

    @model_validator(mode="after")
    def _required_per_kind(self) -> Claim:
        """Each kind carries the fields its computation needs."""
        required = {
            "value": ("value",),
            "change": ("start_year", "end_year", "change_type", "value"),
            "compare": ("other_country",),
            "rank": ("year",),
        }[self.kind]
        missing = [name for name in required if getattr(self, name) is None]
        if missing:
            raise ValueError(f"missing {', '.join(missing)} for {self.kind}")
        return self


@dataclass(frozen=True)
class Settings:
    """Nebius Token Factory connection settings."""

    api_key: str
    base_url: str
    model_id: str
    timeout: float
    max_tokens: int = 600

    @classmethod
    def from_env(cls) -> Settings:
        """Read NEBIUS_* and LLM_TIMEOUT_SECONDS; fail loudly when one is missing."""
        values = {
            name: os.getenv(name, "").strip()
            for name in ("NEBIUS_API_KEY", "NEBIUS_BASE_URL", "NEBIUS_MODEL_ID")
        }
        missing = [name for name, value in values.items() if not value]
        if missing:
            raise ExtractorConfigError(f"missing {', '.join(missing)}")
        return cls(
            api_key=values["NEBIUS_API_KEY"],
            base_url=values["NEBIUS_BASE_URL"],
            model_id=values["NEBIUS_MODEL_ID"],
            timeout=float(os.getenv("LLM_TIMEOUT_SECONDS", "12")),
            max_tokens=int(os.getenv("LLM_MAX_TOKENS", "600")),
        )


@dataclass(frozen=True)
class Extraction:
    """Extraction result plus the runtime proof of the open model."""

    claim: Claim | None
    model: str
    latency_ms: int
    completion_tokens: int

    @property
    def tokens_per_sec(self) -> float:
        """Completion throughput measured on this call."""
        return round(self.completion_tokens / max(self.latency_ms / 1000, 1e-3), 1)


def system_prompt() -> str:
    """Instructions listing the catalogue and the claim kinds the model must use."""
    keys = ", ".join(
        f"{key} ({entry['label']}, {entry['unit']})" for key, entry in INDICATORS.items()
    )
    return (
        "You turn a statistical claim into one JSON object. indicator is one of: "
        + keys
        + ", or null if none fits. Countries are ISO 3166-1 alpha-3 codes (WLD = world). "
        "comparator is eq, gt, gte, lt or lte (above/more than = gt, at least/passed = gte, "
        "below/under = lt, about/was = eq). Numbers are plain: percent as a number "
        "(8% -> 8), people and US$ in full (8 billion -> 8000000000). kind is one of: "
        "value {indicator, country, year, comparator, value}; "
        "change {indicator, country, start_year, end_year, change_type: percent|absolute|"
        "multiple, comparator, value} (doubled -> multiple eq 2, more than doubled -> "
        "multiple gt 2, grew 20% -> percent eq 20, fell -> absolute lt 0, rose 3 points -> "
        "absolute eq 3); "
        "compare {indicator, country, other_country, year, comparator, value: factor, "
        "default 1} (higher than -> gt, twice as high as -> eq 2); "
        "rank {indicator, country, year, position: 1 for the top, order: highest|lowest} "
        "(the largest/most -> position 1 highest, second lowest -> position 2 lowest). "
        "Always include kind. Answer with the JSON object only."
    )


def parse_claim(raw: str) -> Claim | None:
    """Validate the model answer; None means the claim cannot be verified."""
    try:
        return Claim.model_validate_json(raw)
    except ValidationError:
        return None


async def extract(text: str, settings: Settings | None = None) -> Extraction:
    """Ask the open model for the structured claim and measure the call."""
    cfg = settings or Settings.from_env()
    client = AsyncOpenAI(api_key=cfg.api_key, base_url=cfg.base_url, timeout=cfg.timeout)
    started = time.perf_counter()
    response = await client.chat.completions.create(
        model=cfg.model_id,
        temperature=0,
        max_tokens=cfg.max_tokens,
        response_format={"type": "json_object"},
        messages=[
            {"role": "system", "content": system_prompt()},
            {"role": "user", "content": text[:1000]},
        ],
    )
    latency = int((time.perf_counter() - started) * 1000)
    raw = response.choices[0].message.content or ""
    tokens = response.usage.completion_tokens if response.usage else 0
    log.info("nebius_extract", model=response.model, latency_ms=latency, tokens=tokens)
    return Extraction(parse_claim(raw), response.model or cfg.model_id, latency, tokens)
