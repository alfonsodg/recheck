"""Tests for the restricted-network fallback (issue #20)."""

from __future__ import annotations

import json
import os

import pytest

from recheck import sandbox, sources, verdict

needs_luxor = pytest.mark.skipif(not os.getenv("LUXOR_API_KEY"), reason="LUXOR_API_KEY not set")
PERU = {"indicator": "inflation", "country": "PER", "year": 2022, "comparator": "gt", "value": 8}
OWID = {
    "indicator": "co2_per_capita",
    "country": "USA",
    "year": 2022,
    "comparator": "gt",
    "value": 10,
}


def test_record_fetches_captures_every_download() -> None:
    """Recording returns the verdict and the exact bodies that produced it."""
    result, cache = sources.record_fetches(lambda: [verdict.main(PERU), verdict.main(OWID)])
    assert [r["verdict"] for r in result] == ["TRUE", "TRUE"]
    assert any("api.worldbank.org" in url for url in cache)
    assert any("ourworldindata.org" in url for url in cache)


def test_offline_cache_gives_the_same_verdict_without_network(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """With the cache set, a recomputation never opens a socket and matches online."""
    online, cache = sources.record_fetches(lambda: [verdict.main(PERU), verdict.main(OWID)])

    def no_network(*_a: object, **_k: object) -> None:
        """Fail if anything tries to download."""
        raise AssertionError("network used in offline mode")

    monkeypatch.setattr(sources.urllib.request, "urlopen", no_network)
    monkeypatch.setattr(sources, "CACHE", cache)
    sources._OWID_CACHE.clear()
    offline = [verdict.main(PERU), verdict.main(OWID)]
    assert [r["verdict"] for r in offline] == [r["verdict"] for r in online]
    assert offline[0]["actual"] == online[0]["actual"]


def test_offline_miss_cannot_verify(monkeypatch: pytest.MonkeyPatch) -> None:
    """A URL that was not prefetched is CANNOT_VERIFY, never a download."""
    monkeypatch.setattr(sources, "CACHE", {})
    assert verdict.main(PERU)["verdict"] == "CANNOT_VERIFY"


def test_offline_script_loads_the_cache_file() -> None:
    """The offline script reads the prefetched file and still compiles."""
    script = sandbox.build_script(PERU, cache=True)
    assert f"CACHE = json.load(open({sandbox.CACHE_FILE!r}))" in script
    assert "CACHE = json.load" not in sandbox.build_script(PERU)
    compile(script, "offline.py", "exec")


@needs_luxor
async def test_real_offline_vm_recomputes_from_prefetched_data() -> None:
    """A VM with no network recomputes the claims from the uploaded data."""
    _, cache = sources.record_fetches(lambda: [verdict.main(PERU)])
    run = await sandbox.run_python(
        sandbox.build_script([PERU], cache=True),
        files={sandbox.CACHE_FILE: json.dumps(cache)},
        offline=True,
    )
    assert run.exit_code == 0 and run.mode == "offline"
    assert sandbox.parse_output(run.stdout)["results"][0]["verdict"] == "TRUE"


def test_proof_line_says_when_data_was_prefetched() -> None:
    """The Luxor proof states the offline mode instead of hiding it."""
    online = sandbox.SandboxRun("s1", 0, 900, "", "")
    offline = sandbox.SandboxRun("s2", 0, 900, "", "", mode="offline")
    assert "offline" not in sandbox.luxor_proof(online)
    assert "offline: data prefetched by the agent" in sandbox.luxor_proof(offline)
    assert sandbox.luxor_proof(online, "page").startswith("Luxor sandbox (page) s1")


def test_create_maps_the_credits_error_to_network_restricted(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Luxor's 'purchases credits' rejection becomes NetworkRestricted."""
    from luxor_ai import InvalidArgumentError

    def refuse(**_kwargs: object) -> None:
        """Simulate the workspace refusing an egress allow-list."""
        raise InvalidArgumentError(
            "none of the requested domains are reachable until the workspace purchases credits"
        )

    monkeypatch.setattr(sandbox.Sandbox, "create", staticmethod(refuse))
    with pytest.raises(sandbox.NetworkRestricted):
        sandbox._create(sandbox.Settings(), offline=False)
