"""Fictional, explicitly labeled fixtures for a completely offline demo."""

from datetime import UTC, datetime

from .schemas import NewsItem, Quote

DEMO = {
    "NVDA": (140.00, 1.20, [
        ("Fictional NVIDIA product announcement", "A fictional accelerator launch is announced."),
        ("Fictional NVIDIA analyst upgrade", "An imaginary analyst raises a rating."),
        ("Fictional NVIDIA earnings update", "An invented report describes higher earnings."),
    ]),
    "AMD": (120.00, -0.80, [
        ("Fictional AMD earnings miss", "An invented earnings report falls below expectations."),
        ("Fictional AMD product preview", "An imaginary product preview provides few details."),
        ("Fictional AMD industry mention", "A fictional industry roundup mentions the company."),
    ]),
    "MSFT": (420.00, 0.30, [
        ("Fictional Microsoft regulatory review", "An imaginary regulator begins a review."),
        ("Fictional Microsoft cloud product", "A fictional cloud service is introduced."),
        ("Fictional Microsoft legal update", "An invented lawsuit has an uncertain outcome."),
    ]),
}


def demo_quote(ticker: str) -> Quote:
    if ticker not in DEMO:
        raise ValueError(f"{ticker}: demo fixtures support NVDA, AMD, and MSFT only.")
    price, change, _ = DEMO[ticker]
    return Quote(ticker=ticker, price=price, change_pct=change,
                 as_of=datetime.now(UTC), source="Fictional demo quote")


def demo_news(ticker: str, limit: int) -> list[NewsItem]:
    demo_quote(ticker)  # Reject unsupported symbols instead of manufacturing evidence.
    return [
        NewsItem(id=f"demo-{ticker}-{i}", ticker=ticker, headline=headline,
                 summary=summary, source="Fictional demo news", url="",
                 published_at=datetime.now(UTC))
        for i, (headline, summary) in enumerate(DEMO[ticker][2][:limit])
    ]
