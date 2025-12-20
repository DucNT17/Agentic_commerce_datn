"""
Price Chart Artifact Generator
Generates price history chart data (JSON format for frontend rendering)
"""
from typing import Dict, Any, List, Optional
from datetime import datetime
import json
from .base import ArtifactGenerator


class PriceChartGenerator(ArtifactGenerator):
    """Generator for price_chart artifact type"""
    
    kind = "price_chart"
    
    def generate_content(self, data: Dict[str, Any]) -> str:
        """
        Generate chart content.
        Since charts need to be rendered on frontend, we return JSON data.
        """
        product_name = data.get("product_name", "Sản phẩm")
        data_points = data.get("data_points", [])
        
        if not data_points:
            return json.dumps({
                "type": "line",
                "title": f"Lịch sử giá: {product_name}",
                "data": [],
                "message": "Không có dữ liệu lịch sử giá"
            }, ensure_ascii=False)
        
        # Calculate statistics
        prices = [dp.get("price", 0) for dp in data_points]
        min_price = min(prices) if prices else 0
        max_price = max(prices) if prices else 0
        avg_price = sum(prices) / len(prices) if prices else 0
        current_price = prices[-1] if prices else 0
        
        # Trend
        if len(prices) >= 2:
            trend = "up" if prices[-1] > prices[0] else "down" if prices[-1] < prices[0] else "stable"
        else:
            trend = "stable"
        
        chart_data = {
            "type": "line",
            "title": f"📊 Lịch sử giá: {product_name}",
            "data": data_points,
            "statistics": {
                "min": min_price,
                "max": max_price,
                "avg": avg_price,
                "current": current_price,
                "trend": trend
            },
            "config": {
                "xAxis": "date",
                "yAxis": "price",
                "currency": "VND"
            }
        }
        
        # Also generate markdown summary
        markdown_lines = [
            f"# 📊 Lịch Sử Giá: {product_name}",
            "",
            "## Thống Kê",
            f"- **Giá thấp nhất:** {self.format_price(min_price)}",
            f"- **Giá cao nhất:** {self.format_price(max_price)}",
            f"- **Giá trung bình:** {self.format_price(avg_price)}",
            f"- **Giá hiện tại:** {self.format_price(current_price)}",
            f"- **Xu hướng:** {'📈 Tăng' if trend == 'up' else '📉 Giảm' if trend == 'down' else '➡️ Ổn định'}",
            "",
            "## Dữ Liệu",
            "",
            "| Ngày | Giá |",
            "|------|-----|"
        ]
        
        for dp in data_points[-10:]:  # Last 10 points
            date = dp.get("date", "N/A")
            price = self.format_price(dp.get("price", 0))
            markdown_lines.append(f"| {date} | {price} |")
        
        if len(data_points) > 10:
            markdown_lines.append(f"| ... | *{len(data_points) - 10} điểm dữ liệu khác* |")
        
        markdown_lines.extend([
            "",
            "---",
            "",
            "```json",
            json.dumps(chart_data, ensure_ascii=False, indent=2),
            "```"
        ])
        
        return "\n".join(markdown_lines)
    
    def generate_metadata(self, data: Dict[str, Any]) -> Dict[str, Any]:
        """Generate metadata for price chart"""
        data_points = data.get("data_points", [])
        prices = [dp.get("price", 0) for dp in data_points]
        
        return {
            "product_name": data.get("product_name"),
            "product_id": data.get("product_id"),
            "data_points": data_points,
            "chart_type": "line",
            "currency": "VND",
            "min_price": min(prices) if prices else None,
            "max_price": max(prices) if prices else None,
            "avg_price": sum(prices) / len(prices) if prices else None
        }
