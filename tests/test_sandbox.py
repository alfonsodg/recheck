"""Tests for the Luxor sandbox runner (issue #7).

The real-sandbox tests need LUXOR_API_KEY and run on the validation node;
they are skipped elsewhere so a missing key never looks like a pass.
"""

from __future__ import annotations

import json
import os

import pytest

from recheck import sandbox

needs_luxor = pytest.mark.skipif(not os.getenv("LUXOR_API_KEY"), reason="LUXOR_API_KEY not set")


def test_build_script_embeds_verdict_source_and_params() -> None:
    """The script is the tested verdict module plus the claim parameters."""
    params = {
        "indicator": "inflation",
        "country": "PER",
        "year": 2022,
        "comparator": "gt",
        "value": 8,
    }
    script = sandbox.build_script(params)
    assert "def judge(" in script and "def main(" in script
    assert json.dumps(params, sort_keys=True) in script
    compile(script, "recheck_job.py", "exec")


def test_parse_output_reads_last_json_line() -> None:
    """Only the last stdout line is the result."""
    assert sandbox.parse_output('noise\n{"verdict": "TRUE"}\n') == {"verdict": "TRUE"}


def test_parse_output_rejects_garbage() -> None:
    """Non-JSON output is an error, never a silent verdict."""
    with pytest.raises(sandbox.SandboxError):
        sandbox.parse_output("Traceback ...")


def test_settings_from_env(monkeypatch: pytest.MonkeyPatch) -> None:
    """Timeouts and allowed domains come from the environment."""
    monkeypatch.setenv("LUXOR_EXEC_TIMEOUT_SECONDS", "7")
    monkeypatch.setenv("LUXOR_ALLOW_DOMAINS", "api.worldbank.org, example.org")
    settings = sandbox.Settings.from_env()
    assert settings.exec_timeout == 7
    assert settings.allow_domains == ["api.worldbank.org", "example.org"]


@needs_luxor
async def test_real_sandbox_recomputes_claim() -> None:
    """A real Luxor VM fetches World Bank data and judges the Peru 2022 claim."""
    params = {
        "indicator": "inflation",
        "country": "PER",
        "year": 2022,
        "comparator": "gt",
        "value": 8,
    }
    run = await sandbox.run_claim(params)
    assert run.result["verdict"] == "TRUE"
    assert run.exit_code == 0
    assert run.session_id
    assert run.duration_ms > 0


@needs_luxor
async def test_real_sandbox_blocks_other_domains() -> None:
    """The VM can only reach the allow-listed open-data host."""
    code = "import urllib.request; urllib.request.urlopen('https://example.com', timeout=5)"
    run = await sandbox.run_python(code)
    assert run.exit_code != 0
