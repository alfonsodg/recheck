# Architecture

Draft. Pending the Fetch.ai Playbook and an approved v1 issue.

## Intended flow

1. A person sends a claim with numbers to the agent in ASI:One.
2. A Nebius open-weights model extracts the claim and chooses an open data source.
3. The agent writes and runs the recomputation inside a Luxor Linux sandbox.
4. The agent replies with a verdict (true, false, misleading, cannot verify),
   the script and the source.
5. Each distinct sender is reported once to Merry Shipmas (`MS_INGEST_KEY`,
   `MS_PROJECT_ID`) using a hashed identifier.

## Open questions

- How the agent is registered and listed in ASI:One (Playbook).
- Which open data source covers the v1 claims.
- Luxor sandbox API and limits.
