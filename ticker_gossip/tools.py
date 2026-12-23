"""Two bounded API tools. Successful responses are cached for five minutes."""

from datetime import UTC, datetime, timedelta
from time import monotonic
from urllib.parse import urlparse

import httpx

from .config import Settings
from .fixtures import demo_news, demo_quote
from .schemas import BriefRequest, NewsItem, Quote


class MarketTools:
    def __init__(self, settings: Settings):
        self.settings = settings
        self.cache: dict[tuple, tuple[float, object]] = {}

    async def _get(self, endpoint: str, params: dict):
        key = (endpoint, tuple(sorted(params.items())))
        cached = self.cache.get(key)
        if cached and monotonic() - cached[0] < 300:
            return cached[1]
        try:
            async with httpx.AsyncClient(timeout=15, trust_env=False) as client:
                response = await client.get(
                    f"https://finnhub.io/api/v1/{endpoint}", params=params,
                    headers={"X-Finnhub-Token": self.settings.finnhub_key},
                )
            response.raise_for_status()
            value = response.json()
        except httpx.HTTPStatusError as exc:
            raise ValueError(f"Market-data API returned HTTP {exc.response.status_code}.") from None
        except (httpx.HTTPError, ValueError):
            raise ValueError("Market-data request failed or returned invalid JSON.") from None
        if isinstance(value, dict) and value.get("error"):
            raise ValueError("Market-data provider could not fulfill this request.")
        # A small bounded cache avoids unbounded growth in the teaching server.
        if len(self.cache) >= 100:
            self.cache.pop(next(iter(self.cache)))
        self.cache[key] = (monotonic(), value)
        return value

    async def quote(self, ticker: str, request: BriefRequest) -> Quote:
        if request.mode == "demo":
            return demo_quote(ticker)
        self.settings.require_live()
        data = await self._get("quote", {"symbol": ticker})
        if not isinstance(data, dict) or not data.get("c") or not data.get("t"):
            raise ValueError(f"{ticker}: no usable quote returned.")
        if data.get("dp") is None:
            raise ValueError(f"{ticker}: quote is missing its percentage change.")
        return Quote(ticker=ticker, price=data["c"], change_pct=data["dp"],
                     as_of=datetime.fromtimestamp(data["t"], UTC), source="Finnhub")

    async def company_news(self, ticker: str, request: BriefRequest) -> list[NewsItem]:
        if request.mode == "demo":
            return demo_news(ticker, request.headlines_per_ticker)
        self.settings.require_live()
        today = datetime.now(UTC).date()
        rows = await self._get("company-news", {
            "symbol": ticker, "from": (today - timedelta(days=request.days)).isoformat(),
            "to": today.isoformat(),
        })
        if not isinstance(rows, list):
            raise ValueError(f"{ticker}: invalid news response.")
        cutoff = datetime.now(UTC) - timedelta(days=request.days)
        valid = []
        seen = set()
        for row in sorted(rows, key=lambda r: r.get("datetime", 0), reverse=True):
            url = row.get("url", "")
            if not row.get("headline") or not row.get("id") or not row.get("datetime"):
                continue
            parsed = urlparse(url)
            if parsed.scheme not in ("http", "https") or not parsed.netloc or url in seen:
                continue
            published = datetime.fromtimestamp(row["datetime"], UTC)
            if published < cutoff or published > datetime.now(UTC):
                continue
            seen.add(url)
            valid.append(NewsItem(
                id=f"{ticker}-{row['id']}", ticker=ticker, headline=row["headline"][:200],
                summary=(row.get("summary") or "")[:350], source=row.get("source") or "Unknown",
                url=url, published_at=published,
            ))
            if len(valid) == request.headlines_per_ticker:
                break
        return valid
