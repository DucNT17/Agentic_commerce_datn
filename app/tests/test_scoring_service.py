"""Unit tests for the deterministic scoring helpers (no LLM calls)."""

import pytest

from app.services.scoring_service import (
    ScoringError,
    compute_weighted_total,
    detect_category,
    format_scores_for_prompt,
    validate_scores,
)


class _Score:
    def __init__(self, index: int) -> None:
        self.product_index = index


def test_detect_category_uses_majority_vote():
    products = [
        {"name": "iPhone 15", "category": "Điện thoại Smartphone"},
        {"name": "Galaxy S24", "category": "cell phone"},
        {"name": "Dell XPS", "category": "Laptop"},
    ]
    assert detect_category(products) == "phone"


def test_detect_category_defaults_to_laptop():
    assert detect_category([]) == "laptop"
    assert detect_category([{"name": "MacBook", "category": "Laptop"}]) == "laptop"


def test_compute_weighted_total_laptop_is_sum_of_weighted_scores():
    scores = {
        "performance_score": 10,
        "ram_score": 10,
        "storage_score": 10,
        "display_score": 10,
        "battery_score": 10,
        "value_score": 10,
        "build_score": 10,
    }
    assert compute_weighted_total(scores, "laptop") == 10.0


def test_compute_weighted_total_phone_ignores_laptop_only_fields():
    scores = {
        "performance_score": 8,
        "camera_score": 8,
        "battery_score": 8,
        "display_score": 8,
        "ram_storage_score": 8,
        "value_score": 8,
    }
    assert compute_weighted_total(scores, "phone") == 8.0


def test_validate_scores_rejects_wrong_count():
    with pytest.raises(ScoringError):
        validate_scores([_Score(0)], expected_count=2)


def test_validate_scores_rejects_duplicate_indices():
    with pytest.raises(ScoringError):
        validate_scores([_Score(0), _Score(0)], expected_count=2)


def test_validate_scores_accepts_permutation():
    validate_scores([_Score(1), _Score(0)], expected_count=2)


def test_format_scores_without_data_never_invents_points():
    table = format_scores_for_prompt([], "laptop")
    assert "không chấm được điểm" in table
    assert "KHÔNG bịa điểm" in table


def test_format_scores_uses_python_total():
    table = format_scores_for_prompt(
        [
            {
                "product_name": "Laptop A",
                "performance_score": 9,
                "ram_score": 8,
                "storage_score": 7,
                "display_score": 8,
                "battery_score": 6,
                "value_score": 9,
                "build_score": 7,
                "weighted_total": 8.1,
            }
        ],
        "laptop",
    )
    assert "Laptop A" in table
    assert "8.1/10" in table
    assert "#1" in table
