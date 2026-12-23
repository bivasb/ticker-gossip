import pytest

pytest.importorskip("langgraph", reason="Install project dependencies for graph tests")
pytest.importorskip("a2a", reason="Install project dependencies for A2A imports")

from ticker_gossip.config import Settings
from ticker_gossip.fixtures import demo_news
from ticker_gossip.graphs import build_news_graph, validate_labels
from ticker_gossip.llm import demo_labels
from ticker_gossip.schemas import BriefRequest, LabelBatch, NewsResult


def test_classifier_cannot_drop_duplicate_or_invent_ids():
    items = demo_news("AMD", 2)
    labels = demo_labels(items)
    validate_labels(items, labels)
    for invalid in [LabelBatch(labels=labels.labels[:1]),
                    LabelBatch(labels=[labels.labels[0], labels.labels[0]])]:
        with pytest.raises(ValueError, match="exactly one"):
            validate_labels(items, invalid)


async def test_demo_news_graph_publishes_valid_evidence():
    graph = build_news_graph(Settings())
    request = BriefRequest(tickers=["NVDA", "AMD"])
    state = await graph.ainvoke({"request": request.model_dump()})
    result = NewsResult.model_validate(state["result"])
    assert len(result.news) == 4
    assert result.usage.model_calls == 0
    assert not result.warnings
