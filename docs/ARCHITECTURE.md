# Architecture

## Flow

1. A person sends a claim with numbers to the agent in ASI:One.
2. The agent acknowledges at once and counts the sender (hashed) for Merry
   Shipmas.
3. An open-weights model on Nebius Token Factory turns the text into a
   structured claim: indicator, country, year, comparator and value.
4. The agent builds a recomputation script from `src/recheck/verdict.py` and
   runs it inside a fresh Luxor sandbox. The script fetches the World Bank
   figure and judges the claim.
5. The agent replies with the verdict, the real figure, the public source URL,
   and proof lines for Nebius (model, latency, tokens/s) and Luxor (session,
   exit code, duration).

Every step has a timeout; the whole reply stays under the 15 s guard.

## Data sources

| Item | World Bank | Our World in Data |
| --- | --- | --- |
| Access | JSON API, no key | CSV per chart, no key |
| Host | `api.worldbank.org` | `ourworldindata.org` |
| Licence | CC BY 4.0 | CC BY 4.0 |
| Cadence | Annual | Annual (per dataset) |
| Cited as | API URL of the figure | Chart of the country |

World Bank indicators: inflation, GDP growth, unemployment, population, GDP,
GDP per capita, life expectancy and extreme poverty.

Our World in Data indicators: CO2 emissions per capita and total, share of
electricity from renewables, urban population share, homicide rate, child
mortality, internet users share and electricity generation.

Providers live in `src/recheck/sources.py`; the catalogue is
`sources.INDICATORS`. Both modules are inlined into the VM script, and the VM
egress allow-list is `api.worldbank.org` and `ourworldindata.org` only.

## Verdict rules

- `eq`: within 5 % is TRUE, within 20 % is MISLEADING, otherwise FALSE.
- `gt`, `gte`, `lt`, `lte`: satisfied is TRUE; missed by at most 5 % is
  MISLEADING; otherwise FALSE.
- No data, unknown country or indicator outside the catalogue: CANNOT_VERIFY.
  The agent never invents a number.

## Example claims (real data, checked 2026-12-13)

| Claim | World Bank value | Verdict |
| --- | --- | --- |
| Inflation in Peru was above 8% in 2022 | 8.33 % | TRUE |
| World population passed 8 billion in 2022 | 7.989 billion | MISLEADING |
| US unemployment was under 4% in 2023 | 3.64 % | TRUE |
| Argentina's inflation was below 100% in 2023 | 133.5 % | FALSE |
| Mexico's GDP grew 3.1% in 2023 | 3.11 % | TRUE |

## Runtime

The agent runs on `ai1-aws` and receives messages through the Agentverse
mailbox. Configuration comes only from environment variables; names are listed
in `.env.example`.
