import json
import os
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Any, Dict, List, Optional, Tuple

from loguru import logger

from app.config import settings
from app.graph.activity import emit_activity
from app.graph.state import AgentState
from app.schemas.product import ProductRuntime
from app.tools.product_tools import query_local_database_tool, query_ebay_api_tool

EBAY_CACHE_TTL_SECONDS = int(os.getenv("EBAY_CACHE_TTL_SECONDS", "600"))
EBAY_MAX_WORKERS = int(os.getenv("EBAY_MAX_WORKERS", "3"))
MAX_PRODUCTS = int(os.getenv("MAX_PRODUCTS", "30"))

_EBAY_CACHE: Dict[str, tuple[float, List[Dict[str, Any]]]] = {}
_EBAY_CACHE_LOCK = threading.Lock()


def _dedupe_key(item: Dict[str, Any]) -> tuple:
    """Stable identity for a normalized product dict."""
    return (
        item.get("source"),
        item.get("source_id") or item.get("url") or str(item.get("name", "")).strip().lower(),
    )


def dedupe_products(products: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    seen = set()
    result = []
    for item in products:
        key = _dedupe_key(item)
        if key in seen:
            continue
        seen.add(key)
        result.append(item)
    return result


def _ebay_cache_get(key: str) -> Optional[List[Dict[str, Any]]]:
    if EBAY_CACHE_TTL_SECONDS <= 0:
        return None
    with _EBAY_CACHE_LOCK:
        entry = _EBAY_CACHE.get(key)
        if not entry:
            return None
        created_at, value = entry
        if time.monotonic() - created_at > EBAY_CACHE_TTL_SECONDS:
            _EBAY_CACHE.pop(key, None)
            return None
        return list(value)


def _ebay_cache_set(key: str, value: List[Dict[str, Any]]) -> None:
    if EBAY_CACHE_TTL_SECONDS <= 0:
        return
    with _EBAY_CACHE_LOCK:
        if len(_EBAY_CACHE) > 500:
            _EBAY_CACHE.clear()
        _EBAY_CACHE[key] = (time.monotonic(), list(value))


def _search_ebay(
    keywords: str,
    min_price_usd: Optional[int],
    max_price_usd: Optional[int],
    limit: int = 5,
) -> List[Dict[str, Any]]:
    """Call the eBay tool with a small in-process TTL cache."""
    cache_key = f"{keywords.strip().lower()}|{min_price_usd}|{max_price_usd}"
    cached = _ebay_cache_get(cache_key)
    if cached is not None:
        return cached

    try:
        raw = query_ebay_api_tool.invoke(
            {
                "keywords": keywords,
                "min_price_usd": min_price_usd,
                "max_price_usd": max_price_usd,
            }
        )
        parsed = json.loads(raw)
        if isinstance(parsed, dict):
            parsed = [] if parsed.get("error") else [parsed]
        if not isinstance(parsed, list):
            parsed = []
        parsed = [item for item in parsed if isinstance(item, dict) and not item.get("error")][:limit]
        _ebay_cache_set(cache_key, parsed)
        return parsed
    except Exception as exc:  # noqa: BLE001 - one marketplace must not fail the request
        logger.warning("eBay search failed for '{}': {}", keywords, exc)
        return []


def clear_ebay_cache() -> None:
    with _EBAY_CACHE_LOCK:
        _EBAY_CACHE.clear()


CATEGORY_MAPPING: Dict[str, str] = {
    "Điện thoại Smartphone": "Smartphone",
    "Điện thoại": "Smartphone",
    "Smartphone": "Smartphone",
    "Laptop Truyền Thống": "Laptop",
    "Laptop Gaming": "Gaming Laptop",
    "Laptop 2 trong 1": "2 in 1 Laptop",
    "Macbook": "MacBook",
    "Máy tính Laptop": "Laptop",
    "Laptop": "Laptop",
    "Máy tính": "Computer",
    "Máy tính để bàn": "Desktop Computer",
    "Tablet": "Tablet",
    "Máy tính bảng": "Tablet",
    "Tai nghe": "Headphones",
    "Đồng hồ thông minh": "Smartwatch",
    "Phụ kiện": "Accessories",
}


BROAD_CATEGORY_FALLBACK: Dict[str, str] = {
    "Laptop Gaming": "Laptop",
    "Laptop Truyền Thống": "Laptop",
    "Laptop 2 trong 1": "Laptop",
    "Macbook": "Laptop",
}


def build_search_targets(
    plan: Dict[str, Any],
    user_request: str = "",
) -> List[Dict[str, Any]]:
    """Expand a ShoppingPlan into one or more per-product search specs.

    Comparison plans supply ``comparison_targets`` so each product is queried
    independently instead of AND-ing incompatible names/brands together.
    """
    raw_targets = plan.get("comparison_targets") or []
    valid_targets = [t for t in raw_targets if isinstance(t, dict) and (t.get("name_keywords") or t.get("brand"))]
    general_keywords = plan.get("general_keywords") or []

    if valid_targets:
        targets: List[Dict[str, Any]] = []
        for target in valid_targets:
            target_text = " ".join(
                [str(target.get("brand") or "")]
                + list(target.get("name_keywords") or [])
                + list(target.get("spec_keywords") or [])
            ).strip()
            targets.append(
                {
                    "category": target.get("category") or plan.get("category"),
                    "min_price": plan.get("min_price"),
                    "max_price": plan.get("max_price"),
                    "brand": target.get("brand"),
                    "name_keywords": target.get("name_keywords") or [],
                    "spec_keywords": target.get("spec_keywords") or plan.get("spec_keywords") or [],
                    "general_keywords": general_keywords,
                    "semantic_query": target_text or user_request,
                }
            )
        return targets

    return [
        {
            "category": plan.get("category"),
            "min_price": plan.get("min_price"),
            "max_price": plan.get("max_price"),
            "brand": plan.get("brand"),
            "name_keywords": plan.get("name_keywords") or [],
            "spec_keywords": plan.get("spec_keywords") or [],
            "general_keywords": general_keywords,
            "semantic_query": user_request or " ".join(general_keywords),
        }
    ]


def relax_search_target(target: Dict[str, Any], stage: int) -> Tuple[Dict[str, Any], Optional[str]]:
    """Produce a relaxed copy of a search target when strict filtering returns too few items.

    Stage 1: Drop strict spec_keywords and widen price bounds by +/- 15%.
    Stage 2: Broaden specific subcategories (e.g. Laptop Gaming -> Laptop) and drop name_keywords
             if no brand-only match was found.
    """
    relaxed = dict(target)
    notes: List[str] = []

    if stage == 1:
        if relaxed.get("spec_keywords"):
            relaxed["spec_keywords"] = []
            notes.append("bỏ bớt lọc thông số cứng")
        if relaxed.get("min_price"):
            relaxed["min_price"] = int(relaxed["min_price"] * 0.85)
            notes.append("nới giá tối thiểu -15%")
        if relaxed.get("max_price"):
            relaxed["max_price"] = int(relaxed["max_price"] * 1.15)
            notes.append("nới ngân sách tối đa +15%")
    elif stage == 2:
        relaxed["spec_keywords"] = []
        cat = relaxed.get("category")
        if cat in BROAD_CATEGORY_FALLBACK:
            relaxed["category"] = BROAD_CATEGORY_FALLBACK[cat]
            notes.append(f"mở rộng danh mục '{cat}' → '{relaxed['category']}'")
        if relaxed.get("max_price"):
            relaxed["max_price"] = int(relaxed["max_price"] * 1.25)
            notes.append("nới ngân sách +25%")
        if relaxed.get("brand") and not relaxed.get("name_keywords"):
            notes.append(f"mở rộng ngoài thương hiệu {relaxed['brand']}")
            relaxed["brand"] = None

    if not notes:
        return relaxed, None
    return relaxed, "Tự động điều chỉnh bộ lọc: " + ", ".join(notes)


def build_ebay_queries(target: Dict[str, Any]) -> List[str]:
    """Build English-friendly eBay query strings for a single search target."""
    brand = (target.get("brand") or "").strip()
    name_keywords = [kw.strip() for kw in (target.get("name_keywords") or []) if kw and kw.strip()]
    spec_keywords = [kw.strip() for kw in (target.get("spec_keywords") or []) if kw and kw.strip()]
    category = target.get("category")
    mapped_category = CATEGORY_MAPPING.get(category, category) if category else ""

    if name_keywords:
        # Combine name keywords into one coherent product phrase (e.g. "Apple iPhone 15 Pro Max")
        parts: List[str] = []
        if brand and not any(brand.lower() in kw.lower() for kw in name_keywords):
            parts.append(brand)
        parts.extend(name_keywords)
        parts.extend(spec_keywords[:2])
        return [" ".join(parts).strip()]

    parts = []
    if brand:
        parts.append(brand)
    parts.extend(spec_keywords)
    if mapped_category:
        parts.append(mapped_category)
    query = " ".join(parts).strip()
    return [query] if query else []


def _interleave_buckets(buckets: List[List[Dict[str, Any]]]) -> List[Dict[str, Any]]:
    """Round-robin merge so comparison targets share the result budget fairly."""
    merged: List[Dict[str, Any]] = []
    max_len = max((len(b) for b in buckets), default=0)
    for idx in range(max_len):
        for bucket in buckets:
            if idx < len(bucket):
                merged.append(bucket[idx])
    return merged


def _search_local_db(local_args: Dict[str, Any]) -> List[Dict[str, Any]]:
    try:
        local_json_str = query_local_database_tool.invoke(local_args)
        parsed = json.loads(local_json_str)
        if not isinstance(parsed, list):
            return []
        return [item for item in parsed if isinstance(item, dict) and not item.get("error")]
    except Exception as exc:  # noqa: BLE001
        logger.error("Local DB search failed for {}: {}", local_args, exc)
        return []


def data_node(state: AgentState) -> Dict[str, Any]:
    """
    Node Thu thập Dữ liệu (DataAgent):

    1. Đọc bản kế hoạch 'plan' từ state và tách thành 1 hoặc nhiều search targets.
    2. Gọi local DB và eBay song song (có cache + giới hạn).
    3. Gộp công bằng (round-robin khi so sánh nhiều sản phẩm), loại trùng và chuẩn hóa ProductRuntime.
    4. Cập nhật 'product_list' vào state.
    """
    logger.info("--- NODE: DATA AGENT ---")

    plan = state.get("plan")
    if not plan:
        logger.warning("Data agent: no plan in state, skipping")
        return {"product_list": []}

    logger.info("Data agent plan: {}", plan)

    user_request = state.get("user_request") or ""
    targets = build_search_targets(plan, user_request=user_request)
    rate = settings.usd_to_vnd_rate
    min_price_usd = int(plan["min_price"] / rate) if plan.get("min_price") else None
    max_price_usd = int(plan["max_price"] / rate) if plan.get("max_price") else None
    relaxation_notes: List[str] = []

    # --- Local DB + eBay IN PARALLEL (overlaps DB & network latency) ---
    min_threshold = 1 if len(targets) > 1 else settings.min_search_results_before_relax

    queries: List[str] = []
    for target in targets:
        queries.extend(build_ebay_queries(target))
    queries = list(dict.fromkeys(q for q in queries if q))

    def _run_local_all() -> Tuple[List[Dict[str, Any]], List[str]]:
        local_notes: List[str] = []
        buckets: List[List[Dict[str, Any]]] = []
        for target in targets:
            bucket = _search_local_db(target)
            if len(bucket) < min_threshold:
                for stage in (1, 2):
                    relaxed_target, note = relax_search_target(target, stage)
                    if not note:
                        continue
                    extra = _search_local_db(relaxed_target)
                    if extra:
                        bucket = dedupe_products(bucket + extra)
                        if note not in local_notes:
                            local_notes.append(note)
                        logger.info("Data agent relaxation stage {} added hits (total={})", stage, len(bucket))
                    if len(bucket) >= min_threshold:
                        break
            buckets.append(bucket)
        merged_local = _interleave_buckets(buckets) if len(buckets) > 1 else (buckets[0] if buckets else [])
        return merged_local, local_notes

    logger.info("Data agent: querying local DB ({} target(s)) & eBay ({} queries) in parallel", len(targets), len(queries))
    emit_activity(
        "tool_local_db",
        "Tìm kiếm CSDL nội bộ (Tiki/Lazada + Hybrid Search)",
        status="running",
        kind="tool",
        tool="local-db-search-tool",
        detail=f"{len(targets)} truy vấn • danh mục: {plan.get('category') or 'Tất cả'}",
    )
    if queries:
        emit_activity(
            "tool_ebay",
            "Tìm kiếm sản phẩm quốc tế qua eBay API",
            status="running",
            kind="tool",
            tool="ebay-api-search-tool",
            detail=", ".join(queries[:3]),
        )

    local_data: List[Dict[str, Any]] = []
    ebay_buckets: Dict[str, List[Dict[str, Any]]] = {q: [] for q in queries}
    max_workers = max(1, min(EBAY_MAX_WORKERS + 1, len(queries) + 1))

    with ThreadPoolExecutor(max_workers=max_workers) as pool:
        local_future = pool.submit(_run_local_all)
        ebay_futures = {
            pool.submit(_search_ebay, query, min_price_usd, max_price_usd): query
            for query in queries
        }
        all_futures = [local_future, *ebay_futures.keys()]
        for future in as_completed(all_futures):
            if future is local_future:
                try:
                    local_data, local_notes = future.result()
                    relaxation_notes.extend(local_notes)
                except Exception as exc:  # noqa: BLE001
                    logger.error("Local DB parallel worker failed: {}", exc)
                emit_activity(
                    "tool_local_db",
                    "Tìm kiếm CSDL nội bộ (Tiki/Lazada + Hybrid Search)",
                    status="done",
                    kind="tool",
                    tool="local-db-search-tool",
                    detail=f"Tìm thấy {len(local_data)} sản phẩm",
                )
            else:
                query = ebay_futures[future]
                try:
                    ebay_buckets[query] = future.result()
                except Exception as exc:  # noqa: BLE001
                    logger.warning("eBay worker failed for '{}': {}", query, exc)

    if relaxation_notes:
        emit_activity(
            "relaxation",
            "Tự động nới lỏng bộ lọc tìm kiếm",
            status="done",
            kind="agent",
            detail="; ".join(relaxation_notes),
        )

    ordered_ebay_buckets = [ebay_buckets[q] for q in queries if ebay_buckets[q]]
    ebay_data = (
        _interleave_buckets(ordered_ebay_buckets)
        if len(ordered_ebay_buckets) > 1
        else (ordered_ebay_buckets[0] if ordered_ebay_buckets else [])
    )
    if queries:
        emit_activity(
            "tool_ebay",
            "Tìm kiếm sản phẩm quốc tế qua eBay API",
            status="done",
            kind="tool",
            tool="ebay-api-search-tool",
            detail=f"Tìm thấy {len(ebay_data)} sản phẩm",
        )

    # --- Normalize + dedupe ---
    merged = dedupe_products(local_data + ebay_data)

    final_product_list: List[ProductRuntime] = []
    for item in merged[:MAX_PRODUCTS]:
        try:
            final_product_list.append(ProductRuntime(**item))
        except Exception as exc:  # noqa: BLE001
            logger.debug("Skipping unparsable product: {}", exc)

    logger.info(
        "Data agent done: targets={} local={} ebay={} unique={} parsed={} relaxations={}",
        len(targets),
        len(local_data),
        len(ebay_data),
        len(merged),
        len(final_product_list),
        len(relaxation_notes),
    )

    return {
        "product_list": final_product_list,
        "relaxation_notes": relaxation_notes,
    }
