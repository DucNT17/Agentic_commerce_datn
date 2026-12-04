"""Unit tests for Phase 3 commerce features (offline, no DB/network required)."""

import uuid
from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from app.api.chat import build_commerce_ui_payload
from app.api.commerce import _assert_watchlist_owner
from app.agents.planner_agent import planner_node
from app.graph.workflow import is_fast_greeting
from app.helpers.product_helpers import serialize_products_compact
from app.models.commerce import summarize_price_trend
from app.scripts.ingest_lazada import parse_lazada_row
from app.services.spec_normalizer import (
    infer_brand_from_name,
    normalize_specifications,
    sanitize_image_url,
)


def test_spec_normalizer_unifies_tiki_ebay_and_title_specs():
    tiki_specs = normalize_specifications(
        {"Dung lượng RAM": "16GB", "Ổ cứng": "512GB SSD", "Chip đồ họa": "RTX 4060"},
        product_name="Laptop Gaming Asus TUF 15.6 inch",
    )
    assert tiki_specs["ram"] == "16GB"
    assert tiki_specs["storage"] == "512GB SSD"
    assert tiki_specs["gpu"] == "RTX 4060"
    assert tiki_specs["display"] == "15.6 inch"

    ebay_specs = normalize_specifications(
        {"Processor": "Apple M3", "Screen Size": "13.6 in", "RAM Size": "8 GB"},
        product_name="MacBook Air M3",
    )
    assert ebay_specs["cpu"] == "Apple M3"
    assert ebay_specs["ram"] == "8 GB"
    assert ebay_specs["display"] == "13.6 in"

    lazada_specs = normalize_specifications(
        {},
        product_name="Galaxy S23 Ultra 7.5 inch 12GB/256GB 8000mAh",
    )
    assert lazada_specs["ram"] == "12GB"
    assert lazada_specs["storage"] == "256GB"
    assert lazada_specs["battery"] == "8000mAh"
    assert lazada_specs["display"] == "7.5 inch"


def test_brand_inference_and_image_sanitization_for_lazada():
    assert infer_brand_from_name("Điện thoại Xia0.mi Redmi 13X 8GB/128GB") == "Xiaomi"
    assert infer_brand_from_name("điện thoại SS.A10s 2sim") == "Samsung"
    assert infer_brand_from_name("[Chính hãng] Điện thoại Opp0 FFIND N3 FLIP") == "Oppo"
    assert sanitize_image_url("data:image/png;base64,iVBORw0KGgo...") is None
    assert sanitize_image_url("https://cdn.example.com/p.jpg") == "https://cdn.example.com/p.jpg"

    parsed = parse_lazada_row(
        {
            "id": "3285394290",
            "name": "Điện thoại Xia0.mi Redmi 13X - 8GB/128GB",
            "price": "577500.0",
            "url": "https://www.lazada.vn/products/pdp-i3285394290.html",
            "image_url": "data:image/png;base64,AAAA",
            "category": "Điện thoại Smartphone",
            "brand": "",
            "specifications": "{}",
            "is_available": "True",
        }
    )
    assert parsed["source"] == "lazada"
    assert parsed["brand"] == "Xiaomi"
    assert parsed["image_url"] is None
    assert parsed["specifications"]["ram"] == "8GB"
    assert parsed["specifications"]["storage"] == "128GB"


def test_summarize_price_trend_verdicts():
    low = summarize_price_trend([20_000_000, 19_500_000, 17_500_000])
    assert "Đáy lịch sử" in low["verdict"]
    assert low["min_price"] == 17_500_000

    high = summarize_price_trend([15_000_000, 15_200_000, 18_000_000])
    assert "cao hơn" in high["verdict"]

    stable = summarize_price_trend([15_000_000, 15_100_000, 15_050_000])
    assert "ổn định" in stable["verdict"]


def test_watchlist_owner_guard():
    owner = uuid.uuid4()
    other = uuid.uuid4()
    item = SimpleNamespace(user_id=owner)

    _assert_watchlist_owner(item, SimpleNamespace(id=owner))
    with pytest.raises(HTTPException) as exc:
        _assert_watchlist_owner(item, SimpleNamespace(id=other))
    assert exc.value.status_code == 403


def test_build_commerce_ui_payload_orders_by_score():
    state = {
        "product_list": [
            {
                "name": "Phone A",
                "brand": "BrandA",
                "source": "tiki",
                "price_vnd": 12_000_000,
                "url": "https://tiki.vn/a",
            },
            {
                "name": "Phone B",
                "brand": "BrandB",
                "source": "ebay",
                "price_vnd": 14_000_000,
                "url": "https://ebay.com/b",
            },
        ],
        "scored_products": [
            {
                "product_index": 1,
                "product_name": "Phone B",
                "performance_score": 9.2,
                "camera_score": 8.8,
                "weighted_total": 9.0,
            },
            {
                "product_index": 0,
                "product_name": "Phone A",
                "performance_score": 7.5,
                "camera_score": 7.0,
                "weighted_total": 7.3,
            },
        ],
        "scoring_profile_label": "Ưu tiên Camera / Chụp ảnh",
        "grounding_report": {"grounding_score": 0.96},
        "relaxation_notes": [],
    }
    payload = build_commerce_ui_payload(state)
    assert payload is not None
    assert payload["profileLabel"] == "Ưu tiên Camera / Chụp ảnh"
    assert payload["groundingScore"] == 0.96
    assert payload["products"][0]["name"] == "Phone B"
    assert payload["products"][0]["rank"] == 1
    assert payload["products"][0]["weightedTotal"] == 9.0
    assert payload["products"][0]["criteriaScores"]["camera"] == 8.8


def test_latency_optimizations_fast_greeting_planner_bypass_and_compact_json():
    assert is_fast_greeting("Xin chào!") is True
    assert is_fast_greeting("Hello") is True
    assert is_fast_greeting("Tìm điện thoại dưới 15 triệu") is False

    # When Manager already produced plan in a single call, planner_node reuses it with 0 LLM calls
    precomputed = {"category": "Điện thoại Smartphone", "scoring_profile": "gaming"}
    out = planner_node({"plan": precomputed, "messages": [], "user_request": ""})
    assert out["plan"] == precomputed

    compact_str = serialize_products_compact(
        [
            {
                "name": "Phone X",
                "price_vnd": 15_000_000,
                "url": "https://tiki.vn/x",
                "description": "A" * 2000,
                "specifications": {"ram": "12GB", "battery": "5000mAh", "unused_long": "B" * 500},
            }
        ]
    )
    assert "AAA" not in compact_str
    assert "12GB" in compact_str
    assert "5000mAh" in compact_str
