"""
Shopping List Artifact Generator
Generates shopping list with items and total price
"""
from typing import Dict, Any, List, Optional
from datetime import datetime
from .base import ArtifactGenerator


class ShoppingListGenerator(ArtifactGenerator):
    """Generator for shopping_list artifact type"""
    
    kind = "shopping_list"
    
    def generate_content(self, data: Dict[str, Any]) -> str:
        """Generate markdown shopping list"""
        items = data.get("items", [])
        title = data.get("title", "Danh Sách Mua Sắm")
        notes = data.get("notes", "")
        
        # Calculate totals
        total_price = sum(
            (item.get("price", 0) * item.get("quantity", 1)) 
            for item in items
        )
        total_items = sum(item.get("quantity", 1) for item in items)
        
        lines = [
            f"# 📝 {title}",
            "",
            f"**Tổng số:** {total_items} sản phẩm",
            f"**Tổng tiền:** {self.format_price(total_price)}",
            ""
        ]
        
        if notes:
            lines.extend([
                f"> 💡 {notes}",
                ""
            ])
        
        lines.extend([
            "---",
            ""
        ])
        
        if not items:
            lines.append("*Danh sách trống. Thêm sản phẩm bằng cách nói \"Thêm [tên sản phẩm] vào danh sách\".*")
            return "\n".join(lines)
        
        # Items table
        lines.append("| # | Sản Phẩm | Đơn Giá | SL | Thành Tiền |")
        lines.append("|---|----------|---------|----|-----------:|")
        
        for i, item in enumerate(items, 1):
            name = item.get("name", "N/A")[:30]
            if len(item.get("name", "")) > 30:
                name += "..."
            
            price = item.get("price", 0)
            quantity = item.get("quantity", 1)
            subtotal = price * quantity
            
            lines.append(
                f"| {i} | {name} | {self.format_price(price)} | "
                f"{quantity} | {self.format_price(subtotal)} |"
            )
        
        # Footer with total
        lines.extend([
            "",
            "---",
            "",
            f"## 💰 Tổng Cộng: {self.format_price(total_price)}",
            ""
        ])
        
        # Links if available
        has_links = any(item.get("url") for item in items)
        if has_links:
            lines.extend([
                "### 🔗 Links",
                ""
            ])
            for item in items:
                if item.get("url"):
                    lines.append(f"- [{item.get('name', 'Link')}]({item.get('url')})")
        
        return "\n".join(lines)
    
    def generate_metadata(self, data: Dict[str, Any]) -> Dict[str, Any]:
        """Generate metadata for shopping list"""
        items = data.get("items", [])
        
        total_price = sum(
            (item.get("price", 0) * item.get("quantity", 1)) 
            for item in items
        )
        
        return {
            "items": [
                {
                    "product_id": item.get("product_id"),
                    "name": item.get("name"),
                    "price": float(item.get("price", 0)),
                    "quantity": item.get("quantity", 1),
                    "url": item.get("url"),
                    "added_at": item.get("added_at")
                }
                for item in items
            ],
            "total_price": float(total_price),
            "item_count": len(items),
            "notes": data.get("notes")
        }
    
    def add_item(self, current_data: Dict, new_item: Dict) -> Dict:
        """Helper to add item to existing list"""
        items = current_data.get("items", [])
        
        # Check if item already exists
        for existing in items:
            if existing.get("product_id") == new_item.get("product_id"):
                existing["quantity"] = existing.get("quantity", 1) + new_item.get("quantity", 1)
                return current_data
        
        # Add new item
        new_item["added_at"] = datetime.now().isoformat()
        items.append(new_item)
        current_data["items"] = items
        
        return current_data
    
    def remove_item(self, current_data: Dict, product_id: int) -> Dict:
        """Helper to remove item from list"""
        items = current_data.get("items", [])
        current_data["items"] = [i for i in items if i.get("product_id") != product_id]
        return current_data
