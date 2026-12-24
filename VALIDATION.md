# Delivery validation

Checked December 23, 2026, in the local authoring workspace.

## GitHub validation

[GitHub Actions run 2](https://github.com/bivasb/ticker-gossip/actions/runs/51505225408)
installed the full project on Python 3.11 and completed successfully:

- Ruff: all checks passed.
- Pytest: **19 passed**, with no skipped tests.
- The two-service integration exercised the actual A2A SDK, Agent Card discovery,
  streamed progress, JSON artifacts, and task completion through ASGI transports.
- Invalid request handling also passed after normalizing SDK protocol exceptions
  at the client boundary.
- The architecture, briefing workflow, and protocol diagrams were visually checked
  in their published GitHub previews.

The run used a2a-sdk 0.3.26, LangGraph 1.3.6, Streamlit 1.69.0, and OpenAI SDK
2.54.0. Three warnings concern the deliberately retained A2A 0.3 compatibility
client. No paid APIs were called by the automated tests. Standalone Streamlit
browser use, live provider requests, and AWS deployment remain unverified.

## Initial local checks

| Check | Result |
| --- | --- |
| Python syntax compilation for app, launcher, package, and tests | Passed |
| Contract, API-tool, and model-boundary tests | 15 passed |
| Graph test module | Skipped: LangGraph and A2A dependencies unavailable |
| A2A integration test module | Skipped: A2A dependency unavailable |
| Complete dependency installation | Blocked: workspace could not resolve pypi.org |
| Ruff | Not run: dependency installation unavailable |
| Streamlit browser session | Not run: Streamlit dependency unavailable |
| Live Finnhub/OpenAI requests | Not run: API credentials not configured in this workspace |
| AWS AgentCore deployment | Not attempted; local-first phase |

The 15 executed tests use existing Python dependencies and mocked provider
responses. They cover ticker normalization, request limits, offline fixture
behavior, missing credentials, evidence URL/date filtering, API caching, safe
provider errors, model request cost controls, token accounting, and rejection
of incomplete model responses. They do not establish that the unexecuted
LangGraph/A2A/Streamlit stack works end to end.

The two locally skipped modules contain four integration/graph tests. They
subsequently ran and passed on GitHub, as recorded above. For a local smoke test,
launch `uv run python run_local.py`, submit a demo brief in the browser, and
perform a live request after entering keys locally.

No lockfile was generated in the local workspace because dependency resolution
did not complete there. The tested dependency combination above records the
successful GitHub environment, while the project currently retains version ranges.
