import json
import traceback
from decimal import Decimal
from datetime import datetime
from langchain_core.tools import tool
from pydantic import BaseModel, Field
from typing import List, Optional, Dict, Any
from sqlalchemy.orm import Session
from sqlalchemy import func, or_, and_, cast, String


from app.models.product import Product as ProductDBModel # Model CSDL
from app.schemas.product import ProductRuntime # Schema chuẩn hóa
from app.models.base import SessionLocal
from loguru import logger


class CustomJSONEncoder(json.JSONEncoder):
    """Custom JSON encoder để xử lý các kiểu dữ liệu đặc biệt."""
    def default(self, obj):
        if isinstance(obj, Decimal):
            return float(obj)
        if isinstance(obj, datetime):
            return obj.isoformat()
        return super().default(obj)

# from app.services.ebay_service import ebay_services

class LocalSearchInput(BaseModel):
    """ Cấu trúc dữ liệu đầu vào cho công cụ tìm kiếm CSDL nội bộ"""
    category: Optional[str] = Field(None, description="Danh mục sản phẩm, ví dụ: 'Máy tính' hoặc 'Điện thoại'")
    min_price: Optional[int] = Field(None, description="Giá thấp nhất (VND)")
    max_price: Optional[int] = Field(None, description="Giá cao nhất (VND)")
    brand: Optional[str] = Field(None, description="Thương hiệu sản phẩm, ví dụ: 'Dell', 'Apple'")
    name_keywords: Optional[List[str]] = Field(None, description="Từ khóa tìm kiếm trong TÊN sản phẩm, ví dụ: 'iPhone 15', 'Galaxy S24', 'MacBook Pro'. Dùng khi người dùng đề cập đến tên dòng sản phẩm cụ thể.")
    spec_keywords: Optional[List[str]] = Field(None, description="Danh sách từ khóa thông số, ví dụ: 'RTX 4060', '16GB RAM'")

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
        specifications=db_product.specifications or {},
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
    spec_keywords: Optional[List[str]] = None
) -> str:
    """
    Sử dụng công cụ này để tìm kiếm sản phẩm (điện thoại, máy tính) 
    trong cơ sở dữ liệu nội bộ (chứa data từ Tiki, Shopee).
    
    Hỗ trợ tìm kiếm theo:
    - category: Danh mục sản phẩm (case-insensitive, partial match)
    - min_price/max_price: Khoảng giá (VND)
    - brand: Thương hiệu (case-insensitive, partial match)
    - name_keywords: Từ khóa trong TÊN sản phẩm (ví dụ: 'iPhone 15', 'Galaxy S24') - tìm sản phẩm có tên chứa TẤT CẢ keywords (AND logic)
    - spec_keywords: Tìm kiếm trong thông số kỹ thuật (JSONB) - tìm sản phẩm chứa BẤT KỲ keyword nào (OR logic)
    """
    logger.info(f"--- TOOL: Bắt đầu tìm kiếm CSDL nội bộ...")
    logger.info(f"  - Category: {category}")
    logger.info(f"  - Price range: {min_price} - {max_price} VND")
    logger.info(f"  - Brand: {brand}")
    logger.info(f"  - Name keywords: {name_keywords}")
    logger.info(f"  - Spec keywords: {spec_keywords}")
    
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
        
        # Bắt đầu với query cơ bản, chỉ lấy sản phẩm còn hàng
        query = db.query(ProductDBModel).filter(ProductDBModel.is_available == True)
        
        # Filter theo category (case-insensitive, partial match)
        # Loại bỏ khoảng trắng và kiểm tra empty string
        if category:
            category = category.strip()
            if category:
                query = query.filter(ProductDBModel.category.ilike(f"%{category}%"))
        
        # Filter theo khoảng giá
        if min_price is not None:
            query = query.filter(ProductDBModel.price >= min_price)
        if max_price is not None:
            query = query.filter(ProductDBModel.price <= max_price)
        
        # Filter theo brand (case-insensitive, partial match)
        # Loại bỏ khoảng trắng và kiểm tra empty string
        if brand:
            brand = brand.strip()
            if brand:
                query = query.filter(ProductDBModel.brand.ilike(f"%{brand}%"))
        
        # Filter theo name_keywords (tìm trong TÊN sản phẩm)
        # Sử dụng AND logic: sản phẩm phải chứa TẤT CẢ các keywords trong tên
        if name_keywords:
            valid_name_keywords = [kw.strip() for kw in name_keywords if kw and kw.strip()]
            if valid_name_keywords:
                for keyword in valid_name_keywords:
                    query = query.filter(ProductDBModel.name.ilike(f"%{keyword}%"))
        
        # Tìm kiếm trong specifications (JSONB)
        # Lọc bỏ các keyword rỗng và None
        if spec_keywords:
            # Loại bỏ None và empty strings
            valid_keywords = [kw.strip() for kw in spec_keywords if kw and kw.strip()]
            
            if valid_keywords:
                spec_conditions = []
                # Chỉ tìm kiếm trong các sản phẩm có specifications không null
                query = query.filter(ProductDBModel.specifications.isnot(None))
                
                for keyword in valid_keywords:
                    # Sử dụng ::text để chuyển JSONB thành text (hiệu quả hơn cast)
                    # ilike đã case-insensitive nên không cần .lower()
                    spec_text = cast(ProductDBModel.specifications, String)
                    spec_conditions.append(
                        spec_text.ilike(f"%{keyword}%")
                    )
                
                # Nếu có nhiều keywords, tìm sản phẩm chứa BẤT KỲ keyword nào (OR)
                if spec_conditions:
                    query = query.filter(or_(*spec_conditions))
        
        # Sắp xếp: ưu tiên rating cao, sau đó giá cao -> thấp 
        # (để hiển thị sản phẩm cao cấp hơn trước khi người dùng tìm "dưới X triệu")
        query = query.order_by(
            ProductDBModel.rating_score.desc().nulls_last(),
            ProductDBModel.price.desc()
        )
        
        # Giới hạn số lượng kết quả: 15 sản phẩm từ database
        db_results = query.limit(15).all()
        
        logger.info(f"  - Tìm thấy {len(db_results)} sản phẩm từ database")
        
        # Chuẩn hóa kết quả
        normalized_results = [nomalize_db_product(product) for product in db_results]
        
        # Trả về chuỗi JSON (sử dụng custom encoder để xử lý Decimal, datetime)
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
                    limit=10 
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
                "specifications": p.get("specifications", {}),
                "location": p.get("location"),
                "seller": p.get("seller", {}),
                "shipping_options": p.get("shipping_options", [])
            })
        
        return json.dumps(normalized_products, cls=CustomJSONEncoder, ensure_ascii=False, indent=2)
        
    except Exception as e:
        error_msg = f"Lỗi khi gọi eBay API: {str(e)}\n{traceback.format_exc()}"
        logger.info(f"  - ERROR: {error_msg}")
        return json.dumps({"error": error_msg, "products": []}, ensure_ascii=False, indent=2)
