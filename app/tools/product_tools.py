import json
import time
import traceback
from decimal import Decimal
from datetime import datetime
from langchain_core.tools import tool
from pydantic import BaseModel, Field
from typing import List, Optional, Dict, Any
from sqlalchemy.orm import Session
from sqlalchemy import func, or_, and_, cast, String


from app.config import settings
from app.models.product import Product as ProductDBModel # Model CSDL
from app.schemas.product import ProductRuntime # Schema chuẩn hóa
from app.models.base import SessionLocal
from app.services.embedding_service import (
    embed_text,
    lexical_keyword_rerank,
    reciprocal_rank_fusion,
)
from app.services.spec_normalizer import normalize_specifications
from loguru import logger


class CustomJSONEncoder(json.JSONEncoder):
    """Custom JSON encoder để xử lý các kiểu dữ liệu đặc biệt."""
    def default(self, obj):
        if isinstance(obj, Decimal):
            return float(obj)
        if isinstance(obj, datetime):
            return obj.isoformat()
        return super().default(obj)

_EMBEDDINGS_AVAILABLE_CACHE: tuple[float, bool] | None = None
_EMBEDDINGS_CHECK_TTL_SECONDS = 60.0


def _has_any_product_embeddings(db: Session) -> bool:
    """Fast cached check so we skip embedding HTTP calls when no product vectors exist yet."""
    global _EMBEDDINGS_AVAILABLE_CACHE
    now = time.monotonic()
    if _EMBEDDINGS_AVAILABLE_CACHE is not None and (now - _EMBEDDINGS_AVAILABLE_CACHE[0]) < _EMBEDDINGS_CHECK_TTL_SECONDS:
        return _EMBEDDINGS_AVAILABLE_CACHE[1]
    try:
        exists = db.query(ProductDBModel.id).filter(ProductDBModel.embedding.isnot(None)).limit(1).first() is not None
    except Exception:  # noqa: BLE001
        db.rollback()
        exists = False
    _EMBEDDINGS_AVAILABLE_CACHE = (now, exists)
    return exists


# from app.services.ebay_service import ebay_services

class LocalSearchInput(BaseModel):
    """ Cấu trúc dữ liệu đầu vào cho công cụ tìm kiếm CSDL nội bộ"""
    category: Optional[str] = Field(None, description="Danh mục sản phẩm, ví dụ: 'Máy tính' hoặc 'Điện thoại'")
    min_price: Optional[int] = Field(None, description="Giá thấp nhất (VND)")
    max_price: Optional[int] = Field(None, description="Giá cao nhất (VND)")
    brand: Optional[str] = Field(None, description="Thương hiệu sản phẩm, ví dụ: 'Dell', 'Apple'")
    name_keywords: Optional[List[str]] = Field(None, description="Từ khóa tìm kiếm trong TÊN sản phẩm, ví dụ: 'iPhone 15', 'Galaxy S24', 'MacBook Pro'. Dùng khi người dùng đề cập đến tên dòng sản phẩm cụ thể.")
    spec_keywords: Optional[List[str]] = Field(None, description="Danh sách từ khóa thông số, ví dụ: 'RTX 4060', '16GB RAM'")
    general_keywords: Optional[List[str]] = Field(None, description="Từ khóa ngữ cảnh/nhu cầu chung (ví dụ: 'mỏng nhẹ', 'pin trâu', 'văn phòng', 'gaming')")
    semantic_query: Optional[str] = Field(None, description="Truy vấn ngôn ngữ tự nhiên cho tìm kiếm ngữ nghĩa (pgvector)")

class EbaySearchInput(BaseModel):
    """Cấu trúc dữ liệu đầu vào cho công cụ tìm kiếm eBay API."""
    keywords: str = Field(description="Chuỗi từ khóa tìm kiếm tổng hợp. Ví dụ: 'laptop gaming RTX 4060'")
    min_price_usd: Optional[int] = Field(None, description="Giá thấp nhất (USD)")
    max_price_usd: Optional[int] = Field(None, description="Giá cao nhất (USD)")

def nomalize_db_product(db_product: ProductDBModel) -> Dict:
    """Chuyển đổi 1 object SQLAlchemy -> 1 dict chuẩn (Sẵn sàng cho JSON)."""
    # Chuẩn hóa source: chuyển về lowercase để khớp với Literal type
    source_normalized = db_product.source.lower() if db_product.source else "tiki"
    
    # Chuyển đổi price từ Numeric sang Decimal
    price_decimal = Decimal(str(db_product.price)) if db_product.price else Decimal(0)
    
    runtime_obj = ProductRuntime(
        name=db_product.name,
        price_vnd=price_decimal,
        source=source_normalized,
        url=db_product.url,
        category=db_product.category,
        brand=db_product.brand,
        image_url=db_product.image_url,
        specifications=normalize_specifications(db_product.specifications or {}, product_name=db_product.name or ""),
        rating_score=db_product.rating_score,
        review_count=db_product.review_count,
        is_available=db_product.is_available if db_product.is_available is not None else True
    )
    # CustomJSONEncoder sẽ xử lý Decimal và datetime
    return runtime_obj.model_dump() 

# def nomalize_ebay_product(ebay_product: Dict[str, Any]) -> Dict:
#     """Chuyển đổi 1 item JSON từ eBay API (Browse API) -> 1 dict chuẩn (Sẵn sàng cho JSON)."""

#     price_value = ebay_product.get("price", {}).get("value", 0)
#     return {
#         "source": "ebay",
#         "source_id": ebay_product.get("itemId"),
#         "name": ebay_product.get("title"),
#         "url": ebay_product.get("itemWebUrl"),
#         "category": ebay_product.get("categoryName"),
#         "price_vnd": float(price_value) * 26000, # Convert USD to VND
#     }

@tool("local-db-search-tool", args_schema=LocalSearchInput)
def query_local_database_tool(
    category: Optional[str] = None,
    min_price: Optional[int] = None,
    max_price: Optional[int] = None,
    brand: Optional[str] = None,
    name_keywords: Optional[List[str]] = None,
    spec_keywords: Optional[List[str]] = None,
    general_keywords: Optional[List[str]] = None,
    semantic_query: Optional[str] = None,
) -> str:
    """
    Sử dụng công cụ này để tìm kiếm sản phẩm (điện thoại, máy tính, tablet)
    trong cơ sở dữ liệu nội bộ kết hợp Structured SQL + Semantic Search (pgvector + RRF).
    """
    logger.info("--- TOOL: Bắt đầu tìm kiếm CSDL nội bộ (Hybrid SQL + Vector)...")
    logger.info(
        "  category={} price={}-{} brand={} name_kw={} spec_kw={} general_kw={}",
        category,
        min_price,
        max_price,
        brand,
        name_keywords,
        spec_keywords,
        general_keywords,
    )
    
    db: Session = SessionLocal()
    try:
        # Validation: Kiểm tra min_price <= max_price
        if min_price is not None and max_price is not None and min_price > max_price:
            error_msg = f"Giá trị không hợp lệ: min_price ({min_price}) > max_price ({max_price})"
            logger.info(f"ERROR: {error_msg}")
            return json.dumps({"error": error_msg}, ensure_ascii=False, indent=2)
        
        # Validation: Kiểm tra giá không âm
        if min_price is not None and min_price < 0:
            error_msg = f"Giá trị không hợp lệ: min_price ({min_price}) phải >= 0"
            logger.info(f"ERROR: {error_msg}")
            return json.dumps({"error": error_msg}, ensure_ascii=False, indent=2)
        
        if max_price is not None and max_price < 0:
            error_msg = f"Giá trị không hợp lệ: max_price ({max_price}) phải >= 0"
            logger.info(f"ERROR: {error_msg}")
            return json.dumps({"error": error_msg}, ensure_ascii=False, indent=2)
        
        # Base hard filters (dùng chung cho cả SQL và pgvector)
        base_query = db.query(ProductDBModel).filter(ProductDBModel.is_available == True)
        if category:
            category = category.strip()
            if category:
                base_query = base_query.filter(ProductDBModel.category.ilike(f"%{category}%"))
        if min_price is not None:
            base_query = base_query.filter(ProductDBModel.price >= min_price)
        if max_price is not None:
            base_query = base_query.filter(ProductDBModel.price <= max_price)
        if brand:
            brand = brand.strip()
            if brand:
                base_query = base_query.filter(ProductDBModel.brand.ilike(f"%{brand}%"))

        # --- Nhánh 1: Structured SQL query ---
        sql_query = base_query
        if name_keywords:
            valid_name_keywords = [kw.strip() for kw in name_keywords if kw and kw.strip()]
            for keyword in valid_name_keywords:
                sql_query = sql_query.filter(ProductDBModel.name.ilike(f"%{keyword}%"))

        if spec_keywords:
            valid_keywords = [kw.strip() for kw in spec_keywords if kw and kw.strip()]
            if valid_keywords:
                spec_conditions = []
                sql_query = sql_query.filter(ProductDBModel.specifications.isnot(None))
                for keyword in valid_keywords:
                    spec_text = cast(ProductDBModel.specifications, String)
                    spec_conditions.append(spec_text.ilike(f"%{keyword}%"))
                if spec_conditions:
                    sql_query = sql_query.filter(or_(*spec_conditions))

        sql_query = sql_query.order_by(
            ProductDBModel.rating_score.desc().nulls_last(),
            ProductDBModel.price.desc()
        )
        sql_results = [nomalize_db_product(p) for p in sql_query.limit(20).all()]

        # --- Nhánh 2: Semantic pgvector search (khi bật hybrid search và có ngữ cảnh) ---
        vector_results: List[Dict[str, Any]] = []
        effective_semantic_text = (semantic_query or "").strip()
        if not effective_semantic_text and general_keywords:
            effective_semantic_text = " ".join(kw for kw in general_keywords if kw)

        if settings.enable_hybrid_search and effective_semantic_text and _has_any_product_embeddings(db):
            query_vector = embed_text(effective_semantic_text)
            if query_vector is not None:
                try:
                    vec_query = (
                        base_query.filter(ProductDBModel.embedding.isnot(None))
                        .order_by(ProductDBModel.embedding.cosine_distance(query_vector))
                        .limit(15)
                    )
                    vector_results = [nomalize_db_product(p) for p in vec_query.all()]
                    logger.info("  - pgvector semantic search trả về {} sản phẩm", len(vector_results))
                except Exception as vec_exc:  # noqa: BLE001
                    logger.debug("pgvector query skipped (extension/column not ready): {}", vec_exc)
                    db.rollback()

        # --- Fusion (RRF) + Lexical general_keywords boost ---
        ranked_lists: List[List[Dict[str, Any]]] = []
        if sql_results:
            ranked_lists.append(sql_results)
        if vector_results:
            ranked_lists.append(vector_results)
        if general_keywords and (sql_results or vector_results):
            combined_pool = sql_results + [
                item for item in vector_results
                if item.get("url") not in {p.get("url") for p in sql_results}
            ]
            ranked_lists.append(lexical_keyword_rerank(combined_pool, general_keywords))

        if len(ranked_lists) > 1:
            normalized_results = reciprocal_rank_fusion(
                ranked_lists,
                key_fn=lambda item: (item.get("source"), item.get("url") or item.get("name")),
                k=60,
            )[:15]
        elif ranked_lists:
            normalized_results = ranked_lists[0][:15]
        else:
            normalized_results = []

        logger.info(
            "  - Hybrid search done: sql={} vector={} fused={}",
            len(sql_results),
            len(vector_results),
            len(normalized_results),
        )
        return json.dumps(normalized_results, cls=CustomJSONEncoder, ensure_ascii=False, indent=2)
        
    except Exception as e:
        error_msg = f"Lỗi khi query CSDL: {str(e)}\n{traceback.format_exc()}"
        logger.info(f"ERROR: {error_msg}")
        return json.dumps({"error": error_msg}, ensure_ascii=False, indent=2)
    finally:
        db.close()

@tool("ebay-api-search-tool", args_schema=EbaySearchInput)
def query_ebay_api_tool(
    keywords: str,
    min_price_usd: Optional[int] = None,
    max_price_usd: Optional[int] = None
) -> str:
    """
    Sử dụng công cụ này để tìm kiếm sản phẩm trên eBay (thị trường quốc tế).
    
    Hỗ trợ tìm kiếm theo:
    - keywords: Từ khóa tìm kiếm (bắt buộc)
    - min_price_usd/max_price_usd: Khoảng giá (USD)
    
    Kết quả trả về bao gồm thông tin chi tiết: giá, thông số kỹ thuật (RAM, Storage, etc.), 
    tình trạng sản phẩm, seller info.
    Lưu ý: Sản phẩm từ eBay thường có phí ship quốc tế và thời gian giao hàng lâu hơn.
    """
    import asyncio
    from app.services.ebay_service import ebay_service
    
    logger.info(f"--- TOOL: Bắt đầu tìm kiếm eBay API (với chi tiết)...")
    logger.info(f"  - Keywords: {keywords}")
    logger.info(f"  - Price range: {min_price_usd} - {max_price_usd} USD")
    
    # Kiểm tra service đã được cấu hình chưa
    if not ebay_service.is_configured:
        error_msg = "eBay API chưa được cấu hình. Cần thêm EBAY_APP_ID + EBAY_CERT_ID vào file .env"
        logger.info(f"  - ERROR: {error_msg}")
        return json.dumps({"error": error_msg, "products": []}, ensure_ascii=False, indent=2)
    
    try:
        # Import cần thiết
        from concurrent.futures import ThreadPoolExecutor
        from app.services.ebay_service import EbayService
        
        # Helper function để chạy async code trong thread riêng
        def run_async_in_thread():
            """Chạy async code trong một thread mới với event loop riêng."""
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)
            service = EbayService()
            try:
                result = loop.run_until_complete(service.search_products_with_details(
                    keywords=keywords,
                    min_price_usd=float(min_price_usd) if min_price_usd else None,
                    max_price_usd=float(max_price_usd) if max_price_usd else None,
                    limit=5
                ))
                return result
            finally:
                loop.run_until_complete(service.close())
                loop.close()
        
        # Chạy trong thread riêng để tránh conflict với event loop đang chạy (FastAPI/uvicorn)
        with ThreadPoolExecutor(max_workers=1) as executor:
            future = executor.submit(run_async_in_thread)
            result = future.result(timeout=60)  # Timeout 60 giây
        
        if "error" in result and result["error"]:
            logger.info(f"  - ERROR: {result['error']}")
            return json.dumps(result, cls=CustomJSONEncoder, ensure_ascii=False, indent=2)
        
        products = result.get("products", [])
        logger.info(f"  - Tìm thấy {len(products)} sản phẩm từ eBay (với chi tiết)")
        
        # Chuẩn hóa kết quả để phù hợp với format chung
        normalized_products = []
        for p in products:
            normalized_products.append({
                "source": "ebay",
                "source_id": p.get("item_id"),
                "name": p.get("title"),
                "price_vnd": p.get("price_vnd"),
                "price_usd": p.get("price_usd"),
                "url": p.get("item_web_url"),
                "image_url": p.get("image_url"),
                "brand": p.get("brand"),
                "category": "eBay International",  # Thêm category cho ProductRuntime
                "condition": p.get("condition"),
                "specifications": normalize_specifications(
                    p.get("specifications", {}),
                    product_name=p.get("title") or "",
                ),
                "location": p.get("location"),
                "seller": p.get("seller", {}),
                "shipping_options": p.get("shipping_options", [])
            })
        
        return json.dumps(normalized_products, cls=CustomJSONEncoder, ensure_ascii=False, indent=2)
        
    except Exception as e:
        error_msg = f"Lỗi khi gọi eBay API: {str(e)}\n{traceback.format_exc()}"
        logger.info(f"  - ERROR: {error_msg}")
        return json.dumps({"error": error_msg, "products": []}, ensure_ascii=False, indent=2)
