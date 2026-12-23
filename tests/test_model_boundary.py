from types import SimpleNamespace

import pytest

from ticker_gossip import llm
from ticker_gossip.config import Settings
from ticker_gossip.fixtures import demo_news
from ticker_gossip.schemas import BriefText


def test_demo_classification_and_summary_are_explicit():
    items = demo_news("AMD", 2)
    labels = llm.demo_labels(items)
    assert labels.labels[0].catalyst == "earnings"
    assert labels.labels[0].sentiment == "negative"
    assert "fictional" in llm.demo_brief(["AMD"]).headline


async def test_model_call_has_cost_controls_and_validates_completion(monkeypatch):
    captured = {}
    output = SimpleNamespace(
        status="completed", output_parsed=BriefText(headline="News", summary="A short brief"),
        usage=SimpleNamespace(input_tokens=100, output_tokens=50),
    )
    class FakeClient:
        def __init__(self, **kwargs):
            captured["client"] = kwargs
            self.responses = self
        async def __aenter__(self):
            return self
        async def __aexit__(self, *args):
            return False
        async def parse(self, **kwargs):
            captured["request"] = kwargs
            return output
    monkeypatch.setattr(llm, "AsyncOpenAI", FakeClient)
    settings = Settings(openai_key="test", finnhub_key="test")
    result, usage = await llm.structured_call(settings, BriefText, "Summarize", {}, "Watchlist")
    assert result.summary == "A short brief"
    assert usage.model_calls == 1 and usage.output_tokens == 50
    assert captured["client"]["max_retries"] == 0
    assert captured["request"]["model"] == "gpt-5-nano"
    assert captured["request"]["max_output_tokens"] == 2400
    assert captured["request"]["store"] is False
    assert captured["request"]["reasoning"] == {"effort": "minimal"}
    output.status = "incomplete"
    output.output_parsed = None
    with pytest.raises(ValueError, match="incomplete"):
        await llm.structured_call(settings, BriefText, "Summarize", {}, "Watchlist")
