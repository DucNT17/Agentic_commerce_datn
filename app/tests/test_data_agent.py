"""Unit tests for data-agent merge helpers (no network/database)."""

from app.agents.data_agent import dedupe_products


def test_dedupe_prefers_first_occurrence():
    products = [
        {"source": "tiki", "source_id": "1", "name": "A"},
        {"source": "tiki", "source_id": "1", "name": "A duplicate"},
        {"source": "tiki", "source_id": "2", "name": "B"},
    ]
    result = dedupe_products(products)
    assert [item["name"] for item in result] == ["A", "B"]


def test_dedupe_falls_back_to_url_then_name():
    products = [
        {"source": "ebay", "url": "https://example.com/1", "name": "X"},
        {"source": "ebay", "url": "https://example.com/1", "name": "X again"},
        {"source": "ebay", "name": "Same Name"},
        {"source": "ebay", "name": "Same Name"},
    ]
    result = dedupe_products(products)
    assert len(result) == 2
