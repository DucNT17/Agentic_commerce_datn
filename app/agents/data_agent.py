import json
import os
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Any, Dict, List, Optional

from loguru import logger

from app.config import settings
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


def data_node(state: AgentState) -> Dict[str, Any]:
    """
    Node Thu thập Dữ liệu (DataAgent):

    1. Đọc bản kế hoạch 'plan' từ state.
    2. Gọi song song local DB và eBay (có cache + giới hạn).
    3. Parse kết quả, loại trùng, chuẩn hoá thành ProductRuntime.
    4. Cập nhật 'product_list' vào state.
    """
    logger.info("--- NODE: DATA AGENT ---")

    plan = state.get("plan")
    if not plan:
        logger.warning("Data agent: no plan in state, skipping")
        return {"product_list": []}

    logger.info("Data agent plan: {}", plan)

    local_args = {
        "category": plan.get("category"),
        "min_price": plan.get("min_price"),
        "max_price": plan.get("max_price"),
        "brand": plan.get("brand"),
        "name_keywords": plan.get("name_keywords"),
        "spec_keywords": plan.get("spec_keywords"),
    }

    category_mapping = {
        "Điện thoại Smartphone": "Smartphone",
        "Điện thoại": "Smartphone",
        "Smartphone": "Smartphone",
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

    keywords_parts: List[str] = []
    if plan.get("brand"):
        keywords_parts.append(plan.get("brand"))
    if plan.get("name_keywords"):
        keywords_parts.extend(plan.get("name_keywords"))
    if plan.get("spec_keywords"):
        keywords_parts.extend(plan.get("spec_keywords"))
    if plan.get("category"):
        keywords_parts.append(category_mapping.get(plan.get("category"), plan.get("category")))
    ebay_keywords = " ".join(keywords_parts)

    rate = settings.usd_to_vnd_rate
    min_price_usd = int(plan["min_price"] / rate) if plan.get("min_price") else None
    max_price_usd = int(plan["max_price"] / rate) if plan.get("max_price") else None

    # --- Local DB ---
    logger.info("Data agent: querying local DB")
    try:
        local_json_str = query_local_database_tool.invoke(local_args)
        local_data = json.loads(local_json_str)
    except Exception as exc:  # noqa: BLE001
        logger.error("Local DB search failed: {}", exc)
        local_data = []

    # --- eBay (parallel per keyword, bounded) ---
    name_keywords = plan.get("name_keywords") or []
    queries: List[str] = []
    if name_keywords:
        for keyword in name_keywords:
            queries.append(f"{plan.get('brand')} {keyword}".strip() if plan.get("brand") else keyword)
    elif ebay_keywords.strip():
        queries.append(ebay_keywords)

    ebay_data: List[Dict[str, Any]] = []
    if queries:
        logger.info("Data agent: querying eBay ({} queries)", len(queries))
        with ThreadPoolExecutor(max_workers=min(EBAY_MAX_WORKERS, len(queries))) as pool:
            futures = {
                pool.submit(_search_ebay, query, min_price_usd, max_price_usd): query
                for query in queries
            }
            for future in as_completed(futures):
                query = futures[future]
                try:
                    ebay_data.extend(future.result())
                except Exception as exc:  # noqa: BLE001
                    logger.warning("eBay worker failed for '{}': {}", query, exc)

    # --- Normalize + dedupe ---
    merged: List[Dict[str, Any]] = []
    for item in local_data:
        if isinstance(item, dict) and not item.get("error"):
            merged.append(item)
    merged.extend(ebay_data)
    merged = dedupe_products(merged)

    final_product_list: List[ProductRuntime] = []
    for item in merged[:MAX_PRODUCTS]:
        try:
            final_product_list.append(ProductRuntime(**item))
        except Exception as exc:  # noqa: BLE001
            logger.debug("Skipping unparsable product: {}", exc)

    logger.info(
        "Data agent done: local={} ebay={} unique={} parsed={}",
        len(local_data) if isinstance(local_data, list) else 0,
        len(ebay_data),
        len(merged),
        len(final_product_list),
    )

    return {"product_list": final_product_list}
