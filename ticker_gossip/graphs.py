"""Explicit LangGraph workflows. Each service owns its own state and model call."""

import asyncio
from datetime import UTC, datetime
from typing import TypedDict

from langgraph.config import get_stream_writer
from langgraph.graph import END, START, StateGraph

from .a2a_client import collect_task, status_text
from .config import Settings
from .llm import demo_brief, demo_labels, structured_call
from .schemas import (
    BriefRequest,
    BriefResult,
    BriefText,
    LabelBatch,
    LabeledNews,
    NewsResult,
    Usage,
)
from .tools import MarketTools


class State(TypedDict, total=False):
    request: dict
    quotes: list
    items: list
    warnings: list[str]
    labels: dict
    remote: dict
    usage: dict
    result: dict


async def gather_tools(tickers, operation):
    results = await asyncio.gather(*(operation(t) for t in tickers), return_exceptions=True)
    values, warnings = [], []
    for ticker, result in zip(tickers, results, strict=True):
        if isinstance(result, Exception):
            # All provider exceptions are reduced to safe, credential-free messages.
            warnings.append(f"{ticker}: data unavailable ({type(result).__name__}).")
        else:
            values.append(result)
    return values, warnings


def validate_labels(items, batch: LabelBatch):
    ids = [label.id for label in batch.labels]
    expected = {item.id for item in items}
    if len(ids) != len(set(ids)) or set(ids) != expected:
        raise ValueError("Classifier must return exactly one label for every source news ID.")
    if any(len(label.reason) > 350 for label in batch.labels):
        raise ValueError("Classifier exceeded the explanation length limit.")


def build_news_graph(settings: Settings):
    tools = MarketTools(settings)

    async def fetch_news(state):
        request = BriefRequest.model_validate(state["request"])
        if request.mode == "live":
            settings.require_live()
        batches, warnings = await gather_tools(
            request.tickers, lambda t: tools.company_news(t, request)
        )
        items = [item for batch in batches for item in batch]
        found = {item.ticker for item in items}
        for ticker in request.tickers:
            if ticker not in found:
                warnings.append(f"{ticker}: no usable news in the selected window.")
        return {"items": items, "warnings": warnings}

    async def classify(state):
        request = BriefRequest.model_validate(state["request"])
        items = state["items"]
        usage = Usage(agent="News Analyst", model="demo", model_calls=0)
        if request.mode == "demo" or not items:
            batch = demo_labels(items)
        else:
            batch, usage = await structured_call(
                settings, LabelBatch,
                "Classify EVERY news item exactly once using its unchanged id. "
                "Return catalyst, sentiment, and a reason of at most 25 words for each. "
                "Evaluate only the headline and summary; do not infer full article contents.",
                {"news": [item.model_dump(mode="json", exclude={"url"}) for item in items]},
                "News Analyst",
            )
        validate_labels(items, batch)
        return {"labels": batch.model_dump(), "usage": usage.model_dump()}

    async def publish(state):
        labels = {label.id: label for label in LabelBatch.model_validate(state["labels"]).labels}
        result = NewsResult(
            news=[LabeledNews(item=item, label=labels[item.id]) for item in state["items"]],
            warnings=state["warnings"], usage=Usage.model_validate(state["usage"]),
        )
        return {"result": result.model_dump(mode="json")}

    builder = StateGraph(State)
    builder.add_node("fetch_company_news", fetch_news)
    builder.add_node("classify_news", classify)
    builder.add_node("publish_news_artifact", publish)
    builder.add_edge(START, "fetch_company_news")
    builder.add_edge("fetch_company_news", "classify_news")
    builder.add_edge("classify_news", "publish_news_artifact")
    builder.add_edge("publish_news_artifact", END)
    return builder.compile()


def build_watchlist_graph(settings: Settings):
    tools = MarketTools(settings)

    async def fetch_quotes(state):
        request = BriefRequest.model_validate(state["request"])
        if request.mode == "live":
            settings.require_live()
        quotes, warnings = await gather_tools(request.tickers, lambda t: tools.quote(t, request))
        return {"quotes": quotes, "warnings": warnings}

    async def delegate(state):
        writer = get_stream_writer()

        def on_event(event):
            description = status_text(event)
            if description:
                writer({"agent": "News Analyst", "message": description})

        data = await collect_task(settings.news_url, state["request"], on_event)
        remote = NewsResult.model_validate(data)
        return {"remote": remote.model_dump(mode="json")}

    async def compose(state):
        request = BriefRequest.model_validate(state["request"])
        remote = NewsResult.model_validate(state["remote"])
        usage = Usage(agent="Watchlist", model="demo", model_calls=0)
        if request.mode == "demo":
            brief = demo_brief(request.tickers)
        elif not state["quotes"] and not remote.news:
            brief = BriefText(headline="No usable evidence",
                              summary="The data provider returned no usable quotes or news.")
        else:
            brief, usage = await structured_call(
                settings, BriefText,
                "Write a headline under 12 words and a summary under 100 words. "
                "Describe available quotes and the news mix. State missing evidence. "
                "News and prices may have different timestamps; never infer causality.",
                {"quotes": [q.model_dump(mode="json") for q in state["quotes"]],
                 "news": [{"ticker": row.item.ticker, "headline": row.item.headline,
                           "catalyst": row.label.catalyst, "sentiment": row.label.sentiment}
                          for row in remote.news],
                 "warnings": state["warnings"] + remote.warnings},
                "Watchlist",
            )
        if len(brief.summary) > 1400 or len(brief.headline) > 200:
            raise ValueError("Summary exceeded the brief length limit.")
        result = BriefResult(
            mode=request.mode, generated_at=datetime.now(UTC), tickers=request.tickers,
            quotes=state["quotes"], news=remote.news, brief=brief,
            warnings=state["warnings"] + remote.warnings, usage=[remote.usage, usage],
        )
        return {"result": result.model_dump(mode="json")}

    builder = StateGraph(State)
    builder.add_node("fetch_quotes", fetch_quotes)
    builder.add_node("delegate_over_a2a", delegate)
    builder.add_node("compose_brief", compose)
    builder.add_edge(START, "fetch_quotes")
    builder.add_edge("fetch_quotes", "delegate_over_a2a")
    builder.add_edge("delegate_over_a2a", "compose_brief")
    builder.add_edge("compose_brief", END)
    return builder.compile()
