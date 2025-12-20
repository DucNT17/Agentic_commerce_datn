"""
Artifact Schemas for Product Reports & Comparisons
"""
from typing import Optional, List, Any, Dict
from uuid import UUID
from datetime import datetime
from pydantic import BaseModel, Field
from enum import Enum


class ArtifactKind(str, Enum):
    """Các loại artifact hỗ trợ"""
    PRODUCT_REPORT = "product_report"
    PRODUCT_COMPARISON = "product_comparison"
    PRICE_CHART = "price_chart"
    SHOPPING_LIST = "shopping_list"


# =============================================================================
# Product Report Artifact
# =============================================================================

class ProductSummary(BaseModel):
    """Tóm tắt sản phẩm trong artifact"""
    id: Optional[int] = None
    name: str
    price: float
    source: str
    brand: Optional[str] = None
    rating: Optional[float] = None
    image_url: Optional[str] = None
    url: Optional[str] = None


class ProductReportMetadata(BaseModel):
    """Metadata cho product_report artifact"""
    query: str
    products: List[ProductSummary]
    total_count: int
    filters_applied: Optional[Dict[str, Any]] = None


# =============================================================================
# Product Comparison Artifact
# =============================================================================

class ComparisonField(BaseModel):
    """Trường so sánh"""
    name: str  # "price", "ram", "storage"
    display_name: str  # "Giá", "RAM", "Bộ nhớ"
    values: Dict[str, Any]  # {product_id: value}
    winner: Optional[str] = None  # product_id of winner


class ProductComparisonMetadata(BaseModel):
    """Metadata cho product_comparison artifact"""
    products: List[ProductSummary]
    comparison_fields: List[ComparisonField]
    overall_winner: Optional[str] = None
    recommendation: Optional[str] = None


# =============================================================================
# Price Chart Artifact
# =============================================================================

class PriceDataPoint(BaseModel):
    """Điểm dữ liệu giá"""
    date: str  # ISO format
    price: float
    source: Optional[str] = None


class PriceChartMetadata(BaseModel):
    """Metadata cho price_chart artifact"""
    product_name: str
    product_id: Optional[int] = None
    data_points: List[PriceDataPoint]
    chart_type: str = "line"
    currency: str = "VND"
    min_price: Optional[float] = None
    max_price: Optional[float] = None
    avg_price: Optional[float] = None


# =============================================================================
# Shopping List Artifact
# =============================================================================

class ShoppingListItem(BaseModel):
    """Item trong shopping list"""
    product_id: Optional[int] = None
    name: str
    price: float
    quantity: int = 1
    url: Optional[str] = None
    added_at: Optional[datetime] = None


class ShoppingListMetadata(BaseModel):
    """Metadata cho shopping_list artifact"""
    items: List[ShoppingListItem]
    total_price: float
    item_count: int
    notes: Optional[str] = None


# =============================================================================
# Generic Artifact Schemas
# =============================================================================

class ArtifactCreate(BaseModel):
    """Tạo artifact mới"""
    title: str
    content: str  # Markdown content
    kind: ArtifactKind
    metadata: Optional[Dict[str, Any]] = None


class ArtifactResponse(BaseModel):
    """Artifact response"""
    id: UUID
    title: str
    content: str
    kind: str
    metadata: Optional[Dict[str, Any]] = None
    created_at: datetime
    updated_at: Optional[datetime] = None
    
    class Config:
        from_attributes = True


class ArtifactStreamEvent(BaseModel):
    """Artifact event trong SSE stream"""
    type: str = "artifact"
    kind: str
    id: str
    title: str
    content: Optional[str] = None  # May be streamed separately
