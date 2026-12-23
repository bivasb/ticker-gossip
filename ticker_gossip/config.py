"""Environment configuration. Secrets never travel in A2A messages."""

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent


@dataclass(frozen=True)
class Settings:
    openai_key: str = ""
    finnhub_key: str = ""
    model: str = "gpt-5-nano"
    reasoning_effort: str = "minimal"
    max_output_tokens: int = 2400
    news_url: str = "http://127.0.0.1:9001/"
    watchlist_url: str = "http://127.0.0.1:9000/"

    @classmethod
    def load(cls):
        load_dotenv(ROOT / ".env", override=False)
        return cls(
            openai_key=os.getenv("OPENAI_API_KEY", ""),
            finnhub_key=os.getenv("FINNHUB_API_KEY", ""),
            model=os.getenv("OPENAI_MODEL", "gpt-5-nano"),
            reasoning_effort=os.getenv("OPENAI_REASONING_EFFORT", "minimal"),
            max_output_tokens=int(os.getenv("MAX_OUTPUT_TOKENS", "2400")),
            news_url=os.getenv("NEWS_AGENT_URL", "http://127.0.0.1:9001/"),
            watchlist_url=os.getenv("WATCHLIST_AGENT_URL", "http://127.0.0.1:9000/"),
        )

    def require_live(self):
        if not self.openai_key or not self.finnhub_key:
            raise ValueError("Live mode needs OPENAI_API_KEY and FINNHUB_API_KEY in local .env.")
