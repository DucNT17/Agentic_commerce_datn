"""Embedding & Hybrid Search helpers (pgvector + RRF + Vietnamese keyword booster).

Provides:
- Dense text builder for product embeddings
- Cached OpenAI embedding helper with safe offline fallback
- Reciprocal Rank Fusion (RRF) for combining structured SQL & vector rankings
- Lightweight Vietnamese domain-aware lexical scorer for ``general_keywords``
"""

import hashlib
import threading
import time
from typing import Any, Callable, Dict, List, Optional, Sequence

from loguru import logger

EMBEDDING_DIM = 1536
_EMBED_CACHE_TTL_SECONDS = 1800
_EMBED_CACHE: Dict[str, tuple[float, List[float]]] = {}
_EMBED_CACHE_LOCK = threading.Lock()

# Domain expansion dictionary for common Vietnamese shopping intents so
# general_keywords boost relevant products even when pgvector is not populated.
VIETNAMESE_INTENT_EXPANSIONS: Dict[str, List[str]] = {
    "gaming": ["gaming", "rtx", "gtx", "144hz", "165hz", "240hz", "rog", "tuf", "legion", "nitro", "victus", "snapdragon 8"],
    "chơi game": ["gaming", "rtx", "gtx", "144hz", "165hz", "snapdragon 8", "dimensity 9", "tản nhiệt"],
    "mỏng nhẹ": ["mỏng", "nhẹ", "air", "zenbook", "xps", "gram", "slim", "ultrabook", "1.2", "1.3", "1.4"],
    "văn phòng": ["văn phòng", "học tập", "office", "mỏng", "nhẹ", "ssd", "ips", "16gb", "i5", "ryzen 5"],
    "sinh viên": ["sinh viên", "học tập", "văn phòng", "mỏng", "nhẹ", "ssd", "8gb", "16gb"],
    "pin trâu": ["5000", "5500", "6000", "7000", "mah", "wh", "sạc nhanh", "67w", "100w", "120w"],
    "pin tốt": ["5000", "5500", "6000", "mah", "wh", "sạc nhanh"],
    "chụp ảnh đẹp": ["50mp", "108mp", "200mp", "ois", "tele", "leica", "zeiss", "camera", "pro", "ultra"],
    "đồ họa": ["rtx", "oled", "100% srgb", "dci-p3", "16gb", "32gb", "i7", "ryzen 7", "m2", "m3"],
    "bền": ["thinkpad", "latitude", "mil-std", "nhôm", "titan", "ip68", "gorilla"],
}


def build_product_embedding_text(product: Any) -> str:
    """Create a rich text representation of a product for dense embedding."""
    if isinstance(product, dict):
        name = product.get("name") or ""
        brand = product.get("brand") or ""
        category = product.get("category") or ""
        description = product.get("description") or ""
        specs = product.get("specifications") or {}
    else:
        name = getattr(product, "name", "") or ""
        brand = getattr(product, "brand", "") or ""
        category = getattr(product, "category", "") or ""
        description = getattr(product, "description", "") or ""
        specs = getattr(product, "specifications", None) or {}

    parts: List[str] = []
    if name:
        parts.append(f"Tên: {name}")
    if brand:
        parts.append(f"Thương hiệu: {brand}")
    if category:
        parts.append(f"Danh mục: {category}")
    if isinstance(specs, dict) and specs:
        spec_pairs = [f"{k}: {v}" for k, v in list(specs.items())[:25] if v is not None and str(v).strip()]
        if spec_pairs:
            parts.append("Thông số: " + "; ".join(spec_pairs))
    if description:
        parts.append(f"Mô tả: {str(description)[:400]}")
    return "\n".join(parts)


def embed_text(text: str) -> Optional[List[float]]:
    """Compute an OpenAI embedding vector with TTL caching and safe fallback."""
    cleaned = (text or "").strip()
    if not cleaned:
        return None

    cache_key = hashlib.sha256(cleaned.lower().encode("utf-8")).hexdigest()
    now = time.monotonic()
    with _EMBED_CACHE_LOCK:
        cached = _EMBED_CACHE.get(cache_key)
        if cached and now - cached[0] <= _EMBED_CACHE_TTL_SECONDS:
            return list(cached[1])

    from app.config import llm_settings

    provider = (llm_settings.llm_provider or "openai").strip().lower()
    try:
        if provider == "google":
            google_key = llm_settings.google_api_key
            if not google_key or google_key.startswith("your_"):
                return None
            from langchain_google_genai import GoogleGenerativeAIEmbeddings

            client = GoogleGenerativeAIEmbeddings(
                model=llm_settings.google_embedding_model,
                google_api_key=google_key,
            )
            vector = client.embed_query(cleaned, output_dimensionality=EMBEDDING_DIM)
        else:
            api_key = llm_settings.openai_api_key
            if not api_key or api_key.startswith("sk-ci") or api_key == "your_openai_api_key_here":
                return None
            from langchain_openai import OpenAIEmbeddings

            client = OpenAIEmbeddings(
                model=llm_settings.openai_embedding_model,
                api_key=api_key,
            )
            vector = client.embed_query(cleaned)

        if not vector or len(vector) != EMBEDDING_DIM:
            return None
        with _EMBED_CACHE_LOCK:
            if len(_EMBED_CACHE) > 500:
                _EMBED_CACHE.clear()
            _EMBED_CACHE[cache_key] = (now, list(vector))
        return vector
    except Exception as exc:  # noqa: BLE001 - semantic search must never crash requests
        logger.debug("Embedding unavailable, falling back to structured search: {}", exc)
        return None


def clear_embedding_cache() -> None:
    with _EMBED_CACHE_LOCK:
        _EMBED_CACHE.clear()


def lexical_keyword_rerank(
    products: List[Dict[str, Any]],
    general_keywords: Optional[Sequence[str]],
) -> List[Dict[str, Any]]:
    """Boost products matching general_keywords (and Vietnamese domain expansions)."""
    if not products or not general_keywords:
        return list(products)

    expanded_terms: List[str] = []
    for raw_kw in general_keywords:
        kw = (raw_kw or "").strip().lower()
        if not kw:
            continue
        expanded_terms.append(kw)
        for phrase, synonyms in VIETNAMESE_INTENT_EXPANSIONS.items():
            if phrase in kw or kw in phrase:
                expanded_terms.extend(synonyms)

    unique_terms = list(dict.fromkeys(expanded_terms))
    if not unique_terms:
        return list(products)

    scored: List[tuple[int, int, Dict[str, Any]]] = []
    for idx, product in enumerate(products):
        haystack = build_product_embedding_text(product).lower()
        hits = sum(1 for term in unique_terms if term in haystack)
        # Stable sort: higher keyword hits first, preserve original order on tie
        scored.append((-hits, idx, product))

    scored.sort(key=lambda item: (item[0], item[1]))
    return [item[2] for item in scored]


def reciprocal_rank_fusion(
    ranked_lists: Sequence[Sequence[Dict[str, Any]]],
    key_fn: Callable[[Dict[str, Any]], Any],
    k: int = 60,
) -> List[Dict[str, Any]]:
    """Combine multiple ranked lists using Reciprocal Rank Fusion (RRF).

    Score(d) = sum_i 1 / (k + rank_i(d)), where rank starts at 1.
    """
    rrf_scores: Dict[Any, float] = {}
    items_by_key: Dict[Any, Dict[str, Any]] = {}

    for ranked in ranked_lists:
        if not ranked:
            continue
        seen_in_list = set()
        for rank_idx, item in enumerate(ranked, start=1):
            key = key_fn(item)
            if key in seen_in_list:
                continue
            seen_in_list.add(key)
            rrf_scores[key] = rrf_scores.get(key, 0.0) + (1.0 / (k + rank_idx))
            if key not in items_by_key:
                items_by_key[key] = item

    ordered_keys = sorted(rrf_scores.keys(), key=lambda key: rrf_scores[key], reverse=True)
    return [items_by_key[key] for key in ordered_keys]
