"""
Artifact Generators for E-Commerce Shopping Assistant

This module provides generators for creating different types of artifacts:
- product_report: Báo cáo sản phẩm chi tiết
- product_comparison: So sánh sản phẩm
- price_chart: Biểu đồ lịch sử giá
- shopping_list: Danh sách mua sắm
"""
from .base import ArtifactGenerator
from .product_report import ProductReportGenerator
from .product_comparison import ProductComparisonGenerator
from .price_chart import PriceChartGenerator
from .shopping_list import ShoppingListGenerator

__all__ = [
    "ArtifactGenerator",
    "ProductReportGenerator",
    "ProductComparisonGenerator",
    "PriceChartGenerator",
    "ShoppingListGenerator"
]
