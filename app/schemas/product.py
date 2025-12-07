# app/schemas/product.py
from typing import Optional, Dict, Any, Literal
from pydantic import BaseModel, Field, validator, HttpUrl
from decimal import Decimal
from datetime import datetime, timezone

class ProductRuntime(BaseModel):
    """
    Schema chuẩn hóa cho sản phẩm từ MỌI nguồn (eBay API, Tiki crawl, Shopee crawl...)
    Đây là contract chung mà DataAgent phải tuân thủ.
    """
    # --- Metadata nguồn ---
    source: Literal["ebay", "tiki", "lazada"]
    source_id: Optional[str] = None  # ID gốc từ nguồn (eBay itemId, Tiki product_id...)
    
    # --- Thông tin cơ bản (BẮT BUỘC) ---
    name: str = Field(..., min_length=1, max_length=500)
    url: str
    category: str  # 'Điện thoại', 'Máy tính', 'Laptop'
    
    # --- Giá cả (LUÔN là VND sau khi chuẩn hóa) ---
    price_vnd: Decimal = Field(..., ge=0, description="Giá sau khi convert về VND")
    original_price: Optional[Decimal] = None  # Giá gốc (chưa giảm giá)
    original_currency: str = "VND"
    
    # --- Thông tin bổ sung ---
    brand: Optional[str] = None
    description: Optional[str] = None
    image_url: Optional[str] = None
    sku: Optional[str] = None
    
    # --- Availability ---
    is_available: bool = True
    stock_quantity: Optional[int] = None  # eBay có thể cung cấp
    
    # --- Thông số kỹ thuật (CHUẨN HÓA) ---
    specifications: Dict[str, Any] = Field(default_factory=dict)
    
    # --- Đánh giá ---
    rating_score: Optional[float] = Field(None, ge=0, le=5)
    review_count: Optional[int] = Field(None, ge=0)
    
    # --- Shipping & Location ---
    shipping_cost_vnd: Optional[Decimal] = Field(None, ge=0)
    location: Optional[str] = None  # "Hà Nội", "Hồ Chí Minh"
    
    # --- Timestamp ---
    fetched_at: datetime = Field(default_factory=lambda: datetime.now())
    
    class Config:
        json_encoders = {
            Decimal: lambda v: float(v),
            datetime: lambda v: v.isoformat()
        }
    
    @validator('specifications', pre=True)
    def normalize_specs(cls, v):
        """Chuẩn hóa các key trong specifications"""
        if not v:
            return {}
        
        # Chuẩn hóa keys thành lowercase, snake_case
        normalized = {}
        key_mapping = {
            'RAM': 'ram',
            'Storage': 'storage', 
            'ROM': 'storage',
            'Screen Size': 'screen_size',
            'màn hình': 'screen_size',
            'CPU': 'cpu',
            'GPU': 'gpu',
            'Battery': 'battery',
            'Pin': 'battery',
            'Operating System': 'os',
            'OS': 'os',
            'Hệ điều hành': 'os',
            'Color': 'color',
            'Màu sắc': 'color',
        }
        
        for key, value in v.items():
            normalized_key = key_mapping.get(key, key.lower().replace(' ', '_'))
            normalized[normalized_key] = value
        
        return normalized
    
    def __repr__(self):
        return f"[{self.source}] {self.name} - {self.price_vnd:,.0f} VND"


# Alias để tương thích với code cũ
ProductRuntime = ProductSchema