"""Streamlit front end. All agent work crosses the A2A endpoint."""

import asyncio
import json
from datetime import UTC

import streamlit as st

from ticker_gossip.a2a_client import artifact_data, status_text, stream_task
from ticker_gossip.config import Settings
from ticker_gossip.schemas import BriefRequest, BriefResult

st.set_page_config(page_title="Ticker Gossip", page_icon="◈", layout="wide")
settings = Settings.load()

st.caption("MARKETS / NEWS / TWO AGENTS")
st.title("Ticker Gossip")
st.write("Your watchlist, with the news put in context.")

with st.sidebar:
    st.subheader("Build a briefing")
    with st.form("brief_request"):
        symbols = st.text_input("US tickers", "NVDA, AMD, MSFT", help="Up to five comma-separated symbols")
        mode_label = st.radio("Data mode", ["Demo · zero API cost", "Live · Finnhub + OpenAI"])
        days = st.slider("News lookback (days)", 1, 7, 3)
        limit = st.select_slider("Headlines per ticker", options=[1, 2, 3], value=2)
        submitted = st.form_submit_button("Build my brief", type="primary", use_container_width=True)
    st.divider()
    st.caption(f"Live model: {settings.model}")
    st.caption("At most two model requests per brief. Data calls are cached for five minutes. "
               "Changing controls does not run agents until you submit.")
    if not settings.openai_key or not settings.finnhub_key:
        st.info("Demo is ready. For live mode, add both API keys to your local .env and restart.")
    st.caption("Local teaching app · news sentiment describes the supplied headlines.")


async def run(request, status_box):
    events, result, complete = [], None, False
    async for event in stream_task(settings.watchlist_url, request.model_dump()):
        events.append(event)
        text = status_text(event)
        if text:
            status_box.write(text)
        value = artifact_data(event)
        if value is not None:
            result = value
        state = event.get("status", {}).get("state")
        if state == "failed":
            raise ValueError(text)
        if state in {"canceled", "rejected", "input-required"}:
            raise ValueError(f"Agent task ended in {state}.")
        complete = complete or state == "completed"
    if not complete or result is None:
        raise ValueError("The agent did not produce a completed briefing artifact.")
    return BriefResult.model_validate(result), events


if submitted:
    # Remove an old result before starting so a failed run cannot look successful.
    st.session_state.pop("brief", None)
    st.session_state.pop("events", None)
    try:
        request = BriefRequest(
            tickers=[t.strip() for t in symbols.split(",") if t.strip()],
            mode="demo" if mode_label.startswith("Demo") else "live",
            days=days, headlines_per_ticker=limit,
        )
        if request.mode == "live":
            settings.require_live()
        with st.status("Agents are preparing your brief…", expanded=True) as progress:
            brief, events = asyncio.run(run(request, progress))
            progress.update(label="Brief ready", state="complete", expanded=False)
        st.session_state["brief"] = brief.model_dump(mode="json")
        st.session_state["events"] = events
    except Exception as exc:
        # SDK transport errors can include request details. Do not render raw exceptions.
        message = str(exc)[:500] if isinstance(exc, ValueError) else (
            "Cannot reach the agents. Start the app using python run_local.py and check its terminal."
        )
        st.error(message)

if "brief" in st.session_state:
    brief = BriefResult.model_validate(st.session_state["brief"])
    if brief.mode == "demo":
        st.warning("FICTIONAL DEMO: all prices, headlines, and labels below are invented. No APIs were called.")
    st.subheader(brief.brief.headline)
    st.write(brief.brief.summary)
    st.caption("Generated " + brief.generated_at.astimezone(UTC).strftime("%Y-%m-%d %H:%M UTC"))
    if brief.quotes:
        columns = st.columns(len(brief.quotes))
        for column, quote in zip(columns, brief.quotes, strict=True):
            column.metric(quote.ticker, f"${quote.price:,.2f}", f"{quote.change_pct:+.2f}%")
            column.caption(quote.as_of.strftime("%b %d, %H:%M UTC") + " · " + quote.source)
    st.divider()
    news_tab, agent_tab, json_tab = st.tabs(["The news", "Behind the brief", "JSON artifact"])
    with news_tab:
        if not brief.news:
            st.info("No usable company news was returned for this window.")
        for row in brief.news:
            with st.container(border=True):
                st.caption(f"{row.item.ticker}  /  {row.label.catalyst.replace('_', ' ').upper()}"
                           f"  /  {row.label.sentiment.upper()}")
                st.markdown("**" + row.item.headline.replace("*", "") + "**")
                st.write(row.label.reason)
                st.caption(row.item.source + " · " + row.item.published_at.strftime("%b %d, %H:%M UTC"))
                if row.item.url:
                    st.link_button("Read source", row.item.url)
        for warning in brief.warnings:
            st.warning(warning)
    with agent_tab:
        st.write("**Watchlist** fetches quotes, delegates to **News Analyst** over A2A, "
                 "then writes the brief. Each service runs its own LangGraph.")
        st.dataframe([u.model_dump() for u in brief.usage], hide_index=True,
                     use_container_width=True)
        if brief.mode == "live" and all(u.model == "gpt-5-nano" for u in brief.usage):
            input_tokens = sum(u.input_tokens for u in brief.usage)
            output_tokens = sum(u.output_tokens for u in brief.usage)
            estimate = (input_tokens * 0.05 + output_tokens * 0.40) / 1_000_000
            st.caption(f"Estimated model cost: ${estimate:.6f}. Uncached standard token rates "
                       "($0.05 input / $0.40 output per million), checked Dec 23, 2026. "
                       "Excludes data-provider and cloud charges; verify your actual API bill.")
        with st.expander("A2A event trace", expanded=True):
            for event in st.session_state["events"]:
                text = status_text(event)
                if text:
                    st.write(text)
            st.caption("The outer protocol events include taskId/contextId. News Analyst progress "
                       "is forwarded as Watchlist status messages.")
            st.json(st.session_state["events"], expanded=False)
    with json_tab:
        st.json(st.session_state["brief"], expanded=False)
        st.download_button("Download briefing JSON", json.dumps(st.session_state["brief"], indent=2),
                           "ticker-gossip-brief.json", "application/json")
else:
    st.info("Start with the free demo. Your briefing and the agent handoff will appear here.")
    left, right = st.columns(2)
    with left:
        st.subheader("01 / Market context")
        st.write("Quotes and news timestamps sit together, with source links for each live headline.")
    with right:
        st.subheader("02 / See the collaboration")
        st.write("Watch discovery, delegation, task updates, and the final JSON artifact as they happen.")
