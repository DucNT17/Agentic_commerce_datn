"""
Product Comparison Artifact Generator
Generates side-by-side comparison of products
"""
from typing import Dict, Any, List, Optional
from .base import ArtifactGenerator


class ProductComparisonGenerator(ArtifactGenerator):
    """Generator for product_comparison artifact type"""
    
    kind = "product_comparison"
    
    # Standard comparison fields
    COMPARISON_FIELDS = [
        ("price", "Giá"),
        ("brand", "Thương hiệu"),
        ("rating", "Đánh giá"),
        ("ram", "RAM"),
        ("storage", "Bộ nhớ"),
        ("screen_size", "Màn hình"),
        ("cpu", "CPU"),
        ("battery", "Pin"),
    ]
    
    def generate_content(self, data: Dict[str, Any]) -> str:
        """Generate markdown comparison table"""
        products = data.get("products", [])
        
        if len(products) < 2:
            return "# ⚖️ So Sánh Sản Phẩm\n\n*Cần ít nhất 2 sản phẩm để so sánh.*"
        
        lines = [
            "# ⚖️ So Sánh Sản Phẩm",
            ""
        ]
        
        # Build comparison table header
        header = "| Thông số |"
        separator = "|----------|"
        
        for p in products[:4]:  # Max 4 products
            name = p.get("name", "N/A")[:20]
            header += f" {name} |"
            separator += "----------|"
        
        lines.append(header)
        lines.append(separator)
        
        # Compare each field
        winners = {}
        
        for field_key, field_name in self.COMPARISON_FIELDS:
            row = f"| **{field_name}** |"
            
            values = []
            for p in products[:4]:
                if field_key == "price":
                    val = p.get("price", 0)
                    values.append((val, self.format_price(val)))
                elif field_key == "rating":
                    val = p.get("rating") or 0
                    values.append((val, self.format_rating(p.get("rating"))))
                else:
                    # Check in specs
                    specs = p.get("specifications", {}) or {}
                    val = specs.get(field_key) or p.get(field_key, "N/A")
                    values.append((str(val), str(val)))
            
            # Determine winner for numeric fields
            if field_key == "price":
                # Lower is better
                min_idx = min(range(len(values)), key=lambda i: values[i][0] if values[i][0] > 0 else float('inf'))
                winners[field_key] = min_idx
            elif field_key == "rating":
                # Higher is better
                max_idx = max(range(len(values)), key=lambda i: values[i][0])
                if values[max_idx][0] > 0:
                    winners[field_key] = max_idx
            
            # Build row with winner indicator
            for i, (_, display) in enumerate(values):
                if winners.get(field_key) == i:
                    row += f" **{display}** ✓ |"
                else:
                    row += f" {display} |"
            
            lines.append(row)
        
        # Overall recommendation
        lines.extend([
            "",
            "## 🏆 Kết Luận",
            ""
        ])
        
        # Count wins
        win_counts = {}
        for field, winner_idx in winners.items():
            win_counts[winner_idx] = win_counts.get(winner_idx, 0) + 1
        
        if win_counts:
            overall_winner = max(win_counts, key=win_counts.get)
            winner_product = products[overall_winner]
            lines.append(f"**Đề xuất:** {winner_product.get('name', 'N/A')}")
            lines.append(f"- Chiến thắng ở {win_counts[overall_winner]} tiêu chí")
        
        return "\n".join(lines)
    
    def generate_metadata(self, data: Dict[str, Any]) -> Dict[str, Any]:
        """Generate metadata for comparison"""
        products = data.get("products", [])
        
        return {
            "products": [
                {
                    "id": p.get("id"),
                    "name": p.get("name"),
                    "price": float(p.get("price", 0)),
                    "source": p.get("source")
                }
                for p in products[:4]
            ],
            "comparison_fields": [f[0] for f in self.COMPARISON_FIELDS],
            "overall_winner": data.get("winner"),
            "recommendation": data.get("recommendation")
        }
