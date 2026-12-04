"""Unit tests for data-agent merge, multi-target comparison, and eBay query helpers."""

from app.agents.data_agent import (
    _interleave_buckets,
    build_ebay_queries,
    build_search_targets,
    dedupe_products,
)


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


def test_build_search_targets_expands_comparison_targets():
    plan = {
        "category": "Điện thoại Smartphone",
        "min_price": 10_000_000,
        "max_price": 30_000_000,
        "brand": None,
        "name_keywords": [],
        "spec_keywords": [],
        "comparison_targets": [
            {"brand": "Apple", "name_keywords": ["iPhone 15"], "spec_keywords": []},
            {"brand": "Samsung", "name_keywords": ["Galaxy S24"], "spec_keywords": []},
        ],
    }

    targets = build_search_targets(plan)
    assert len(targets) == 2
    assert targets[0]["brand"] == "Apple"
    assert targets[0]["name_keywords"] == ["iPhone 15"]
    assert targets[0]["category"] == "Điện thoại Smartphone"
    assert targets[0]["max_price"] == 30_000_000
    assert targets[1]["brand"] == "Samsung"
    assert targets[1]["name_keywords"] == ["Galaxy S24"]


def test_build_search_targets_falls_back_to_single_plan():
    plan = {
        "category": "Laptop Gaming",
        "min_price": None,
        "max_price": 25_000_000,
        "brand": "Asus",
        "name_keywords": ["ROG"],
        "spec_keywords": ["RTX 4060"],
        "comparison_targets": [],
    }
    targets = build_search_targets(plan)
    assert len(targets) == 1
    assert targets[0]["brand"] == "Asus"
    assert targets[0]["name_keywords"] == ["ROG"]


def test_build_ebay_queries_maps_vietnamese_categories():
    assert build_ebay_queries({"category": "Laptop Truyền Thống"}) == ["Laptop"]
    assert build_ebay_queries({"category": "Laptop Gaming", "spec_keywords": ["RTX 4060"]}) == [
        "RTX 4060 Gaming Laptop"
    ]
    assert build_ebay_queries({"category": "Macbook"}) == ["MacBook"]
    assert build_ebay_queries({"brand": "Apple", "name_keywords": ["iPhone 15", "Pro Max"]}) == [
        "Apple iPhone 15 Pro Max"
    ]


def test_interleave_buckets_merges_fairly():
    buckets = [
        [{"name": "iPhone 15 A"}, {"name": "iPhone 15 B"}],
        [{"name": "Galaxy S24 A"}, {"name": "Galaxy S24 B"}],
    ]
    merged = _interleave_buckets(buckets)
    assert [p["name"] for p in merged] == [
        "iPhone 15 A",
        "Galaxy S24 A",
        "iPhone 15 B",
        "Galaxy S24 B",
    ]
