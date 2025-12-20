"""
Product Report Artifact Generator
Generates detailed product report with table format
"""
from typing import Dict, Any, List, Optional
from .base import ArtifactGenerator


class ProductReportGenerator(ArtifactGenerator):
    """Generator for product_report artifact type"""
    
    kind = "product_report"
    
    def generate_content(self, data: Dict[str, Any]) -> str:
        """Generate markdown content for product report"""
        query = data.get("query", "Tìm kiếm sản phẩm")
        products = data.get("products", [])
        total_count = len(products)
        
        # Build markdown content
        lines = [
            f"# 🛒 Báo Cáo Sản Phẩm",
            f"",
            f"**Tìm kiếm:** {query}",
            f"**Số lượng:** {total_count} sản phẩm",
            f"",
            f"---",
            f""
        ]
        
        if not products:
            lines.append("*Không tìm thấy sản phẩm phù hợp.*")
            return "\n".join(lines)
        
        # Product table
        lines.append("| # | Sản Phẩm | Giá | Đánh Giá | Nguồn |")
        lines.append("|---|----------|-----|----------|-------|")
        
        for i, product in enumerate(products[:10], 1):
            name = product.get("name", "N/A")[:40]
            if len(product.get("name", "")) > 40:
                name += "..."
            
            price = self.format_price(product.get("price", 0))
            rating = self.format_rating(product.get("rating"))
            source = product.get("source", "N/A")
            
            lines.append(f"| {i} | {name} | {price} | {rating} | {source} |")
        
        if total_count > 10:
            lines.append(f"")
            lines.append(f"*...và {total_count - 10} sản phẩm khác*")
        
        # Top picks section
        lines.extend([
            "",
            "## 💡 Gợi Ý",
            ""
        ])
        
        if products:
            best = products[0]
            lines.append(f"**Đề xuất:** {best.get('name', 'N/A')} - {self.format_price(best.get('price', 0))}")
        
        return "\n".join(lines)
    
    def generate_metadata(self, data: Dict[str, Any]) -> Dict[str, Any]:
        """Generate metadata for product report"""
        products = data.get("products", [])
        
        return {
            "query": data.get("query", ""),
            "total_count": len(products),
            "products": [
                {
                    "id": p.get("id"),
                    "name": p.get("name"),
                    "price": float(p.get("price", 0)),
                    "source": p.get("source"),
                    "rating": p.get("rating"),
                    "url": p.get("url")
                }
                for p in products[:10]
            ],
            "filters": data.get("filters", {})
        }
