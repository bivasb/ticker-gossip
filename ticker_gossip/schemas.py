"""Shared contracts. The model labels evidence; it cannot invent source URLs."""

import re
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

Mode = Literal["demo", "live"]
Catalyst = Literal["earnings", "analyst_action", "product", "regulation", "legal", "other"]
Sentiment = Literal["positive", "negative", "neutral", "unclear"]


class Contract(BaseModel):
    model_config = ConfigDict(extra="forbid")


class BriefRequest(Contract):
    tickers: list[str] = Field(min_length=1, max_length=5)
    mode: Mode = "demo"
    days: int = Field(default=3, ge=1, le=7)
    headlines_per_ticker: int = Field(default=2, ge=1, le=3)

    @field_validator("tickers")
    @classmethod
    def valid_tickers(cls, values):
        cleaned = list(dict.fromkeys(t.strip().upper() for t in values))
        if any(not re.fullmatch(r"[A-Z][A-Z0-9.-]{0,9}", t) for t in cleaned):
            raise ValueError("Use US ticker symbols such as NVDA, AMD, MSFT, or BRK.B.")
        return cleaned


class Quote(Contract):
    ticker: str
    price: float
    change_pct: float
    as_of: datetime
    source: str


class NewsItem(Contract):
    id: str
    ticker: str
    headline: str
    summary: str
    source: str
    url: str
    published_at: datetime


class Label(Contract):
    id: str
    catalyst: Catalyst
    sentiment: Sentiment
    reason: str


class LabelBatch(Contract):
    labels: list[Label]


class LabeledNews(Contract):
    item: NewsItem
    label: Label


class Usage(Contract):
    agent: str
    model: str
    input_tokens: int = 0
    output_tokens: int = 0
    model_calls: int = 0


class NewsResult(Contract):
    news: list[LabeledNews]
    warnings: list[str]
    usage: Usage


class BriefText(Contract):
    headline: str
    summary: str


class BriefResult(Contract):
    mode: Mode
    generated_at: datetime
    tickers: list[str]
    quotes: list[Quote]
    news: list[LabeledNews]
    brief: BriefText
    warnings: list[str]
    usage: list[Usage]
