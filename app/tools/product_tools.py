import json
from langchain_core.tools import Tool
from pydantic import BaseModel, Field
from typing import List, Optional, Dict, Any
from sqlalchemy.orm import Session


from app.models.product import Product as ProductDBModel # Model CSDL
from app.schemas.product import ProductRuntime # Schema chuẩn hóa
from app.models.base import SessionLocal

from app.services.ebay_service import ebay_service

class LocalSearchInput(BaseModel):
    """ Cấu trúc dữ liệu đầu vào cho công cụ tìm kiếm CSDL nội bộ"""
    category: Optional[str] = Field(None, description="Danh mục sản phẩm, ví dụ: 'Máy tính' hoặc 'Điện thoại'")
    min_price: Optional[int] = Field(None, description="Giá thấp nhất (VND)")
    max_price: Optional[int] = Field(None, description="Giá cao nhất (VND)")
    brand: Optional[str] = Field(None, description="Thương hiệu sản phẩm, ví dụ: 'Dell', 'Apple'")
    spec_keywords: Optional[List[str]] = Field(None, description="Danh sách từ khóa thông số, ví dụ: 'RTX 4060', '16GB RAM'")

class EbaySearchInput(BaseModel):
    """Cấu trúc dữ liệu đầu vào cho công cụ tìm kiếm eBay API."""
    keywords: str = Field(description="Chuỗi từ khóa tìm kiếm tổng hợp. Ví dụ: 'laptop gaming RTX 4060'")
    min_price_usd: Optional[int] = Field(None, description="Giá thấp nhất (USD)")
    max_price_usd: Optional[int] = Field(None, description="Giá cao nhất (USD)")

def nomalize_db_product(db_product: ProductDBModel) -> Dict:
    """Chuyển đổi 1 object SQLAlchemy -> 1 dict chuẩn (Sẵn sàng cho JSON)."""
    runtime_obj = ProductRuntime(
        name=db_product.name,
        price_vnd=float(db_product.price), # Chuyển Numeric thành float
        source=db_product.source,
        url=db_product.url,
        category=db_product.category,
        brand=db_product.brand,
        image_url=db_product.image_url,
        specifications=db_product.specifications,
        rating_score=db_product.rating_score,
        review_count=db_product.review_count
    )
    return runtime_obj.model_dump() 

def nomalize_ebay_product(ebay_product: Dict) -> Dict:
    """Chuyển đổi 1 item JSON từ eBay API (Browse API) -> 1 dict chuẩn (Sẵn sàng cho JSON)."""




    runtime_obj = ProductRuntime(
        source="ebay",
        source_id=ebay_product["itemId"],
        name=ebay_product["title"],
        url=ebay_product["itemWebUrl"],
        category=ebay_product["categoryName"],
        price_vnd=float(ebay_product["price"]["value"]) * 26000, # Convert USD to VND
        original_price=float(ebay_product["price"]["value"]) * 26000,
        original_currency="USD",
        brand=ebay_product["brand"],
        image_url=ebay_product["imageUrl"],
        specifications=ebay_product["specifications"],
        rating_score=ebay_product["ratingScore"],
        review_count=ebay_product["reviewCount"]
    )
    return runtime_obj.model_dump()
