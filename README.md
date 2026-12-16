# Recheck

Recheck checks claims with numbers. Send it a statistic you read in the news
and it recomputes the figure on World Bank open data inside an isolated Linux
VM, then answers with a verdict (TRUE, FALSE, MISLEADING or CANNOT VERIFY), the
real figure, the public source URL and the code it ran.

Built for Merry Shipmas: Main challenge Fetch.ai, Power-Ups Nebius and Luxor.

## Try it

Talk to `@recheck-ai` in ASI:One, for example:

> Inflation in Peru was above 8% in 2022.

Try it in the browser, no account: <https://recheck.apulab.info>.

Worked examples with real answers and sources, no sign-in needed:
[`docs/EXAMPLES.md`](docs/EXAMPLES.md).

Covered, for any country or the world: inflation, GDP growth, unemployment,
population, GDP, GDP per capita, life expectancy and extreme poverty (World
Bank), plus CO2 emissions, renewable electricity, urban population, homicide
rate, child mortality, internet users and electricity generation (Our World in
Data). Claims can be a single figure, a change between two years, a comparison
between countries or a ranking.

## How each sponsor is used

- **Fetch.ai**: uAgents Chat Protocol agent on Agentverse (mailbox), with an
  immediate acknowledgement and a 15 s guard. Code: `src/recheck/agent.py` and
  `src/recheck/handler.py`.
- **Nebius Token Factory**: an open-weights model turns free text into a
  structured claim. Each answer shows the model, latency and tokens/s read from
  the live response. Code: `src/recheck/extractor.py`.
- **Luxor Agent Cloud**: every check runs in a fresh Luxor VM that can only
  reach the World Bank API. The answer shows the session id, exit code and
  duration. Code: `src/recheck/sandbox.py`.

The recomputation code is `src/recheck/verdict.py`. The same tested file is
copied into the VM, so the code in the repo is the code that produced the
verdict.

## Run

Configuration comes only from environment variables; see `.env.example`.

```bash
make lint
make test
make run
```

Tests use real open data. The Nebius and Luxor tests run only when their keys
are set.

The node supervises the agent with systemd (`deploy/`).
`uv run recheck-selftest` replays five example claims and exits 1 on
failure.

Documentation: `docs/STANDARDS.md` and `docs/ARCHITECTURE.md`.
