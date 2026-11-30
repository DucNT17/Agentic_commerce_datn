"""Deterministic weighted scoring for shopping products.

The LLM only scores individual criteria (structured output).  The final score
is computed in Python with fixed weights, so the ranking is reproducible and
can be unit tested.  Validation ensures the LLM returns exactly one score per
input product and that indices are a faithful permutation of ``range(n)``.
"""

import copy
import hashlib
import json
import os
import threading
import time
from typing import Any, Dict, List, Literal

from loguru import logger
from pydantic import BaseModel, Field

# ---------------------------------------------------------------------------
# Weights (sum = 1.0)
# ---------------------------------------------------------------------------

LAPTOP_WEIGHTS: Dict[str, float] = {
    "performance": 0.25,
    "ram": 0.15,
    "storage": 0.10,
    "display": 0.15,
    "battery": 0.15,
    "value": 0.12,
    "build": 0.08,
}

PHONE_WEIGHTS: Dict[str, float] = {
    "performance": 0.25,
    "camera": 0.20,
    "battery": 0.20,
    "display": 0.15,
    "ram_storage": 0.10,
    "value": 0.10,
}

CATEGORY_PHONE_KEYWORDS = [
    "điện thoại",
    "dien thoai",
    "phone",
    "smartphone",
    "mobile",
    "cell phone",
]

CATEGORY_LAPTOP_KEYWORDS = [
    "laptop",
    "notebook",
    "macbook",
    "máy tính",
    "may tinh",
    "computer",
]

SCORING_CACHE_TTL = int(os.getenv("SCORING_CACHE_TTL_SECONDS", "600"))
SCORING_MAX_PRODUCTS = int(os.getenv("SCORING_MAX_PRODUCTS", "15"))

_CACHE: dict[str, tuple[float, List[Dict[str, Any]]]] = {}
_CACHE_LOCK = threading.Lock()


class ScoringError(RuntimeError):
    """Raised when the LLM scoring output cannot be trusted."""


# ---------------------------------------------------------------------------
# Structured output models
# ---------------------------------------------------------------------------


class LaptopCriteriaScore(BaseModel):
    """Điểm số từng tiêu chí cho LAPTOP (0-10 mỗi tiêu chí)."""

    product_index: int = Field(
        ge=0,
        description="Vị trí sản phẩm trong danh sách đầu vào, bắt đầu từ 0.",
    )
    product_name: str = Field(description="Tên sản phẩm (để đối chiếu, không dùng làm khóa).")

    performance_score: float = Field(ge=0, le=10)
    ram_score: float = Field(ge=0, le=10)
    storage_score: float = Field(ge=0, le=10)
    display_score: float = Field(ge=0, le=10)
    battery_score: float = Field(ge=0, le=10)
    value_score: float = Field(ge=0, le=10)
    build_score: float = Field(ge=0, le=10)


class PhoneCriteriaScore(BaseModel):
    """Điểm số từng tiêu chí cho ĐIỆN THOẠI (0-10 mỗi tiêu chí)."""

    product_index: int = Field(
        ge=0,
        description="Vị trí sản phẩm trong danh sách đầu vào, bắt đầu từ 0.",
    )
    product_name: str = Field(description="Tên sản phẩm (để đối chiếu, không dùng làm khóa).")

    performance_score: float = Field(ge=0, le=10)
    camera_score: float = Field(ge=0, le=10)
    battery_score: float = Field(ge=0, le=10)
    display_score: float = Field(ge=0, le=10)
    ram_storage_score: float = Field(ge=0, le=10)
    value_score: float = Field(ge=0, le=10)


class LaptopScoringResult(BaseModel):
    scores: List[LaptopCriteriaScore]


class PhoneScoringResult(BaseModel):
    scores: List[PhoneCriteriaScore]


# ---------------------------------------------------------------------------
# Pure helpers
# ---------------------------------------------------------------------------


def _as_dict(product: Any) -> Dict[str, Any]:
    if isinstance(product, dict):
        return product
    if hasattr(product, "model_dump"):
        return product.model_dump()
    return dict(getattr(product, "__dict__", {}))


def product_name(product: Any) -> str:
    if isinstance(product, dict):
        return str(product.get("name", ""))
    return str(getattr(product, "name", "") or "")


def detect_category(products: List[Any]) -> Literal["laptop", "phone"]:
    """Classify by majority vote over every product's category text."""
    phone_votes = 0
    laptop_votes = 0

    for product in products:
        category = str(_as_dict(product).get("category") or "").lower()
        if any(keyword in category for keyword in CATEGORY_PHONE_KEYWORDS):
            phone_votes += 1
        elif any(keyword in category for keyword in CATEGORY_LAPTOP_KEYWORDS):
            laptop_votes += 1

    if phone_votes > laptop_votes:
        return "phone"
    return "laptop"


def compute_weighted_total(score: Dict[str, Any], category: Literal["laptop", "phone"]) -> float:
    weights = LAPTOP_WEIGHTS if category == "laptop" else PHONE_WEIGHTS
    return round(
        sum(float(score[f"{criterion}_score"]) * weight for criterion, weight in weights.items()),
        1,
    )


def validate_scores(scores: List[Any], expected_count: int) -> None:
    if len(scores) != expected_count:
        raise ScoringError(
            f"LLM returned {len(scores)} scores for {expected_count} products"
        )

    indices = sorted(int(score.product_index) for score in scores)
    if indices != list(range(expected_count)):
        raise ScoringError(f"Invalid product indices from LLM: {indices}")


def format_scores_for_prompt(
    scored_list: List[Dict[str, Any]],
    category: Literal["laptop", "phone"],
    products: List[Any] | None = None,
) -> str:
    """Render the pre-computed score table for the report prompt."""
    if not scored_list:
        return (
            "### 📊 BẢNG ĐIỂM SỐ\n\n"
            "*Hệ thống không chấm được điểm cho lần tìm kiếm này. "
            "Hãy viết báo cáo dựa trên thông số sản phẩm và KHÔNG bịa điểm số.*\n"
        )

    lines = ["### 📊 BẢNG ĐIỂM SỐ ĐÃ TÍNH (Python Weighted Scoring)\n"]
    lines.append("*Điểm tổng do hệ thống tính với trọng số cố định — KHÔNG tự thay đổi*\n")

    if category == "laptop":
        lines.append(
            "| Hạng | Tên SP | Hiệu năng (25%) | RAM (15%) | Lưu trữ (10%) | "
            "Màn hình (15%) | Pin (15%) | Giá trị (12%) | Thiết kế (8%) | **TỔNG** |"
        )
        lines.append(
            "|------|--------|-----------------|-----------|----------------|"
            "---------------|-----------|---------------|----------------|----------|"
        )
        criteria = [
            "performance_score",
            "ram_score",
            "storage_score",
            "display_score",
            "battery_score",
            "value_score",
            "build_score",
        ]
    else:
        lines.append(
            "| Hạng | Tên SP | Chipset (25%) | Camera (20%) | Pin (20%) | "
            "Màn hình (15%) | RAM/Storage (10%) | Giá trị (10%) | **TỔNG** |"
        )
        lines.append(
            "|------|--------|---------------|-------------|-----------|"
            "---------------|-------------------|--------------|----------|"
        )
        criteria = [
            "performance_score",
            "camera_score",
            "battery_score",
            "display_score",
            "ram_storage_score",
            "value_score",
        ]

    for rank, score in enumerate(scored_list, 1):
        name = str(score.get("product_name") or "")
        cells = " ".join(f"| {score.get(key, 0)}/10 " for key in criteria)
        lines.append(
            f"| #{rank} | {name} {cells}| **{score['weighted_total']}/10** |"
        )

    lines.append(
        "\n*Trọng số phản ánh mức ưu tiên của nhóm tiêu chí; "
        "người dùng có thể yêu cầu điều chỉnh.*"
    )
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# LLM scoring
# ---------------------------------------------------------------------------


def _cache_key(products: List[Any], category: str) -> str:
    payload = {
        "category": category,
        "products": [
            {
                "name": product_name(product),
                "price": str(_as_dict(product).get("price_vnd", "")),
                "specs": _as_dict(product).get("specifications", {}),
            }
            for product in products
        ],
    }
    raw = json.dumps(payload, sort_keys=True, ensure_ascii=False, default=str)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _get_cached(key: str) -> List[Dict[str, Any]] | None:
    if SCORING_CACHE_TTL <= 0:
        return None
    with _CACHE_LOCK:
        entry = _CACHE.get(key)
        if not entry:
            return None
        created_at, value = entry
        if time.monotonic() - created_at > SCORING_CACHE_TTL:
            _CACHE.pop(key, None)
            return None
        return copy.deepcopy(value)


def _set_cached(key: str, value: List[Dict[str, Any]]) -> None:
    if SCORING_CACHE_TTL <= 0:
        return
    with _CACHE_LOCK:
        if len(_CACHE) > 500:
            _CACHE.clear()
        _CACHE[key] = (time.monotonic(), copy.deepcopy(value))


def _criteria_guide(category: Literal["laptop", "phone"]) -> str:
    if category == "laptop":
        return """
- performance_score (0-10): CPU — thế hệ chip, số nhân, TDP
- ram_score (0-10): RAM — dung lượng và loại
- storage_score (0-10): loại ổ (NVMe PCIe 4 > PCIe 3 > SATA) và dung lượng
- display_score (0-10): panel (OLED > IPS), độ phân giải, refresh rate, kích thước
- battery_score (0-10): dung lượng Wh, công suất sạc
- value_score (0-10): giá trị tương đối trong nhóm này
- build_score (0-10): chất liệu, trọng lượng, độ bền
"""
    return """
- performance_score (0-10): chipset — dòng chip, hiệu năng
- camera_score (0-10): số ống kính, độ phân giải, OIS, zoom
- battery_score (0-10): dung lượng mAh, tốc độ sạc, sạc không dây
- display_score (0-10): panel, refresh rate, độ phân giải
- ram_storage_score (0-10): RAM + bộ nhớ trong, khe thẻ nhớ
- value_score (0-10): giá trị tương đối trong nhóm này
"""


def score_products_with_llm(
    products: List[Any],
    category: Literal["laptop", "phone"],
) -> List[Dict[str, Any]]:
    """Score products, returning a deterministically sorted score list.

    Raises:
        ScoringError: if the model output is incomplete or malformed.
    """
    if not products:
        return []

    # Import lazily so pure helpers stay usable without an API key.
    from app.config import llm

    scored_products = products[:SCORING_MAX_PRODUCTS]
    if len(products) > SCORING_MAX_PRODUCTS:
        logger.warning(
            "Scoring only the first {} of {} products to bound latency/cost",
            SCORING_MAX_PRODUCTS,
            len(products),
        )

    cache_key = _cache_key(scored_products, category)
    cached = _get_cached(cache_key)
    if cached is not None:
        logger.info("Scoring cache hit ({} products)", len(cached))
        return cached

    serialized = json.dumps(
        [_as_dict(product) for product in scored_products],
        ensure_ascii=False,
        default=str,
    )
    output_model = LaptopScoringResult if category == "laptop" else PhoneScoringResult
    structured_llm = llm.with_structured_output(output_model)
    expected = len(scored_products)

    last_error: Exception | None = None
    result = None
    valid = False
    for attempt in range(1, 3):
        prompt = f"""Bạn là chuyên gia đánh giá sản phẩm công nghệ. Chấm điểm khách quan từng sản phẩm.

{_criteria_guide(category)}

**QUY TẮC:**
- Mỗi tiêu chí từ 0-10 (float, 1 chữ số thập phân).
- Chấm dựa trên thông số cụ thể, không dựa vào thương hiệu.
- value_score so sánh tương đối trong nhóm.
- Trả về ĐÚNG {expected} phần tử, mỗi phần tử có `product_index` từ 0 đến {expected - 1},
  không trùng lặp và không bỏ sót.

Dữ liệu sản phẩm (index 0..{expected - 1}):
{serialized}
"""
        try:
            result = structured_llm.invoke(prompt)
            validate_scores(result.scores, expected)
            valid = True
            break
        except Exception as exc:  # noqa: BLE001 - retry any model/validation error
            last_error = exc
            logger.warning("Scoring attempt {}/2 failed: {}", attempt, exc)

    if not valid or result is None:
        raise ScoringError(f"Could not obtain valid scores: {last_error}")

    scored_list: List[Dict[str, Any]] = []
    for score_obj in result.scores:
        score = score_obj.model_dump()
        index = int(score["product_index"])
        if not 0 <= index < expected:
            raise ScoringError(f"Score index out of range: {index}")
        score["product_name"] = product_name(scored_products[index])
        score["weighted_total"] = compute_weighted_total(score, category)
        scored_list.append(score)

    scored_list.sort(key=lambda item: item["weighted_total"], reverse=True)
    _set_cached(cache_key, scored_list)
    return scored_list


def clear_scoring_cache() -> None:
    """Clear the cache (used by tests)."""
    with _CACHE_LOCK:
        _CACHE.clear()
