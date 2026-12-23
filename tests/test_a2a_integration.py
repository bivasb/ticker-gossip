"""Real SDK + graph + ASGI integration, with no external network or API keys."""

import httpx
import pytest

pytest.importorskip("a2a", reason="Install project dependencies for protocol tests")
pytest.importorskip("langgraph", reason="Install project dependencies for graph tests")

from ticker_gossip.a2a_client import collect_task
from ticker_gossip.config import Settings
from ticker_gossip.schemas import BriefRequest, BriefResult
from ticker_gossip.server import create_app


async def test_two_services_discovery_streaming_and_artifacts(monkeypatch):
    settings = Settings(news_url="http://news/", watchlist_url="http://watchlist/")
    news = create_app("news", settings)
    watchlist = create_app("watchlist", settings)
    transports = {
        "news": httpx.ASGITransport(app=news),
        "watchlist": httpx.ASGITransport(app=watchlist),
    }
    class Router(httpx.AsyncBaseTransport):
        async def handle_async_request(self, request):
            return await transports[request.url.host].handle_async_request(request)
    original = httpx.AsyncClient
    monkeypatch.setattr(httpx, "AsyncClient", lambda **kw: original(transport=Router(), **kw))
    events = []
    result = await collect_task(settings.watchlist_url,
                                BriefRequest(tickers=["NVDA", "AMD", "MSFT"]).model_dump(),
                                events.append)
    brief = BriefResult.model_validate(result)
    assert brief.mode == "demo" and len(brief.quotes) == 3 and len(brief.news) == 6
    assert sum(u.model_calls for u in brief.usage) == 0
    assert events[0]["kind"] == "discovery"
    assert any(e.get("kind") == "artifact-update" for e in events)
    assert events[-1]["status"]["state"] == "completed"
    assert any("News Analyst" in str(e) for e in events)


async def test_invalid_request_returns_protocol_error(monkeypatch):
    settings = Settings(watchlist_url="http://watchlist/")
    app = create_app("watchlist", settings)
    original = httpx.AsyncClient
    monkeypatch.setattr(httpx, "AsyncClient", lambda **kw: original(
        transport=httpx.ASGITransport(app=app), **kw
    ))
    with pytest.raises(ValueError, match="A2A request failed"):
        await collect_task(settings.watchlist_url, {"tickers": []})
