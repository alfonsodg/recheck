"""Run the recomputation inside a disposable Luxor Agent Cloud sandbox.

Each check gets a fresh Linux VM that can only reach the open-data host. The
script it runs is the tested `recheck.verdict` module plus the claim, and the
VM is always terminated, on success and on failure.
"""

from __future__ import annotations

import asyncio
import dataclasses
import inspect
import json
import os
import re
import time
from dataclasses import dataclass, field
from types import ModuleType
from urllib.parse import urlparse

import structlog
from luxor_ai import Sandbox, WaitReadyFailedError

from recheck import page, sources, verdict

log = structlog.get_logger("recheck.sandbox")

SCRIPT_NAME = "recheck_job.py"
DATA_HOSTS = ("api.worldbank.org", "ourworldindata.org")


class SandboxError(RuntimeError):
    """The sandbox did not produce a usable result."""


@dataclass(frozen=True)
class Settings:
    """Sandbox limits, read from the environment."""

    create_timeout: float = 10.0
    exec_timeout: float = 10.0
    max_duration: int = 120
    allow_domains: list[str] = field(default_factory=lambda: list(DATA_HOSTS))

    @classmethod
    def from_env(cls) -> Settings:
        """Build settings from LUXOR_* variables, keeping defaults when unset."""
        domains = os.getenv("LUXOR_ALLOW_DOMAINS", "")
        return cls(
            create_timeout=float(os.getenv("LUXOR_CREATE_TIMEOUT_SECONDS", "10")),
            exec_timeout=float(os.getenv("LUXOR_EXEC_TIMEOUT_SECONDS", "10")),
            max_duration=int(os.getenv("LUXOR_MAX_DURATION_SECONDS", "120")),
            allow_domains=[d.strip() for d in domains.split(",") if d.strip()] or list(DATA_HOSTS),
        )


@dataclass(frozen=True)
class SandboxRun:
    """Outcome of one execution inside a Luxor VM."""

    session_id: str
    exit_code: int
    duration_ms: int
    stdout: str
    stderr: str
    result: dict = field(default_factory=dict)


def module_source(modules: tuple[ModuleType, ...]) -> str:
    """Concatenate stdlib modules into one script body.

    Intra-package imports are removed (the code is inlined) and only the first
    module keeps its `from __future__` line, which must stay at the top.
    """
    parts: list[str] = []
    for index, module in enumerate(modules):
        source = re.sub(
            r"^from recheck\.\w+ import \([^)]*\)\n",
            "",
            inspect.getsource(module),
            flags=re.MULTILINE,
        )
        source = re.sub(r"^from recheck\.\w+ import .*\n", "", source, flags=re.MULTILINE)
        if index:
            source = source.replace("from __future__ import annotations\n", "")
        parts.append(source)
    return "\n\n".join(parts)


def build_script(params: dict | list, modules: tuple[ModuleType, ...] = (sources, verdict)) -> str:
    """Return the script run in the VM: stdlib modules plus the parameters.

    A list of parameters runs main() once per item and prints a JSON list.
    """
    payload = json.dumps(params, sort_keys=True)
    call = "[main(p) for p in PARAMS]" if isinstance(params, list) else "main(PARAMS)"
    return (
        module_source(modules)
        + f"\n\nimport json  # noqa: E402\n\nPARAMS = json.loads({payload!r})\n\n"
        + f'if __name__ == "__main__":\n    print(json.dumps({call}))\n'
    )


def parse_output(stdout: str) -> dict:
    """Read the JSON result from the last non-empty stdout line."""
    lines = [line for line in stdout.splitlines() if line.strip()]
    try:
        result = json.loads(lines[-1])
    except (IndexError, json.JSONDecodeError) as exc:
        raise SandboxError("sandbox output is not a JSON result") from exc
    if isinstance(result, list):
        return {"results": result}
    if not isinstance(result, dict):
        raise SandboxError("sandbox result is not an object")
    return result


def _execute(code: str, settings: Settings) -> SandboxRun:
    """Create a VM, run `code` with python3, and always terminate the VM."""
    started = time.perf_counter()
    try:
        sb = Sandbox.create(
            name="recheck-job",
            allow_inbound=False,
            allow_domains=settings.allow_domains,
            max_duration=settings.max_duration,
            timeout=settings.create_timeout,
        )
    except WaitReadyFailedError as err:
        err.sandbox.close()
        raise
    with sb:
        sb.fs.write_text(SCRIPT_NAME, code)
        result = sb.exec("python3", SCRIPT_NAME, timeout=settings.exec_timeout)
        session_id = str(sb.id)
    elapsed = int((time.perf_counter() - started) * 1000)
    log.info("sandbox_run", session_id=session_id, exit_code=result.exit_code, ms=elapsed)
    return SandboxRun(
        session_id=session_id,
        exit_code=result.exit_code,
        duration_ms=elapsed,
        stdout=result.stdout_text,
        stderr=result.stderr_text,
    )


async def run_python(code: str, settings: Settings | None = None) -> SandboxRun:
    """Run arbitrary python3 code in a fresh VM without blocking the event loop."""
    return await asyncio.to_thread(_execute, code, settings or Settings.from_env())


async def run_claim(params: dict, settings: Settings | None = None) -> SandboxRun:
    """Recompute one claim in a fresh VM and attach the parsed result."""
    run = await run_python(build_script(params), settings)
    if run.exit_code != 0:
        raise SandboxError(f"recomputation exited with code {run.exit_code}")
    return dataclasses.replace(run, result=parse_output(run.stdout))


async def run_claims(items: list[dict], settings: Settings | None = None) -> SandboxRun:
    """Recompute several claims in one VM; result['results'] keeps their order."""
    run = await run_python(build_script(items), settings)
    if run.exit_code != 0:
        raise SandboxError(f"recomputation exited with code {run.exit_code}")
    return dataclasses.replace(run, result=parse_output(run.stdout))


def page_domains(url: str) -> list[str]:
    """Egress for a page fetch: only the page host and its www/bare twin."""
    host = (urlparse(url).hostname or "").lower()
    if not host:
        raise SandboxError("not a valid URL")
    twin = host[4:] if host.startswith("www.") else f"www.{host}"
    return [host, twin]


async def fetch_page(url: str, settings: Settings | None = None) -> SandboxRun:
    """Download and read a page inside a VM that can reach only that host."""
    base = settings or Settings.from_env()
    scoped = dataclasses.replace(base, allow_domains=page_domains(url))
    max_chars = int(os.getenv("ARTICLE_MAX_CHARS", "6000"))
    script = build_script({"url": url, "max_chars": max_chars}, modules=(page,))
    run = await run_python(script, scoped)
    if run.exit_code != 0:
        raise SandboxError(f"page fetch exited with code {run.exit_code}")
    return dataclasses.replace(run, result=parse_output(run.stdout))
