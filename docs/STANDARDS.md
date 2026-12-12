# Standards

| | |
| --- | --- |
| **Project** | Recheck |
| **Location** | `docs/STANDARDS.md` |

## Ownership

- Global rules: `AGENTS.md` (global) and `docs/guides/` of the prompts repository.
- Project rules: `project-rules.yml`, rendered into the untracked `AGENTS.md`.
  Never edit the rendered file by hand.
- Operational facts (hosts, keys, URLs): `INFRA.md`, untracked.

## Conventions

- Python 3.14.10 with `uv`; exact versions in `pyproject.toml`.
- Type hints and a docstring on every function and class.
- Configuration only from environment variables (names in `.env.example`).
- Files under 300 lines, never above 500.
- Conventional Commits with the issue number: `type(scope): subject (#issue)`.
- Lint with `ruff`; tests with `pytest` using real open data by default.
