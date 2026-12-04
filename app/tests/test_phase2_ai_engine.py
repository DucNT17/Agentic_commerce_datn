"""Unit tests for Phase 2 AI Engine upgrades (offline, no external API/DB required)."""

import pytest

from app.agents.critic_agent import critic_node, evaluate_report_grounding
from app.agents.data_agent import relax_search_target
from app.apo.benchmark import format_benchmark_markdown, summarize_evaluations
from app.apo.reward_function import compute_report_reward_detailed
from app.services.embedding_service import (
    build_product_embedding_text,
    lexical_keyword_rerank,
    reciprocal_rank_fusion,
)
from app.services.scoring_service import (
    SCORING_PROFILES,
    compute_weighted_total,
    detect_category,
    format_scores_for_prompt,
    rerank_scored_products,
    resolve_weights,
)


# ---------------------------------------------------------------------------
# 1. Dynamic Intent-Aware Scoring & Tablet Support
# ---------------------------------------------------------------------------


def test_detect_category_distinguishes_tablet_from_laptop():
    products = [
        {"name": "iPad Air M2", "category": "Máy tính bảng"},
        {"name": "Samsung Galaxy Tab S9", "category": "Máy tính bảng"},
    ]
    assert detect_category(products) == "tablet"


def test_all_scoring_profiles_sum_to_one():
    for category, profiles in SCORING_PROFILES.items():
        for profile_name, weights in profiles.items():
            assert round(sum(weights.values()), 4) == 1.0, f"{category}/{profile_name} != 1.0"


def test_resolve_weights_infers_profile_and_normalizes_custom_weights():
    weights, label = resolve_weights(
        category="phone",
        general_keywords=["chụp ảnh đẹp"],
    )
    assert "Camera" in label
    assert weights["camera"] > weights["performance"]
    assert round(sum(weights.values()), 4) == 1.0

    custom, custom_label = resolve_weights(
        category="laptop",
        custom_weights={"battery": 0.4, "value": 0.3},
    )
    assert "tùy chỉnh" in custom_label.lower()
    assert custom["battery"] == pytest.approx(0.4, abs=1e-3)
    assert custom["value"] == pytest.approx(0.3, abs=1e-3)
    assert round(sum(custom.values()), 4) == 1.0


def test_rerank_scored_products_changes_order_deterministically():
    scored = [
        {
            "product_name": "Gaming Beast",
            "performance_score": 9.8,
            "ram_score": 9.0,
            "storage_score": 8.0,
            "display_score": 9.0,
            "battery_score": 4.0,
            "value_score": 6.5,
            "build_score": 7.0,
        },
        {
            "product_name": "Battery Ultrabook",
            "performance_score": 6.8,
            "ram_score": 8.0,
            "storage_score": 8.0,
            "display_score": 8.0,
            "battery_score": 9.8,
            "value_score": 8.5,
            "build_score": 9.0,
        },
    ]

    gaming_weights, _ = resolve_weights("laptop", profile="gaming")
    battery_weights, _ = resolve_weights("laptop", profile="battery_first")

    gaming_rank = rerank_scored_products(scored, "laptop", gaming_weights)
    battery_rank = rerank_scored_products(scored, "laptop", battery_weights)

    assert gaming_rank[0]["product_name"] == "Gaming Beast"
    assert battery_rank[0]["product_name"] == "Battery Ultrabook"


def test_tablet_score_table_renders_dynamic_percentages():
    weights, label = resolve_weights("tablet", profile="battery_first")
    sample = {
        "product_name": "iPad Air M2",
        "performance_score": 9.0,
        "display_score": 8.5,
        "battery_score": 8.0,
        "ram_storage_score": 7.5,
        "portability_score": 9.0,
        "value_score": 7.8,
    }
    sample["weighted_total"] = compute_weighted_total(sample, "tablet", weights)
    table = format_scores_for_prompt([sample], "tablet", weights=weights, profile_label=label)
    assert "Pin (35%)" in table
    assert "iPad Air M2" in table
    assert label in table


# ---------------------------------------------------------------------------
# 2. Hybrid Search (RRF + Vietnamese Lexical Booster)
# ---------------------------------------------------------------------------


def test_reciprocal_rank_fusion_rewards_consensus():
    sql_list = [
        {"url": "https://shop.test/a", "name": "A"},
        {"url": "https://shop.test/b", "name": "B"},
        {"url": "https://shop.test/c", "name": "C"},
    ]
    vec_list = [
        {"url": "https://shop.test/b", "name": "B"},
        {"url": "https://shop.test/d", "name": "D"},
        {"url": "https://shop.test/a", "name": "A"},
    ]
    fused = reciprocal_rank_fusion([sql_list, vec_list], key_fn=lambda x: x["url"], k=60)
    assert fused[0]["name"] == "B"
    assert len(fused) == 4


def test_lexical_keyword_rerank_boosts_vietnamese_intents():
    products = [
        {"name": "Basic Laptop 15", "specifications": {"gpu": "Integrated", "screen": "60Hz"}},
        {"name": "Asus ROG Strix G16", "specifications": {"gpu": "RTX 4060", "screen": "165Hz"}},
    ]
    reranked = lexical_keyword_rerank(products, ["gaming"])
    assert reranked[0]["name"] == "Asus ROG Strix G16"
    assert "RTX 4060" in build_product_embedding_text(reranked[0])


# ---------------------------------------------------------------------------
# 3. Query Relaxation Self-Correction
# ---------------------------------------------------------------------------


def test_relax_search_target_stages():
    target = {
        "category": "Laptop Gaming",
        "min_price": 10_000_000,
        "max_price": 20_000_000,
        "brand": "Asus",
        "name_keywords": [],
        "spec_keywords": ["RTX 4070"],
    }
    stage1, note1 = relax_search_target(target, stage=1)
    assert stage1["spec_keywords"] == []
    assert stage1["min_price"] == 8_500_000
    assert stage1["max_price"] == 23_000_000
    assert note1 is not None

    stage2, note2 = relax_search_target(target, stage=2)
    assert stage2["category"] == "Laptop"
    assert stage2["brand"] is None
    assert note2 is not None


# ---------------------------------------------------------------------------
# 4. Grounding / Factuality Critic & APO Benchmark
# ---------------------------------------------------------------------------


def test_critic_detects_hallucinated_urls_and_score_mismatches():
    products = [
        {"name": "iPhone 15 Pro", "url": "https://tiki.vn/iphone-15-pro"},
        {"name": "Galaxy S24 Ultra", "url": "https://tiki.vn/galaxy-s24-ultra"},
    ]
    scored = [
        {"product_name": "iPhone 15 Pro", "weighted_total": 8.6},
        {"product_name": "Galaxy S24 Ultra", "weighted_total": 8.4},
    ]

    clean_report = (
        "#### 1. 🏆 KHUYẾN NGHỊ HÀNG ĐẦU\n"
        "- [iPhone 15 Pro](https://tiki.vn/iphone-15-pro) đạt **8.6/10**\n"
        "- [Galaxy S24 Ultra](https://tiki.vn/galaxy-s24-ultra) đạt **8.4/10**\n"
    )
    clean_audit = evaluate_report_grounding(clean_report, products, scored)
    assert clean_audit["grounding_score"] == 1.0
    assert clean_audit["issues"] == []

    bad_report = (
        "#### 1. 🏆 KHUYẾN NGHỊ HÀNG ĐẦU\n"
        "- [iPhone 15 Pro](https://fake-store.invalid/hallucinated) đạt **9.9/10**\n"
    )
    bad_audit = evaluate_report_grounding(bad_report, products, scored)
    assert len(bad_audit["invalid_urls"]) == 1
    assert 9.9 in bad_audit["score_mismatches"]
    assert bad_audit["grounding_score"] < clean_audit["grounding_score"]

    # Critic LangGraph node populates state['critique'] and state['grounding_report']
    node_out = critic_node(
        {
            "final_report": bad_report,
            "product_list": products,
            "scored_products": scored,
            "messages": [],
        }
    )
    assert node_out["critique"] is not None
    assert node_out["grounding_report"]["invalid_urls"] == [
        "https://fake-store.invalid/hallucinated"
    ]


def test_apo_detailed_reward_and_benchmark_summary():
    task = {
        "user_request": "Tìm điện thoại chụp ảnh đẹp",
        "product_list": [
            {"name": "iPhone 15 Pro Max 256GB", "url": "https://tiki.vn/p/1"},
        ],
        "scored_products": [
            {"product_name": "iPhone 15 Pro Max 256GB", "weighted_total": 8.9},
        ],
    }
    good_report = (
        "### 🏆 KHUYẾN NGHỊ\n"
        "1. [iPhone 15 Pro Max 256GB](https://tiki.vn/p/1) - **8.9/10** - giá 29.990.000đ\n\n"
        "### 📊 BẢNG SO SÁNH\n"
        "| STT | Tên | Giá |\n|---|---|---|\n| 1 | iPhone 15 Pro Max 256GB | 29.990.000đ |\n\n"
        "✅ Ưu điểm: Camera sắc nét.\n❌ Nhược điểm: Giá cao.\n"
        "💡 HƯỚNG DẪN: Nếu ưu tiên camera hãy chọn mẫu này.\n"
        "❓ CÂU HỎI: Bạn muốn so sánh thêm pin không?"
    )
    hallucinated_report = good_report.replace("https://tiki.vn/p/1", "https://fake.example/x").replace("8.9/10", "9.7/10")

    good_eval = compute_report_reward_detailed(good_report, task, use_llm_judge=False)
    bad_eval = compute_report_reward_detailed(hallucinated_report, task, use_llm_judge=False)

    assert good_eval["total"] > bad_eval["total"]
    assert bad_eval["grounding"] < good_eval["grounding"]

    base_summary = summarize_evaluations([bad_eval])
    opt_summary = summarize_evaluations([good_eval])
    md = format_benchmark_markdown("report_generation", base_summary, opt_summary)
    assert "Grounding / Factuality" in md
    assert "Invalid URL Rate" in md
