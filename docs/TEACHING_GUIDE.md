# Build Ticker Gossip: LangGraph, A2A, and a small model

This tutorial explains how the included complete project was developed, why
each piece exists, and how to verify it locally. Read the source files beside
each lesson. The project contains the full implementation; there are no missing
code fragments to reconstruct.

## 1. Start with a small contract

Our user supplies one to five US ticker symbols. The result contains quotes,
classified company news, a short briefing, source URLs, timestamps, and model
usage. It is a point-in-time briefing, not a continuously updating market feed.

![Two-service architecture](../assets/architecture.svg)

There are two services:

| Service | Tools and reasoning | Output |
| --- | --- | --- |
| Watchlist Agent | Quote API, remote News Analyst, GPT-5 nano summarization | BriefResult |
| News Analyst Agent | Company-news API, GPT-5 nano classification | NewsResult |

**Why two services?** To learn discovery and remote collaboration. Each service
can be invoked independently. The Watchlist Agent consumes a result contract
without importing the other agent's graph or sharing its mutable state.

**Checkpoint:** Say which component retrieves evidence, which labels it, and
which assembles the brief before looking at the implementation.

## 2. Understand the three layers

| Layer | Role in this project |
| --- | --- |
| LangGraph | Runs an agent's internal workflow with explicit state, nodes, and edges |
| A2A | Carries discovery, delegation, task updates, and artifacts between services |
| Streamlit | Accepts user input and renders progress, evidence, and results |

An API tool is a Python function performing a bounded request. A remote agent
owns a workflow and returns a task result. In this project, graph edges decide
when tools run. The model supplies classifications and prose, rather than
choosing arbitrary tools or controlling an open-ended loop.

This bounded approach makes cost and behavior easier to explain. Demo mode
simulates both reasoning steps deterministically; live mode uses two model
calls when evidence is available.

## 2A. Decide what actually needs to be an agent

For the exact briefing we are building, a function-based pipeline would be
simpler. Fetch quotes, fetch news, classify the batch, and summarize it. Two
model calls can run inside one process. Multiple agent services are useful here
because learning A2A and preparing for separate deployment are explicit goals.

Separate three independent decisions:

| Decision | Question | Our current choice |
| --- | --- | --- |
| Intelligence | Does interpretation need a model? | Yes, for news classification and prose |
| Control flow | Does the model choose what happens next? | No, the graph fixes the sequence |
| Service boundary | Does a capability run behind a remote contract? | Yes, News Analyst exposes A2A |

Using an LLM, choosing a workflow framework, and deploying remote services
solve different problems. A system can combine these choices in many ways.
For example, a single local function can call an LLM, and a remote service can
follow entirely deterministic rules.

### Functions, tool calls, workflows, and agents

| Term | What happens | Example in this project |
| --- | --- | --- |
| Python function call | Application code invokes known code with arguments | Quote retrieval |
| Model tool calling | A model selects a named operation and arguments; application code executes it | Not used for routing in this version |
| LLM workflow | Code fixes the stages, with models handling selected transformations | Both current LangGraph graphs |
| Agent with autonomy | A model chooses actions from observations toward a goal, within limits | A possible later evidence-research agent |
| A2A service | A capability accepts standard messages and exposes task results across a service boundary | News Analyst's network endpoint |

LangGraph supports both predetermined workflows and agents that select their
own actions. A graph with several LLM nodes does not automatically become
autonomous. Our Watchlist and News Analyst names describe their roles; their
current behavior is a bounded LLM workflow. See
[LangGraph's workflow/agent distinction](https://docs.langchain.com/oss/python/langgraph/workflows-agents).

### When autonomy would earn its cost

Suppose the request becomes: "Investigate whether this week's NVDA headlines
support a change in the earnings outlook."

The amount and type of work now depend on what the system discovers. Missing
evidence might require a wider date window. A product headline might require
checking an earnings release. Conflicting reports might require another
source. The useful next step is conditional on intermediate observations.

An agent could select among approved research actions, inspect each result,
and decide whether it has enough evidence or needs clarification. A stopping
rule, source policy, and request budget would still come from application code.
An explicit rules-based workflow could also handle known branches. Agent
autonomy becomes attractive when maintaining all those branches is less
effective than bounded model decisions.

That behavior is not implemented in our MVP. Adding it later would change the
cost model and require new evaluations. We keep the fixed two-call workflow
while learning the communication protocol.

### When the remote A2A boundary earns its cost

Imagine News Analyst is maintained by another team and serves several apps.
Its developers change news vendors, models, or internal graph structure. The
Watchlist application continues consuming the same agreed NewsResult contract.
Its caller need not import the remote implementation or install its model stack.

Separate hosting also permits independent deployment, scaling, access policies,
and release schedules. Those are service-architecture benefits. A custom API
could provide the same properties. A2A's contribution is a shared convention
for capability descriptions, task lifecycles, messages, and deliverables, which
reduces the amount of bespoke integration each client needs.

| Requirement | Reasonable starting point |
| --- | --- |
| One app, known stages, shared ownership | Local functions or a single graph |
| Natural-language interpretation with fixed stages | Functions plus structured model calls |
| Independent remote capability with a simple stable interface | Ordinary RPC or REST API |
| Interoperable remote agent tasks with discovery and progress | A2A |
| Variable research steps selected from evidence | Bounded agent behavior, with local or remote hosting |

For Ticker Gossip, the deployment boundary and teaching goals justify A2A.
The finance task itself does not require two autonomous agents. That is the
architectural tradeoff to explain when presenting this project.

## 2B. How A2A works underneath the SDK

A2A is an application protocol: a shared set of messages, operations, and
rules for interpreting an interaction. Our project uses its version 0.3
JSON-RPC binding over HTTP, with Server-Sent Events for streaming. A2A also
defines other transport bindings, so this combination describes our chosen
implementation rather than every possible A2A system.

The project is deliberately pinned to the SDK 0.3 series. Read the
[version 0.3 specification](https://a2a-protocol.org/v0.3.0/specification/)
alongside its wire-level examples; newer documentation can use different names.

### The layers on the network

| Layer | What it contributes |
| --- | --- |
| TCP, and TLS for HTTPS | Transport bytes and protect a production connection |
| HTTP | Address an endpoint, carry headers, and return responses |
| JSON-RPC 2.0 | Identify an operation, its arguments, and a correlated result/error |
| A2A | Define agent messages, tasks, states, capabilities, and artifacts |
| Server-Sent Events | Frame successive streamed response events |
| LangGraph | Execute the receiving service's internal work |

These layers have separate responsibilities. A2A uses existing networking
technology. The model is called by the receiving workflow when interpretation
is needed; the model does not operate the HTTP connection.

### 1. Locate a service and read its Agent Card

The client starts with a configured service address in our demo. It requests
`/.well-known/agent-card.json` using HTTP GET. The JSON response describes
identity, skills, input/output modes, streaming support, and authentication
requirements. It lets a caller inspect a service before invoking a skill.

The Card contains metadata, not executable tools or the server's source code.
Its skill descriptions also do not replace an application-specific request
schema. Both sides still need agreement about fields such as tickers and days.

Finding a Card does not automatically locate every agent on the internet.
Registries and private configuration are other discovery approaches. This
version uses two explicit URLs and performs no semantic agent search. Our
client also keeps the configured endpoint instead of following a different
destination advertised in a Card. See
[Agent discovery](https://a2a-protocol.org/v0.3.0/topics/agent-discovery/).

### 2. Submit an operation with an A2A message

The Watchlist client serializes the ticker request to JSON and sends an HTTP
POST to News Analyst's A2A endpoint. The JSON-RPC operation is `message/stream`.

| Request field | Meaning in a representative request |
| --- | --- |
| jsonrpc | The JSON-RPC format version, 2.0 |
| id | Correlates this RPC request and its response envelopes |
| method | The requested operation, message/stream |
| params.message.messageId | Identifies the submitted A2A message |
| params.message.role | user, meaning the caller side of this exchange |
| params.message.parts | Content containers, including our structured JSON DataPart |

The role name `user` can describe a message sent by another agent. It does not
mean a human typed it. The server's handler decodes the envelope, validates the
operation, and passes the message to its executor.

### 3. Turn the message into a tracked task

Our executor creates a Task, assigns its identifiers, and emits it to the event
queue. It then starts the News Analyst graph and publishes working status.

| Identifier | Scope |
| --- | --- |
| JSON-RPC id | One RPC exchange |
| messageId | One communication turn |
| taskId | A tracked unit of work |
| contextId | Related interactions and tasks |
| artifactId | A generated deliverable |

These IDs serve different purposes. Reusing a context ID does not copy another
service's memory. The receiver must maintain any associated application state.
The Watchlist task and News Analyst task are separate units of work, with
separate task IDs. A2A can also return a simple Message for an immediate
interaction; Ticker Gossip chooses tasks for its multi-step briefings. See
[Core concepts](https://a2a-protocol.org/v0.3.0/topics/key-concepts/).

### 4. Stream progress over the HTTP response

The server returns HTTP 200 with `Content-Type: text/event-stream`, and keeps
the response open while work proceeds. SSE frames are UTF-8 text, separated by
blank lines. A frame's `data` field contains a serialized JSON-RPC response.
The SDK reads the stream incrementally and parses complete frames.

This is a one-direction event stream from server to client. The initiating
request carries the client's message. A later client message requires another
request. Our Python HTTP client consumes SSE; the browser's native EventSource
API is not required. TCP packet boundaries do not define event boundaries.
See [SSE framing](https://developer.mozilla.org/en-US/docs/Web/API/Server-sent_events/Using_server-sent_events).

A2A events include task information, status updates, and artifact updates.
Streaming can therefore show completed workflow stages and structured results,
without exposing token-by-token model output. Ticker Gossip streams stage
progress and a complete JSON result. More elaborate implementations can stream
artifact chunks, or use supported polling and webhook patterns. These are
capabilities with their own implementation requirements. See
[A2A streaming](https://a2a-protocol.org/v0.3.0/topics/streaming-and-async/).

### 5. Return evidence as an artifact and complete the task

An artifact is the deliverable generated by the task. Ours contains a JSON
DataPart with NewsResult: classified source evidence, warnings, and usage.
The client validates that result against the expected schema. A completed
status ends the successful task. Progress messages and the deliverable have
different roles, so the UI waits for both result data and completion.

![A2A protocol exchange with colored stages](../assets/a2a-protocol.svg)

The endpoint keeps sending events while the graph runs. In demo mode the
classification step uses fixtures instead of calling OpenAI. The same A2A
exchange is used in both modes.

### 6. Understand interruption and failure

An A2A task can need additional input, fail, be rejected, or complete. Task
state is meaningful independently of a single open HTTP connection. This
permits retrieval or further interaction where the server supports it. A
terminal task remains terminal; related follow-up work starts a new task.
See [Task lifecycle](https://a2a-protocol.org/latest/topics/life-of-a-task/).

Our services keep task state in memory. Restarting the server loses it.
Durable state, reconnection handling, and conversation resumption require
additional implementation. If a connection drops, a caller cannot infer
whether the remote model has already run. A2A IDs do not by themselves
guarantee exactly-once execution, billing, or safe retries. Production callers
need a defined retry and deduplication policy.

An HTTP or protocol error and a failed task are also different observations.
A malformed request can fail before work begins; an accepted task can later
fail while fetching evidence or calling the model. The caller needs to handle
both. This distinction is a practical reason for an explicit task lifecycle.

### What the service boundary shares

The client supplies an agreed request and receives progress and results. It
does not automatically gain access to News Analyst's prompts, model context,
credentials, tools, or graph state. Changing the remote framework can preserve
the same external contract. Compatibility still depends on shared protocol
versions, supported capabilities, and application schemas.

In a cloud deployment, HTTP authentication and authorization govern who may
call the service. An Agent Card describes requirements; the hosting service
must enforce them. Our local loopback-only teaching endpoints do not implement
authentication. AgentCore integration adds that separate responsibility.

### How this relates to ordinary APIs and MCP

A custom RPC service could implement discovery, task IDs, polling, streaming,
and artifacts. A2A standardizes those conventions so separately built clients
and services have a common interaction model. It does not make a model more
capable or make a fixed workflow autonomous.

| Mechanism | Useful interface boundary |
| --- | --- |
| Direct function | Call code inside the application |
| Model tool calling | Let the model request an operation for the host to execute |
| MCP | Standardize access to tools, resources, and related capabilities |
| A2A | Standardize interaction with another service exposing agent work |

An A2A agent can use MCP internally. Ticker Gossip currently calls its two
market-data tools directly and includes no MCP server. See the official
[A2A/MCP comparison](https://a2a-protocol.org/latest/topics/a2a-and-mcp/).

### Exercises that test understanding

1. Explain why moving classification into a local function would preserve the
   finance behavior while removing the remote-service boundary.
2. Find one JSON-RPC id, messageId, taskId, contextId, and artifactId in a saved
   event trace. Explain why those identifiers are not interchangeable.
3. Identify what would have to change to replace the remote LangGraph with
   another framework while retaining the NewsResult contract.
4. Describe how a dropped stream differs from a known failed task, and why
   immediately resubmitting might duplicate work.
5. Name one evidence-dependent decision that would justify adding agent
   autonomy. Identify a measurable benefit before adding a model-driven loop.

## 3. Set up the project

Prerequisites: Python 3.11+, uv, and internet access to PyPI for installation.
Open a terminal inside the extracted `ticker-gossip` folder:

```bash
uv sync --extra dev --python 3.11
uv run python run_local.py
```

`uv sync` creates a project-local virtual environment and resolves the
dependencies in `pyproject.toml`. On a successful first resolution it creates
`uv.lock`. Keep that generated lockfile when committing the project. This
delivery does not include an invented lockfile: dependency resolution was
blocked by the authoring workspace's network restrictions.

Open http://127.0.0.1:8501. The launcher starts the News Analyst, waits for its
health check, starts the Watchlist Agent, waits for its health check, then starts
Streamlit. All three processes stop when you press Ctrl+C.

If you prefer ordinary pip, create and activate a virtual environment first:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e '.[dev]'
python run_local.py
```

The `source` command is for macOS/Linux. Windows users activate with
`.venv\Scripts\Activate.ps1` in PowerShell.

## 4. Run the zero-cost demo first

Choose **Demo**, keep `NVDA, AMD, MSFT`, and click **Build my brief**. The demo
performs actual local HTTP A2A communication and runs the real graph topology.
Its market observations and reasoning outputs are fictional fixtures.

Look for the quote cards, classified headlines, and fictional-data banner.
Open **Behind the brief** to inspect the event trace. Both model-call counters
should be zero. The JSON artifact should validate against `BriefResult`.

The only demo symbols are NVDA, AMD, and MSFT. Unsupported symbols produce
missing-data warnings rather than fabricated fixtures.

**Experiment:** Stop the News Analyst while the other services remain up and
submit a new request. Delegation should fail visibly instead of manufacturing
a result. With the convenience launcher, a stopped child shuts down the group;
use the separate-process commands in lesson 10 for this experiment.

## 5. Define data contracts before prompts

Read `ticker_gossip/schemas.py`.

- `BriefRequest` normalizes symbols, removes duplicates, limits workload, and rejects unknown fields.
- `Quote` includes a source and quote timestamp.
- `NewsItem` holds provider evidence and a source URL.
- `Label` references the evidence by an unchanged ID.
- `LabelBatch` contains the classifier's structured output.
- `NewsResult` and `BriefResult` are the remote result contracts.
- `Usage` holds the provider's returned token counts.

The model never supplies evidence URLs. Those come from the data provider and
are joined to labels by ID. After parsing a classification, `validate_labels`
checks that every news ID appears exactly once. Structured output enforces the
shape; application validation enforces relationships between fields.

**Experiment:** Run the request-boundary tests, then inspect why an unknown
field, invalid symbol, or excessive headline count is rejected.

## 6. Implement the two API tools

Read `ticker_gossip/tools.py` and `ticker_gossip/fixtures.py`.

`quote` calls Finnhub's `/quote` endpoint. `company_news` calls `/company-news`.
Both use the same API provider. The key travels in the `X-Finnhub-Token` header.
It does not appear in URL query strings, A2A messages, downloaded reports, or UI controls.

Successful API responses are cached in each process for five minutes. This
cache reduces repeated market-data requests. It does not cache classifications
or the final briefing: submitting another live brief can make two new model calls.

The news tool keeps recent headlines, removes duplicate URLs per ticker,
limits the number of items, and accepts only HTTP/HTTPS source links. It caps
headlines at 200 characters and summaries at 350 characters before model input.
It does not fetch full articles. Labels describe the headline and supplied
summary, which may be less informative than the complete source article.

Provider data can be missing, delayed, or outside market hours. Render the
returned timestamp rather than calling every observation current. Separate
quote and news timestamps prevent a misleading impression of simultaneity.

**Checkpoint:** Request two headlines per ticker and verify that no ticker has
more than two classified source records.

## 7. Add GPT-5 nano with structured output

Read `ticker_gossip/llm.py`.

The project uses the official OpenAI Python SDK's `AsyncOpenAI` client and
`responses.parse`, with Pydantic models supplied through `text_format`.

| Setting | Default | Purpose |
| --- | --- | --- |
| Model | gpt-5-nano | Small model suited to classification and short summaries |
| Reasoning effort | minimal | Reduce reasoning overhead for this bounded task |
| Maximum output tokens | 2400 per request | Limit generated and reasoning output |
| Automatic retries | 0 | Prevent invisible repeated model requests |
| Response storage | false | Explicitly disable Responses storage for the request |

The News Analyst labels the entire watchlist in one batch. The Watchlist Agent
summarizes the combined result in one request. When no evidence exists, that
stage avoids its model call. There is no extra model used for routing,
formatting, tool selection, or A2A communication.

All retrieved text is treated as evidence, not instructions. The prompts ask
for `unclear` when evidence is insufficient and prohibit claiming that a
headline caused a stock's movement. The program also rejects incomplete
responses, refusals, invalid IDs, and excessively long results.

**Enable live mode:** create `.env` from `.env.example`, enter your OpenAI and
Finnhub keys locally, restart the launcher, and select Live. `.env` is excluded
from Git and the container build context. Do not paste keys into the chat.

Live mode sends bounded Finnhub headlines/summaries to OpenAI. Other than
symbols and those observations, the project does not send a brokerage portfolio
or account information. No broker integration exists in this version.

## 8. Build each LangGraph

Read `ticker_gossip/graphs.py`.

The News Analyst graph has these nodes:

1. `fetch_company_news`: retrieve evidence, recording missing-data warnings.
2. `classify_news`: call the model once or apply demo labels.
3. `publish_news_artifact`: join labels to original evidence and validate NewsResult.

The Watchlist graph has these nodes:

1. `fetch_quotes`: retrieve each ticker's quote.
2. `delegate_over_a2a`: discover and invoke News Analyst, then validate its artifact.
3. `compose_brief`: use the classified evidence to create BriefResult.

Each node returns a partial state update. Edges specify execution order.
`StateGraph(State)` describes the graph; `compile()` makes it executable.
Nothing requires a model call for a node that only retrieves or formats data.

The delegate node uses `get_stream_writer()` to emit progress from the remote
agent as custom LangGraph events. The A2A executor converts graph updates and
custom events into task status messages. This connects internal workflow
progress to what the front end can observe.

Tool failures can yield partial evidence and warnings. A remote-agent or model
failure produces a failed task rather than a fabricated completed brief.

**Experiment:** Add a fourth ticker in live mode. Check that the tool requests
scale with ticker count, while the successful model-call count remains at most two.

## 9. Expose the graphs through A2A

Read `ticker_gossip/server.py` and `ticker_gossip/a2a_client.py`.

The project targets the A2A Python SDK 0.3 series and JSON-RPC transport.
It uses that SDK's compatibility client. A future upgrade to a newer protocol
or client API should be a deliberate dependency change with integration tests.

The server has four important objects:

| Object | Responsibility |
| --- | --- |
| AgentCard | Advertises identity, endpoint, skills, input/output modes, and streaming support |
| GraphExecutor | Translates an A2A request into graph execution and protocol events |
| DefaultRequestHandler | Handles standard A2A operations |
| InMemoryTaskStore | Stores task state for the lifetime of this server process |

When the UI submits a request, the following exchanges occur:

| Stage | Protocol behavior |
| --- | --- |
| Discovery | Client reads `/.well-known/agent-card.json` |
| Request | Client sends a JSON-RPC streaming message containing a structured DataPart |
| Task creation | Server assigns a task ID and context ID and stores the task |
| Work | Server streams status updates as graph nodes finish |
| Remote delegation | Watchlist discovers News Analyst and starts a separate remote task |
| Result | Server emits a TaskArtifactUpdateEvent containing a JSON DataPart |
| Completion | Server emits a completed status |

A task ID identifies one task. A context ID groups related interaction. The
two services have their own task IDs and contexts in this version; their IDs
are not assumed identical. The Watchlist forwards readable inner progress to
the outer stream. It returns its own final artifact to the UI.

The client requires both a result artifact and completed status before treating
the operation as successful. Agent Cards advertise streaming, and explicitly
do not advertise push notifications. Cancellation and conversation resumption
are outside this version's scope; creating a fresh request starts a new task.

## 10. Inspect the services independently

Stop the launcher with Ctrl+C, then use three terminals in the project folder:

Terminal 1:

```bash
uv run python -m ticker_gossip.server news --port 9001
```

Terminal 2:

```bash
uv run python -m ticker_gossip.server watchlist --port 9000
```

Terminal 3:

```bash
uv run streamlit run app.py
```

Open these URLs in your browser:

- http://127.0.0.1:9000/.well-known/agent-card.json
- http://127.0.0.1:9001/.well-known/agent-card.json
- http://127.0.0.1:9000/ping
- http://127.0.0.1:9001/ping

Compare the two Cards' skill IDs. Inspect the downloaded brief JSON and match
its fields back to the Pydantic schemas. The UI's event inspector shows the
outer A2A events with task IDs and context IDs, plus forwarded remote progress.

**Experiment:** Stop Terminal 1's process and submit a request. Observe the
failed delegation. Restart the News Analyst and submit another fresh task.

## 11. Understand the Streamlit front end

Read `app.py`.

Controls live inside `st.form`, so editing a ticker or lookback does not invoke
agents. Submitting the form creates a `BriefRequest` and starts the A2A stream.
`st.status` renders streamed progress. Once the completed JSON artifact arrives,
the UI validates it and stores it in that browser session's `st.session_state`.

Tabs and downloads can trigger a Streamlit rerun. Session state lets the app
redisplay the completed result without charging for another model request.
Pressing Build my brief explicitly starts another request. A new request clears
the previous result first, preventing an old successful brief from being
mistaken for the result of a failed run.

All API credentials are loaded in the local Python processes. Keys are never
requested through browser input fields. The local application has no login
and binds to loopback; adding public network access is a separate deployment step.

## 12. Measure cost with tokens

Rates checked against OpenAI's GPT-5 nano model documentation on December 23,
2026: $0.05 per million input tokens, $0.005 per million cached input tokens,
and $0.40 per million output tokens. The UI uses uncached input pricing for a
simple conservative estimate and only displays it for the default model.

For example, suppose both agents together use 6,000 input and 2,000 output tokens:

| Token type | Calculation | Cost |
| --- | --- | --- |
| Input | 6,000 / 1,000,000 × $0.05 | $0.0003 |
| Output | 2,000 / 1,000,000 × $0.40 | $0.0008 |
| Combined model estimate | Sum | $0.0011 |

This is an illustrative usage calculation, not a benchmark of a live run.
Output-token billing includes reasoning tokens. Data subscriptions and future
AWS runtime usage are separate. Failed or disconnected requests can still be
billed; the UI only has complete usage for successful returned results.

Check actual usage in your OpenAI project. The application limits workload and
output; it does not enforce an account-level dollar budget.

## 13. Verify behavior before deployment

```bash
uv run pytest -q
uv run ruff check .
```

| Test file | What a passing result establishes |
| --- | --- |
| test_contracts_and_tools.py | Input bounds, offline demo, source filtering, API caching, safe errors |
| test_model_boundary.py | Structured-call parameters, token accounting, incomplete-output rejection |
| test_graphs.py | News graph execution and exact label-to-source correspondence |
| test_a2a_integration.py | Both real graph services communicating through the actual A2A SDK |

The protocol integration test routes actual SDK requests through in-memory
ASGI transports. It exercises discovery, streamed status, JSON artifacts, and
completion without using external networks. This verifies the service contract;
it does not replace a manual browser run or a live-provider smoke test.

Read `VALIDATION.md` for which checks were actually executed when this project
was delivered. The initial authoring workspace could not install dependencies;
GitHub Actions later installed them and passed all 19 tests, including graph
and A2A integration tests, with no skips. Missing dependencies still cause those
modules to skip in an incomplete local environment. Do not interpret skipped
modules as successful integration tests.

## 14. Prepare the AgentCore phase

Do this after the local demo and live-provider smoke test work. This version
has not created AWS resources or deployed either agent.

1. Confirm the selected AWS region, account, permissions, and runtime architecture.
2. Resolve and retain dependency versions with `uv.lock`; build and test the two containers.
3. Use the Dockerfile twice, setting `AGENT_NAME` to `news` or `watchlist`.
   Each cloud container listens on `0.0.0.0:9000/` and exposes `/ping`.
4. Configure separate AgentCore Runtime deployments with A2A protocol enabled.
5. Configure runtime URLs, Agent Card URLs, and the Watchlist's News Analyst URL.
   The server accepts `--public-url`; a container entrypoint must pass the deployed URL.
6. Add SigV4 signing or OAuth authentication to discovery and streaming requests.
   The current local A2A client is deliberately unauthenticated and cannot yet
   invoke an authenticated AgentCore deployment.
7. Configure secrets through the runtime's supported credential/secrets mechanism.
   Do not bake `.env` into an image or place credentials in an Agent Card.
8. Verify AgentCore session-header propagation and choose durable task storage
   if task retrieval or reconnects must survive process isolation or restarts.
9. Deploy the front end separately, configure its authenticated Watchlist
   connection, and test discovery, delegation, stream delivery, and artifacts again.
10. Add cloud tracing and check actual runtime and provider costs.

The architecture remains two graph services with one A2A boundary between
them. Cloud authentication, endpoint handling, and hosting are additional work,
which this tutorial leaves visible rather than hiding behind a claimed deployment.

## Troubleshooting

| Symptom | Check |
| --- | --- |
| PyPI/DNS error during installation | Network access to package indexes; this happened in the authoring sandbox |
| Port occupied | Stop the previous launcher or another process using 9000, 9001, or 8501 |
| Cannot reach the agents | Use the launcher or start both servers before Streamlit |
| Live mode unavailable | Both keys must be set in local `.env`; restart after editing |
| OpenAI request failed | Key validity, model access, project quota, and selected reasoning effort |
| Incomplete model output | Reduce ticker/headline count, or deliberately adjust the output limit |
| Missing quote/news | Ticker validity, provider coverage, selected date window, and provider plan |
| Graph/protocol tests skipped | Install the complete dependencies before treating the build as verified |

## Primary references

- [LangGraph overview](https://docs.langchain.com/oss/python/langgraph/overview)
- [A2A Python streaming tutorial](https://a2a-protocol.org/latest/tutorials/python/7-streaming-and-multiturn/)
- [Official A2A LangGraph sample](https://github.com/a2aproject/a2a-samples/tree/main/samples/python/agents/langgraph)
- [OpenAI GPT-5 nano model and pricing](https://developers.openai.com/api/docs/models/gpt-5-nano)
- [OpenAI structured outputs](https://developers.openai.com/api/docs/guides/structured-outputs)
- [Finnhub API documentation](https://finnhub.io/docs/api)
- [Deploy A2A servers in AgentCore Runtime](https://docs.aws.amazon.com/bedrock-agentcore/latest/devguide/runtime-a2a.html)
