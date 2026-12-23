from datetime import UTC, datetime, timedelta

import httpx
import pytest
from pydantic import ValidationError

from ticker_gossip.config import Settings
from ticker_gossip.schemas import BriefRequest
from ticker_gossip.tools import MarketTools


def test_tickers_are_normalized_and_deduplicated():
    assert BriefRequest(tickers=[" nvda ", "NVDA", "brk.b"]).tickers == ["NVDA", "BRK.B"]


@pytest.mark.parametrize("payload", [
    {"tickers": []}, {"tickers": ["MSFT"] * 6}, {"tickers": ["../secret"]},
    {"tickers": ["MSFT"], "mode": "automatic"},
    {"tickers": ["MSFT"], "days": 365},
    {"tickers": ["MSFT"], "headlines_per_ticker": 100},
    {"tickers": ["MSFT"], "secret": "not allowed"},
])
def test_request_bounds(payload):
    with pytest.raises(ValidationError):
        BriefRequest.model_validate(payload)


async def test_demo_never_contacts_network(monkeypatch):
    def forbidden(*args, **kwargs):
        pytest.fail("Demo attempted network access")
    monkeypatch.setattr(httpx, "AsyncClient", forbidden)
    tools = MarketTools(Settings())
    request = BriefRequest(tickers=["NVDA"])
    quote = await tools.quote("NVDA", request)
    news = await tools.company_news("NVDA", request)
    assert quote.source.startswith("Fictional")
    assert len(news) == 2
    assert all("Fictional" in item.headline and not item.url for item in news)
    with pytest.raises(ValueError, match="support"):
        await tools.quote("UNKNOWN", request)


async def test_live_requires_both_keys():
    with pytest.raises(ValueError, match="OPENAI_API_KEY"):
        await MarketTools(Settings()).quote("NVDA", BriefRequest(tickers=["NVDA"], mode="live"))


async def test_news_filters_old_and_unsafe_sources(monkeypatch):
    now = datetime.now(UTC)
    rows = [
        {"id": 1, "datetime": int(now.timestamp()), "headline": "Fresh",
         "url": "https://example.com/a"},
        {"id": 2, "datetime": int(now.timestamp()), "headline": "Duplicate",
         "url": "https://example.com/a"},
        {"id": 3, "datetime": int(now.timestamp()), "headline": "Unsafe",
         "url": "javascript:alert(1)"},
        {"id": 4, "datetime": int((now - timedelta(days=20)).timestamp()), "headline": "Old",
         "url": "https://example.com/old"},
    ]
    tools = MarketTools(Settings(openai_key="test", finnhub_key="test"))
    async def fake_get(*args):
        return rows
    monkeypatch.setattr(tools, "_get", fake_get)
    news = await tools.company_news("NVDA", BriefRequest(tickers=["NVDA"], mode="live"))
    assert len(news) == 1
    assert news[0].id == "NVDA-1"
    assert news[0].summary == ""


async def test_successful_api_calls_are_cached_and_key_is_in_header(monkeypatch):
    calls = []
    def handle(request):
        calls.append(request)
        assert request.headers["X-Finnhub-Token"] == "test-key"
        assert "token" not in request.url.params
        return httpx.Response(200, json={"c": 100, "dp": 1.2, "t": 1700000000})
    original = httpx.AsyncClient
    monkeypatch.setattr(httpx, "AsyncClient", lambda **kw: original(
        transport=httpx.MockTransport(handle), **kw
    ))
    tools = MarketTools(Settings(openai_key="test", finnhub_key="test-key"))
    request = BriefRequest(tickers=["NVDA"], mode="live")
    await tools.quote("NVDA", request)
    await tools.quote("NVDA", request)
    assert len(calls) == 1


async def test_provider_error_does_not_expose_key(monkeypatch):
    def handle(request):
        return httpx.Response(401, json={"error": "unauthorized"})
    original = httpx.AsyncClient
    monkeypatch.setattr(httpx, "AsyncClient", lambda **kw: original(
        transport=httpx.MockTransport(handle), **kw
    ))
    tools = MarketTools(Settings(openai_key="test", finnhub_key="private-value"))
    with pytest.raises(ValueError) as exc:
        await tools.quote("NVDA", BriefRequest(tickers=["NVDA"], mode="live"))
    assert "401" in str(exc.value)
    assert "private-value" not in str(exc.value)
