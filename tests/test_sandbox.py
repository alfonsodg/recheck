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
async def test_real_sandbox_blocks_other_domains(full_network: None) -> None:
    """The VM can only reach the allow-listed open-data host."""
    code = "import urllib.request; urllib.request.urlopen('https://example.com', timeout=5)"
    run = await sandbox.run_python(code)
    assert run.exit_code != 0


def test_batch_script_runs_main_per_item() -> None:
    """A list of claims becomes one script that prints a JSON list."""
    script = sandbox.build_script([{"indicator": "inflation"}, {"indicator": "population"}])
    assert "[main(p) for p in PARAMS]" in script
    compile(script, "batch.py", "exec")


def test_parse_output_wraps_lists() -> None:
    """A JSON list is returned under 'results'."""
    assert sandbox.parse_output('[{"verdict": "TRUE"}]') == {"results": [{"verdict": "TRUE"}]}


def test_page_domains_are_scoped_to_the_host() -> None:
    """Page egress allows only the page host and its www twin."""
    assert sandbox.page_domains("https://en.wikipedia.org/wiki/X") == [
        "en.wikipedia.org",
        "www.en.wikipedia.org",
    ]
    assert sandbox.page_domains("https://www.bbc.com/a") == ["www.bbc.com", "bbc.com"]
    with pytest.raises(sandbox.SandboxError):
        sandbox.page_domains("not a url")


@needs_luxor
async def test_real_page_fetch_inside_vm(full_network: None) -> None:
    """A real page is downloaded and read inside a VM scoped to its host."""
    run = await sandbox.fetch_page("https://en.wikipedia.org/wiki/Economy_of_Peru")
    assert run.result["ok"] is True
    assert "Peru" in run.result["title"]
    assert len(run.result["text"]) > 500


@needs_luxor
async def test_real_batch_of_claims_in_one_vm() -> None:
    """Several claims are recomputed in a single VM, in order."""
    items = [
        {"indicator": "inflation", "country": "PER", "year": 2022, "comparator": "gt", "value": 8},
        {"kind": "rank", "indicator": "population", "country": "IND", "year": 2023, "position": 1},
    ]
    run = await sandbox.run_claims(items)
    assert [r["verdict"] for r in run.result["results"]] == ["TRUE", "TRUE"]


def test_script_inlines_sources_and_verdict() -> None:
    """The VM script carries both modules, one future import, no package imports."""
    script = sandbox.build_script({"indicator": "co2_per_capita"})
    assert "def owid_table(" in script and "def judge(" in script
    assert script.count("from __future__ import annotations") == 1
    assert "from recheck" not in script
    compile(script, "recheck_job.py", "exec")


def test_default_egress_covers_both_data_hosts(monkeypatch: pytest.MonkeyPatch) -> None:
    """Without LUXOR_ALLOW_DOMAINS the VM can reach World Bank and OWID only."""
    monkeypatch.delenv("LUXOR_ALLOW_DOMAINS", raising=False)
    assert sandbox.Settings.from_env().allow_domains == [
        "api.worldbank.org",
        "ourworldindata.org",
    ]
