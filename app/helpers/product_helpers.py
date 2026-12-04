"""
Product helper functions.

This module contains utility functions for working with product data,
including serialization, filtering, and summarization.
"""

import json
from typing import List, Any
from loguru import logger


def serialize_products(product_list: List[Any]) -> str:
    """
    Chuyển đổi danh sách sản phẩm thành chuỗi JSON an toàn.
    
    Hỗ trợ nhiều loại đối tượng:
    - Pydantic v2 models (có method model_dump)
    - Pydantic v1 models (có method dict)
    - Regular class instances (có __dict__)
    - Dicts và primitive types
    
    Args:
        product_list: Danh sách sản phẩm (có thể là Pydantic models hoặc dicts)
        
    Returns:
        Chuỗi JSON đã format, hoặc string representation nếu serialize thất bại
        
    Example:
        >>> products = [Product(name="Laptop", price=1000)]
        >>> json_str = serialize_products(products)
        >>> logger.info(json_str)
        [{"name": "Laptop", "price": 1000}]
    """
    if not product_list:
        return "[]"
    
    try:
        # Xử lý Pydantic models và các object có __dict__
        serializable_list = []
        for product in product_list:
            if hasattr(product, 'model_dump'):
                # Pydantic v2
                serializable_list.append(product.model_dump())
            elif hasattr(product, 'dict'):
                # Pydantic v1
                serializable_list.append(product.dict())
            elif hasattr(product, '__dict__'):
                # Regular class instance
                serializable_list.append(product.__dict__)
            else:
                # Dict hoặc primitive type
                serializable_list.append(product)
        
        return json.dumps(serializable_list, indent=2, ensure_ascii=False, default=str)
    except Exception as e:
        # Fallback: ép kiểu string
        logger.info(f"Warning: Failed to serialize products: {e}")
        return str(product_list)


_COMPACT_SPEC_KEYS = (
    "cpu",
    "gpu",
    "ram",
    "storage",
    "display",
    "battery",
    "camera",
    "weight",
    "os",
)


def to_compact_product_dict(product: Any) -> dict:
    """Strip verbose descriptions/duplicate spec keys to cut LLM prompt tokens ~60%."""
    if hasattr(product, "model_dump"):
        raw = product.model_dump()
    elif isinstance(product, dict):
        raw = product
    else:
        raw = dict(getattr(product, "__dict__", {}))

    raw_specs = raw.get("specifications") or {}
    compact_specs: dict = {}
    if isinstance(raw_specs, dict):
        for key in _COMPACT_SPEC_KEYS:
            val = raw_specs.get(key)
            if val is not None and str(val).strip():
                compact_specs[key] = str(val).strip()[:120]
        # Keep up to 4 extra non-canonical specs if canonical keys are sparse
        if len(compact_specs) < 5:
            for k, v in raw_specs.items():
                if k in compact_specs or v is None or not str(v).strip():
                    continue
                compact_specs[str(k)] = str(v).strip()[:100]
                if len(compact_specs) >= 8:
                    break

    return {
        "name": raw.get("name"),
        "brand": raw.get("brand"),
        "category": raw.get("category"),
        "source": raw.get("source"),
        "price_vnd": float(raw["price_vnd"]) if raw.get("price_vnd") is not None else None,
        "url": raw.get("url"),
        "image_url": raw.get("image_url"),
        "rating_score": raw.get("rating_score"),
        "review_count": raw.get("review_count"),
        "specifications": compact_specs,
    }


def serialize_products_compact(product_list: List[Any], max_items: int | None = None) -> str:
    """Compact JSON serialization for low-latency LLM scoring & report generation."""
    if not product_list:
        return "[]"
    subset = product_list[:max_items] if max_items else product_list
    compact = [to_compact_product_dict(p) for p in subset]
    return json.dumps(compact, ensure_ascii=False, separators=(",", ":"), default=str)


def filter_products_by_indices(product_list: List[Any], indices: List[int]) -> List[Any]:
    """
    Lọc danh sách sản phẩm theo số thứ tự (1-based index từ phía người dùng).
    
    Người dùng thường tham chiếu sản phẩm bằng số thứ tự bắt đầu từ 1,
    nhưng trong Python list index bắt đầu từ 0. Hàm này tự động chuyển đổi.
    
    Args:
        product_list: Danh sách sản phẩm đầy đủ
        indices: Danh sách số thứ tự (1-based) mà người dùng muốn xem
        
    Returns:
        Danh sách sản phẩm đã được lọc theo indices
        
    Example:
        >>> products = [p1, p2, p3, p4]
        >>> filtered = filter_products_by_indices(products, [1, 3])
        >>> # Returns [p1, p3]
    """
    if not product_list or not indices:
        return []
    
    filtered = []
    for idx in indices:
        # Chuyển từ 1-based index (user) sang 0-based index (list)
        list_idx = idx - 1
        if 0 <= list_idx < len(product_list):
            filtered.append(product_list[list_idx])
        else:
            logger.info(f"Warning: Index {idx} out of range (product list has {len(product_list)} items)")
    
    return filtered


def get_product_summary_for_analysis(product_list: List[Any]) -> str:
    """
    Tạo summary ngắn gọn của danh sách sản phẩm để phân tích intent.
    
    Chỉ lấy tên và số thứ tự để tiết kiệm token khi gửi cho LLM.
    Hữu ích khi cần phân tích intent mà không cần toàn bộ thông tin chi tiết.
    
    Args:
        product_list: Danh sách sản phẩm
        
    Returns:
        Chuỗi mô tả ngắn gọn các sản phẩm với format:
        "1. Tên sản phẩm 1
         2. Tên sản phẩm 2
         ..."
         
    Example:
        >>> products = [Product(name="Laptop A"), Product(name="Laptop B")]
        >>> summary = get_product_summary_for_analysis(products)
        >>> logger.info(summary)
        1. Laptop A
        2. Laptop B
    """
    if not product_list:
        return "Không có sản phẩm nào."
    
    summaries = []
    for idx, product in enumerate(product_list, start=1):
        name = ""
        if hasattr(product, 'name'):
            name = product.name
        elif isinstance(product, dict):
            name = product.get('name', 'N/A')
        else:
            name = str(product)
        
        summaries.append(f"{idx}. {name}")
    
    return "\n".join(summaries)

