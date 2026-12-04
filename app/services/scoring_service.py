"""Deterministic & intent-aware weighted scoring for shopping products.

The LLM only scores individual criteria (structured output). The final weighted
total is computed deterministically in Python using either a category's default
weights, an intent-aware scoring profile (e.g. gaming, camera_first,
office_portable, battery_first, budget_value), or user-specified custom weights
normalized to sum to 1.0.
"""

import copy
import hashlib
import json
import os
import threading
import time
from typing import Any, Dict, List, Literal, Optional, Tuple

from loguru import logger
from pydantic import BaseModel, Field

CategoryType = Literal["laptop", "phone", "tablet"]
ScoringProfileType = Literal[
    "balanced",
    "gaming",
    "office_portable",
    "camera_first",
    "battery_first",
    "budget_value",
]

# ---------------------------------------------------------------------------
# Default weights per category (sum = 1.0)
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

TABLET_WEIGHTS: Dict[str, float] = {
    "performance": 0.20,
    "display": 0.25,
    "battery": 0.20,
    "ram_storage": 0.15,
    "portability": 0.10,
    "value": 0.10,
}

DEFAULT_WEIGHTS_BY_CATEGORY: Dict[CategoryType, Dict[str, float]] = {
    "laptop": LAPTOP_WEIGHTS,
    "phone": PHONE_WEIGHTS,
    "tablet": TABLET_WEIGHTS,
}

# Intent-aware scoring profiles (each sums to 1.0)
SCORING_PROFILES: Dict[CategoryType, Dict[str, Dict[str, float]]] = {
    "laptop": {
        "balanced": LAPTOP_WEIGHTS,
        "gaming": {
            "performance": 0.36,
            "ram": 0.16,
            "storage": 0.10,
            "display": 0.18,
            "battery": 0.05,
            "value": 0.10,
            "build": 0.05,
        },
        "office_portable": {
            "performance": 0.18,
            "ram": 0.14,
            "storage": 0.10,
            "display": 0.15,
            "battery": 0.22,
            "value": 0.09,
            "build": 0.12,
        },
        "battery_first": {
            "performance": 0.16,
            "ram": 0.12,
            "storage": 0.08,
            "display": 0.14,
            "battery": 0.32,
            "value": 0.10,
            "build": 0.08,
        },
        "budget_value": {
            "performance": 0.20,
            "ram": 0.14,
            "storage": 0.08,
            "display": 0.12,
            "battery": 0.12,
            "value": 0.28,
            "build": 0.06,
        },
    },
    "phone": {
        "balanced": PHONE_WEIGHTS,
        "gaming": {
            "performance": 0.36,
            "camera": 0.08,
            "battery": 0.22,
            "display": 0.18,
            "ram_storage": 0.10,
            "value": 0.06,
        },
        "camera_first": {
            "performance": 0.16,
            "camera": 0.36,
            "battery": 0.16,
            "display": 0.14,
            "ram_storage": 0.10,
            "value": 0.08,
        },
        "battery_first": {
            "performance": 0.16,
            "camera": 0.14,
            "battery": 0.36,
            "display": 0.14,
            "ram_storage": 0.08,
            "value": 0.12,
        },
        "budget_value": {
            "performance": 0.20,
            "camera": 0.14,
            "battery": 0.18,
            "display": 0.12,
            "ram_storage": 0.08,
            "value": 0.28,
        },
    },
    "tablet": {
        "balanced": TABLET_WEIGHTS,
        "gaming": {
            "performance": 0.34,
            "display": 0.24,
            "battery": 0.18,
            "ram_storage": 0.12,
            "portability": 0.05,
            "value": 0.07,
        },
        "office_portable": {
            "performance": 0.20,
            "display": 0.20,
            "battery": 0.22,
            "ram_storage": 0.14,
            "portability": 0.16,
            "value": 0.08,
        },
        "battery_first": {
            "performance": 0.15,
            "display": 0.20,
            "battery": 0.35,
            "ram_storage": 0.10,
            "portability": 0.10,
            "value": 0.10,
        },
        "budget_value": {
            "performance": 0.16,
            "display": 0.20,
            "battery": 0.18,
            "ram_storage": 0.12,
            "portability": 0.06,
            "value": 0.28,
        },
    },
}

PROFILE_DISPLAY_LABELS: Dict[str, str] = {
    "balanced": "Cân bằng",
    "gaming": "Ưu tiên Gaming / Hiệu năng cao",
    "office_portable": "Văn phòng & Mỏng nhẹ",
    "camera_first": "Ưu tiên Camera / Chụp ảnh",
    "battery_first": "Ưu tiên Thời lượng Pin",
    "budget_value": "Ưu tiên Hiệu năng/Giá (Value)",
    "custom": "Trọng số tùy chỉnh theo yêu cầu",
}

CATEGORY_TABLET_KEYWORDS = [
    "máy tính bảng",
    "may tinh bang",
    "tablet",
    "ipad",
]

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
SCORING_MAX_PRODUCTS = int(os.getenv("SCORING_MAX_PRODUCTS", "8"))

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


class TabletCriteriaScore(BaseModel):
    """Điểm số từng tiêu chí cho MÁY TÍNH BẢNG (0-10 mỗi tiêu chí)."""

    product_index: int = Field(
        ge=0,
        description="Vị trí sản phẩm trong danh sách đầu vào, bắt đầu từ 0.",
    )
    product_name: str = Field(description="Tên sản phẩm (để đối chiếu, không dùng làm khóa).")

    performance_score: float = Field(ge=0, le=10)
    display_score: float = Field(ge=0, le=10)
    battery_score: float = Field(ge=0, le=10)
    ram_storage_score: float = Field(ge=0, le=10)
    portability_score: float = Field(ge=0, le=10)
    value_score: float = Field(ge=0, le=10)


class LaptopScoringResult(BaseModel):
    scores: List[LaptopCriteriaScore]


class PhoneScoringResult(BaseModel):
    scores: List[PhoneCriteriaScore]


class TabletScoringResult(BaseModel):
    scores: List[TabletCriteriaScore]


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


def detect_category(products: List[Any]) -> CategoryType:
    """Classify by majority vote over every product's category text.

    Tablet keywords are checked before laptop keywords so 'Máy tính bảng' is
    never misclassified as 'máy tính' (laptop).
    """
    tablet_votes = 0
    phone_votes = 0
    laptop_votes = 0

    for product in products:
        category = str(_as_dict(product).get("category") or "").lower()
        name = product_name(product).lower()
        combined = f"{category} {name}"
        if any(keyword in category for keyword in CATEGORY_TABLET_KEYWORDS) or "ipad" in combined:
            tablet_votes += 1
        elif any(keyword in category for keyword in CATEGORY_PHONE_KEYWORDS):
            phone_votes += 1
        elif any(keyword in category for keyword in CATEGORY_LAPTOP_KEYWORDS):
            laptop_votes += 1

    if tablet_votes > phone_votes and tablet_votes >= laptop_votes and tablet_votes > 0:
        return "tablet"
    if phone_votes > laptop_votes:
        return "phone"
    return "laptop"


def infer_scoring_profile(
    general_keywords: Optional[List[str]] = None,
    user_request: str = "",
) -> ScoringProfileType:
    """Infer a scoring profile from user intent/general keywords."""
    text = " ".join(general_keywords or []) + " " + (user_request or "")
    text_lower = text.lower()

    if any(kw in text_lower for kw in ("gaming", "chơi game", "đồ họa", "render", "rtx", "fps")):
        return "gaming"
    if any(kw in text_lower for kw in ("chụp ảnh", "camera", "quay phim", "chụp đêm", "selfie")):
        return "camera_first"
    if any(kw in text_lower for kw in ("pin trâu", "pin tốt", "pin lâu", "pin khỏe", "thời lượng pin")):
        return "battery_first"
    if any(kw in text_lower for kw in ("văn phòng", "mỏng nhẹ", "di động", "sinh viên", "học tập", "mang đi")):
        return "office_portable"
    if any(kw in text_lower for kw in ("giá rẻ", "tiết kiệm", "ngon bổ rẻ", "đáng tiền", "p/p")):
        return "budget_value"
    return "balanced"


def normalize_weights(
    weights: Dict[str, float],
    valid_keys: List[str],
) -> Dict[str, float]:
    """Deterministically normalize weights over valid_keys so they sum to 1.0."""
    filtered = {k: max(0.0, float(weights.get(k, 0.0))) for k in valid_keys}
    total = sum(filtered.values())
    if total <= 0:
        equal = round(1.0 / len(valid_keys), 4)
        normalized = {k: equal for k in valid_keys}
    else:
        normalized = {k: round(v / total, 4) for k, v in filtered.items()}

    # Absorb any floating-point rounding drift into the dominant criterion
    drift = round(1.0 - sum(normalized.values()), 4)
    if drift != 0:
        top_key = max(normalized, key=lambda k: normalized[k])
        normalized[top_key] = round(normalized[top_key] + drift, 4)
    return normalized


def resolve_weights(
    category: CategoryType,
    profile: Optional[str] = None,
    custom_weights: Optional[Dict[str, float]] = None,
    general_keywords: Optional[List[str]] = None,
    user_request: str = "",
) -> Tuple[Dict[str, float], str]:
    """Resolve active weights and a human-readable Vietnamese profile label."""
    category_profiles = SCORING_PROFILES[category]
    valid_keys = list(DEFAULT_WEIGHTS_BY_CATEGORY[category].keys())

    chosen_profile = profile if profile in category_profiles else None
    if not chosen_profile:
        inferred = infer_scoring_profile(general_keywords, user_request)
        chosen_profile = inferred if inferred in category_profiles else "balanced"

    base = dict(category_profiles[chosen_profile])

    if custom_weights:
        overrides = {
            k: float(v)
            for k, v in custom_weights.items()
            if k in valid_keys and isinstance(v, (int, float)) and v > 0
        }
        if overrides:
            # If user specifies partial weights summing < 1.0, scale remaining keys proportionally
            override_sum = sum(overrides.values())
            if override_sum < 1.0 and len(overrides) < len(valid_keys):
                remaining_keys = [k for k in valid_keys if k not in overrides]
                remaining_base_sum = sum(base[k] for k in remaining_keys)
                remaining_budget = 1.0 - override_sum
                merged = dict(overrides)
                for k in remaining_keys:
                    share = (base[k] / remaining_base_sum) if remaining_base_sum > 0 else (1.0 / len(remaining_keys))
                    merged[k] = remaining_budget * share
            else:
                merged = {k: overrides.get(k, base[k]) for k in valid_keys}
            return normalize_weights(merged, valid_keys), PROFILE_DISPLAY_LABELS["custom"]

    return normalize_weights(base, valid_keys), PROFILE_DISPLAY_LABELS.get(chosen_profile, chosen_profile)


def compute_weighted_total(
    score: Dict[str, Any],
    category: CategoryType,
    weights: Optional[Dict[str, float]] = None,
) -> float:
    active_weights = weights or DEFAULT_WEIGHTS_BY_CATEGORY[category]
    return round(
        sum(float(score[f"{criterion}_score"]) * weight for criterion, weight in active_weights.items()),
        1,
    )


def rerank_scored_products(
    scored_list: List[Dict[str, Any]],
    category: CategoryType,
    weights: Dict[str, float],
) -> List[Dict[str, Any]]:
    """Recompute weighted_total and re-sort in pure Python without calling the LLM."""
    reranked: List[Dict[str, Any]] = []
    for item in scored_list:
        updated = copy.deepcopy(item)
        updated["weighted_total"] = compute_weighted_total(updated, category, weights)
        reranked.append(updated)
    reranked.sort(key=lambda entry: entry["weighted_total"], reverse=True)
    return reranked


def validate_scores(scores: List[Any], expected_count: int) -> None:
    if len(scores) != expected_count:
        raise ScoringError(
            f"LLM returned {len(scores)} scores for {expected_count} products"
        )

    indices = sorted(int(score.product_index) for score in scores)
    if indices != list(range(expected_count)):
        raise ScoringError(f"Invalid product indices from LLM: {indices}")


def _pct(weight: float) -> str:
    return f"{round(weight * 100)}%"


def format_scores_for_prompt(
    scored_list: List[Dict[str, Any]],
    category: CategoryType,
    products: List[Any] | None = None,
    weights: Optional[Dict[str, float]] = None,
    profile_label: Optional[str] = None,
) -> str:
    """Render the pre-computed score table for the report prompt."""
    if not scored_list:
        return (
            "### 📊 BẢNG ĐIỂM SỐ\n\n"
            "*Hệ thống không chấm được điểm cho lần tìm kiếm này. "
            "Hãy viết báo cáo dựa trên thông số sản phẩm và KHÔNG bịa điểm số.*\n"
        )

    active_weights = weights or DEFAULT_WEIGHTS_BY_CATEGORY[category]
    profile_note = f" — Hồ sơ trọng số: **{profile_label}**" if profile_label else ""

    lines = [f"### 📊 BẢNG ĐIỂM SỐ ĐÃ TÍNH (Python Weighted Scoring{profile_note})\n"]
    lines.append("*Điểm tổng do hệ thống tính với trọng số hiển thị bên dưới — KHÔNG tự thay đổi*\n")

    if category == "laptop":
        header_cols = [
            f"Hiệu năng ({_pct(active_weights['performance'])})",
            f"RAM ({_pct(active_weights['ram'])})",
            f"Lưu trữ ({_pct(active_weights['storage'])})",
            f"Màn hình ({_pct(active_weights['display'])})",
            f"Pin ({_pct(active_weights['battery'])})",
            f"Giá trị ({_pct(active_weights['value'])})",
            f"Thiết kế ({_pct(active_weights['build'])})",
        ]
        criteria = [
            "performance_score",
            "ram_score",
            "storage_score",
            "display_score",
            "battery_score",
            "value_score",
            "build_score",
        ]
    elif category == "tablet":
        header_cols = [
            f"Hiệu năng ({_pct(active_weights['performance'])})",
            f"Màn hình ({_pct(active_weights['display'])})",
            f"Pin ({_pct(active_weights['battery'])})",
            f"RAM/ROM ({_pct(active_weights['ram_storage'])})",
            f"Di động ({_pct(active_weights['portability'])})",
            f"Giá trị ({_pct(active_weights['value'])})",
        ]
        criteria = [
            "performance_score",
            "display_score",
            "battery_score",
            "ram_storage_score",
            "portability_score",
            "value_score",
        ]
    else:
        header_cols = [
            f"Chipset ({_pct(active_weights['performance'])})",
            f"Camera ({_pct(active_weights['camera'])})",
            f"Pin ({_pct(active_weights['battery'])})",
            f"Màn hình ({_pct(active_weights['display'])})",
            f"RAM/Storage ({_pct(active_weights['ram_storage'])})",
            f"Giá trị ({_pct(active_weights['value'])})",
        ]
        criteria = [
            "performance_score",
            "camera_score",
            "battery_score",
            "display_score",
            "ram_storage_score",
            "value_score",
        ]

    lines.append("| Hạng | Tên SP | " + " | ".join(header_cols) + " | **TỔNG** |")
    lines.append("|------|--------|" + "|".join(["-------"] * len(header_cols)) + "|----------|")

    for rank, score in enumerate(scored_list, 1):
        name = str(score.get("product_name") or "")
        cells = " ".join(f"| {score.get(key, 0)}/10 " for key in criteria)
        lines.append(
            f"| #{rank} | {name} {cells}| **{score['weighted_total']}/10** |"
        )

    lines.append(
        "\n*Trọng số phản ánh mức ưu tiên theo nhu cầu của bạn; "
        "bạn có thể yêu cầu thay đổi trọng số (ví dụ: 'Ưu tiên pin 40% và giá 30%') để xếp hạng lại.*"
    )
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# LLM scoring
# ---------------------------------------------------------------------------


def _cache_key(products: List[Any], category: str) -> str:
    """Cache raw per-criterion scores independently of weights so weight changes reuse cached criteria."""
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


def _criteria_guide(category: CategoryType) -> str:
    if category == "laptop":
        return """
- performance_score (0-10): CPU/GPU — thế hệ chip, số nhân, TDP, card đồ họa
- ram_score (0-10): RAM — dung lượng và loại
- storage_score (0-10): loại ổ (NVMe PCIe 4 > PCIe 3 > SATA) và dung lượng
- display_score (0-10): panel (OLED > IPS), độ phân giải, refresh rate, kích thước
- battery_score (0-10): dung lượng Wh, công suất sạc
- value_score (0-10): giá trị tương đối trong nhóm này
- build_score (0-10): chất liệu, trọng lượng, độ bền
"""
    if category == "tablet":
        return """
- performance_score (0-10): chipset/CPU — hiệu năng xử lý, đa nhiệm
- display_score (0-10): kích thước, tấm nền (OLED/Liquid Retina > IPS), tần số quét, độ sắc nét
- battery_score (0-10): dung lượng pin mAh, thời lượng sử dụng, tốc độ sạc
- ram_storage_score (0-10): RAM + bộ nhớ trong, hỗ trợ thẻ nhớ
- portability_score (0-10): độ mỏng nhẹ, chất liệu, hỗ trợ bút/bàn phím
- value_score (0-10): giá trị tương đối trong nhóm này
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
    category: CategoryType,
    weights: Optional[Dict[str, float]] = None,
) -> List[Dict[str, Any]]:
    """Score products, returning a deterministically sorted score list.

    Per-criterion LLM scores are cached independently of weights, so changing
    weights (e.g., via scoring profile or follow-up preference) recomputes
    totals instantly in Python.
    """
    if not products:
        return []

    active_weights = weights or DEFAULT_WEIGHTS_BY_CATEGORY[category]

    # Import lazily so pure helpers stay usable without an API key.
    from app.config import invoke_structured_with_fallback, settings
    from app.helpers.product_helpers import serialize_products_compact

    max_products = min(SCORING_MAX_PRODUCTS, settings.scoring_max_products)
    scored_products = products[:max_products]
    if len(products) > max_products:
        logger.warning(
            "Scoring only the first {} of {} products to bound latency/cost",
            max_products,
            len(products),
        )

    cache_key = _cache_key(scored_products, category)
    cached = _get_cached(cache_key)
    if cached is not None:
        logger.info("Scoring cache hit ({} products), applying active weights", len(cached))
        return rerank_scored_products(cached, category, active_weights)

    serialized = serialize_products_compact(scored_products)
    if category == "laptop":
        output_model = LaptopScoringResult
    elif category == "tablet":
        output_model = TabletScoringResult
    else:
        output_model = PhoneScoringResult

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
            result = invoke_structured_with_fallback(output_model, prompt)
            validate_scores(result.scores, expected)
            valid = True
            break
        except Exception as exc:  # noqa: BLE001 - retry any model/validation error
            last_error = exc
            logger.warning("Scoring attempt {}/2 failed: {}", attempt, exc)

    if not valid or result is None:
        raise ScoringError(f"Could not obtain valid scores: {last_error}")

    raw_scored_list: List[Dict[str, Any]] = []
    for score_obj in result.scores:
        score = score_obj.model_dump()
        index = int(score["product_index"])
        if not 0 <= index < expected:
            raise ScoringError(f"Score index out of range: {index}")
        score["product_name"] = product_name(scored_products[index])
        raw_scored_list.append(score)

    _set_cached(cache_key, raw_scored_list)
    return rerank_scored_products(raw_scored_list, category, active_weights)


def clear_scoring_cache() -> None:
    """Clear the cache (used by tests)."""
    with _CACHE_LOCK:
        _CACHE.clear()
