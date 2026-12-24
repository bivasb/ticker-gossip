# Ticker Gossip

![Ticker Gossip: LangGraph, A2A, and Streamlit](assets/banner.svg)

A small finance app for learning **LangGraph, A2A, and agent deployment**.
A Streamlit front end asks a Watchlist Agent for a briefing. The Watchlist Agent
fetches quotes, delegates news analysis to a separate News Analyst Agent over
A2A, and returns a structured briefing artifact.

The live model is **GPT-5 nano**. Demo mode runs the same graphs and A2A handoff
with fictional data and deterministic labels, with zero external API calls.

## How it works

![Ticker Gossip service architecture](assets/architecture.svg)

![Briefing workflow from ticker input to JSON artifact](assets/workflow.svg)

The two services use a standard A2A interaction to discover capabilities,
delegate work, stream progress, and return structured evidence.

![A2A discovery, request, progress, artifact, and completion](assets/a2a-protocol.svg)

## Start locally

Install Python 3.11+ and [uv](https://docs.astral.sh/uv/getting-started/installation/).
From this project's directory:

```bash
uv sync --extra dev --python 3.11
uv run python run_local.py
```

Open **http://127.0.0.1:8501**. Choose **Demo**, keep NVDA, AMD, and MSFT, and click
**Build my brief**. Ctrl+C stops the front end and both agent servers.

No API keys are required for demo mode. A working PyPI connection is required
for the initial dependency installation. The launcher is a convenience script;
the app itself is a browser-based Streamlit interface.

## Enable live data and GPT-5 nano

Copy the example configuration without overwriting an existing configuration:

```bash
python -c 'from pathlib import Path; p=Path(".env"); p.exists() or p.write_text(Path(".env.example").read_text())'
```

Edit `.env` locally and set `OPENAI_API_KEY` and `FINNHUB_API_KEY`. Restart the
launcher, select **Live**, and submit a brief. Obtain a Finnhub key through
[Finnhub](https://finnhub.io/). Your provider's plan determines available data
and limits. This project uses its US stock quote and North American company-news endpoints.

The default model ID is `gpt-5-nano`. `OPENAI_MODEL`, reasoning effort, and output
limits are configurable. When changing the model, check that it supports
Responses structured outputs and your selected reasoning effort.

## What you get

- Two independently addressable A2A services, each wrapping a LangGraph.
- Agent Card discovery, streamed task status, structured data parts, and JSON artifacts.
- Quote cards, classified news, evidence links, token usage, and an event inspector.
- Bounded inputs: five tickers, three headlines per ticker, seven-day maximum lookback.
- At most two logical OpenAI requests per brief; no automatic model retries.
- Five-minute in-process market-data caching, and no model calls on ordinary UI rerenders.
- Contract, tool, model-boundary, graph, and A2A integration tests.
- A container recipe for the later AgentCore phase.

## Learn the implementation

Read [the step-by-step teaching guide](docs/TEACHING_GUIDE.md), especially
lessons **2A** (functions, workflows, autonomy, and service boundaries) and
**2B** (A2A discovery, JSON-RPC, SSE framing, task state, and artifacts), then inspect:

| File | What it teaches |
| --- | --- |
| `ticker_gossip/schemas.py` | Validated requests, source evidence, labels, and result contracts |
| `ticker_gossip/tools.py` | API calls, response checks, timestamps, and caching |
| `ticker_gossip/llm.py` | GPT-5 nano, structured outputs, usage, and failure handling |
| `ticker_gossip/graphs.py` | StateGraph nodes, edges, state updates, and remote delegation |
| `ticker_gossip/server.py` | A2A Agent Cards, executor, task lifecycle, and artifacts |
| `ticker_gossip/a2a_client.py` | Discovery, messages, streaming, and artifact consumption |
| `app.py` | Streamlit forms, progress, results, and session state |
| `run_local.py` | Starting, checking, and stopping the three processes |

## Run checks

```bash
uv run pytest -q
uv run ruff check .
```

Graph and protocol tests use actual project dependencies and in-memory ASGI
transports. They require no paid API calls. They skip when the associated
dependencies are missing; skipped tests do not prove integration works.

## Ports and service boundaries

| Service | Local address |
| --- | --- |
| Streamlit | http://127.0.0.1:8501 |
| Watchlist A2A server | http://127.0.0.1:9000/ |
| News Analyst A2A server | http://127.0.0.1:9001/ |
| Watchlist Agent Card | http://127.0.0.1:9000/.well-known/agent-card.json |
| News Analyst Agent Card | http://127.0.0.1:9001/.well-known/agent-card.json |

Both agents expose `/ping`. Local services bind to loopback and have no
authentication. Task storage and caches live in memory and reset on restart.
This first version implements one-shot briefs, streaming, and task retrieval
through the SDK; it does not implement task cancellation, push notifications,
or conversation resumption. Agent Cards advertise the implemented capabilities.

## Cost

OpenAI's documented standard GPT-5 nano rates, checked December 23, 2026, are
$0.05 per million input tokens and $0.40 per million output tokens. A complete
brief totaling 6,000 input and 2,000 output tokens would cost approximately
**$0.0011 in model tokens**. Actual usage varies; output usage includes reasoning
tokens. Data-provider and future cloud charges are separate. Recheck
[model pricing](https://developers.openai.com/api/docs/models/gpt-5-nano) before budgeting.

There is no billing guarantee or dollar hard cap. The app bounds workload and
output, reports returned usage on successful runs, and disables automatic model
retries. A failed or disconnected request may still incur provider charges.

## Delivery validation

See [VALIDATION.md](VALIDATION.md) for checks actually run in the authoring environment.
The initial local build encountered blocked DNS access to PyPI. GitHub Actions
subsequently installed the complete dependencies, passed lint, and passed all
**19 tests**, including the two-service A2A integration. The colored diagrams
were also visually checked on GitHub. Streamlit browser operation and live
provider calls remain separate smoke-test steps.

## Next: AgentCore

The local-first version is the first teaching milestone. The guide contains
the next deployment steps. No AWS resources have been created. Before cloud
deployment, add AgentCore authentication to the A2A client, configure runtime
URLs and secrets, build the correct container architecture, and verify the
AgentCore service contract. The supplied Dockerfile is a starting point for
that phase, not a claim of completed cloud deployment.

## License

[MIT License](LICENSE) · Copyright 2026 Bivas Biswas.
