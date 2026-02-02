import json

from langchain_core.prompts import ChatPromptTemplate
from pydantic import BaseModel, Field
from typing import Literal, List, Optional, Dict, Any
from app.graph.state import AgentState
from app.schemas.product import ProductRuntime
from app.tools.product_tools import query_local_database_tool, query_ebay_api_tool

def data_node(state: AgentState) -> Dict[str, Any]:
    """
    Node Thu thập Dữ liệu (DataAgent):
    
    Nhiệm vụ:
    1. Đọc bản kế hoạch 'plan' từ state.
    2. Chuẩn bị tham số và gọi song song (hoặc tuần tự) 2 tool:
       - query_local_database_tool (Postgres)
       - query_ebay_api_tool (eBay API)
    3. Parse kết quả JSON từ tool -> Python List.
    4. Chuyển đổi thành đối tượng ProductRuntime.
    5. Cập nhật 'product_list' vào state.
    """
    print("---NODE: DATA AGENT---")
    
    # 1. Lấy kế hoạch từ State
    plan = state.get("plan")
    
    if not plan:
        print(">>> Data Node: Không tìm thấy kế hoạch (plan). Bỏ qua.")
        return {"product_list": []}

    print(f"Plan nhận được: {plan}")

    # 2. Chuẩn bị tham số cho Local Tool (Postgres)
    # Mapping từ fields của 'plan' sang arguments của 'query_local_database_tool'
    local_args = {
        "category": plan.get("category"),
        "min_price": plan.get("min_price"),
        "max_price": plan.get("max_price"),
        "brand": plan.get("brand"),
        "name_keywords": plan.get("name_keywords"),  # THÊM DÒNG NÀY - Fix bug thiếu name_keywords
        "spec_keywords": plan.get("spec_keywords")
    }

    # 3. Chuẩn bị tham số cho eBay Tool (API)
    # eBay cần một chuỗi từ khóa tiếng Anh (marketplace quốc tế)
    
    # Mapping category tiếng Việt -> tiếng Anh cho eBay
    category_mapping = {
        "Điện thoại Smartphone": "Smartphone",
        "Điện thoại": "Smartphone",
        "Smartphone": "Smartphone",
        "Máy tính Laptop": "Laptop",
        "Laptop": "Laptop",
        "Máy tính": "Computer",
        "Máy tính để bàn": "Desktop Computer",
        "Tablet": "Tablet",
        "Máy tính bảng": "Tablet",
        "Tai nghe": "Headphones",
        "Đồng hồ thông minh": "Smartwatch",
        "Phụ kiện": "Accessories"
    }
    
    # Chiến lược: Kết hợp Brand + Name Keywords + Spec Keywords + Category (English)
    # LƯU Ý: KHÔNG thêm general_keywords vì chúng thường là tiếng Việt (ví dụ: "chụp ảnh", "chơi game")
    # và không phù hợp với eBay (marketplace tiếng Anh)
    keywords_parts = []
    
    # Thêm brand (thường đã là tiếng Anh)
    if plan.get("brand"):
        keywords_parts.append(plan.get("brand"))
    
    # Thêm name_keywords (quan trọng nhất - tên sản phẩm cụ thể)
    if plan.get("name_keywords"):
        keywords_parts.extend(plan.get("name_keywords"))
    
    # KHÔNG thêm general_keywords vào eBay (chúng thường là tiếng Việt)
    # general_keywords sẽ chỉ được sử dụng cho Local DB search (Tiki, Shopee)
    
    # Thêm spec_keywords (thông số kỹ thuật - thường là tiếng Anh như "RTX 4060", "16GB RAM")
    if plan.get("spec_keywords"):
        keywords_parts.extend(plan.get("spec_keywords"))
    
    # Thêm category (đã dịch sang tiếng Anh)
    if plan.get("category"):
        category_en = category_mapping.get(plan.get("category"), plan.get("category"))
        keywords_parts.append(category_en)
    
    ebay_keywords = " ".join(keywords_parts)
    
    # Quy đổi giá VND sang USD cho eBay (Giả sử tỷ giá 25,000)
    min_price_usd = int(plan["min_price"] / 25000) if plan.get("min_price") else None
    max_price_usd = int(plan["max_price"] / 25000) if plan.get("max_price") else None

    # 4. Thực thi các Tool
    # Lưu ý: Các hàm được decorator @tool trả về JSON String
    
    # --- Gọi Local DB ---
    print(">>> Data Node: Đang gọi Local DB Tool...")
    try:
        # Gọi trực tiếp hàm Python của tool
        local_json_str = query_local_database_tool.invoke(local_args)
        local_data = json.loads(local_json_str)
    except Exception as e:
        print(f"Lỗi khi gọi Local DB: {e}")
        local_data = []

    # --- Gọi eBay API ---
    # Nếu có nhiều name_keywords (so sánh nhiều sản phẩm), tìm kiếm riêng từng sản phẩm
    ebay_data = []
    
    name_keywords = plan.get("name_keywords", [])
    
    if name_keywords and len(name_keywords) >= 1:
        # Tìm kiếm riêng từng sản phẩm trong name_keywords
        for keyword in name_keywords:
            # Tạo search query cho từng sản phẩm
            search_query = keyword
            if plan.get("brand"):
                search_query = f"{plan.get('brand')} {keyword}"
            
            print(f">>> Data Node: Đang gọi eBay API Tool (Keywords: {search_query})...")
            try:
                ebay_json_str = query_ebay_api_tool.invoke({
                    "keywords": search_query,
                    "min_price_usd": min_price_usd,
                    "max_price_usd": max_price_usd
                })
                result = json.loads(ebay_json_str)
                if isinstance(result, list):
                    ebay_data.extend(result[:5])  # Lấy tối đa 5 sản phẩm mỗi keyword
                elif isinstance(result, dict) and not result.get("error"):
                    ebay_data.append(result)
            except Exception as e:
                print(f"Lỗi khi gọi eBay API cho '{keyword}': {e}")
    else:
        # Tìm kiếm tổng hợp nếu không có name_keywords cụ thể
        print(f">>> Data Node: Đang gọi eBay API Tool (Keywords: {ebay_keywords})...")
        try:
            if ebay_keywords.strip():
                ebay_json_str = query_ebay_api_tool.invoke({
                    "keywords": ebay_keywords,
                    "min_price_usd": min_price_usd,
                    "max_price_usd": max_price_usd
                })
                result = json.loads(ebay_json_str)
                if isinstance(result, list):
                    ebay_data = result
                elif isinstance(result, dict) and not result.get("error"):
                    ebay_data = [result]
        except Exception as e:
            print(f"Lỗi khi gọi eBay API: {e}")
            ebay_data = []

    # 5. Hợp nhất và Chuẩn hóa dữ liệu
    # Chuyển đổi list of dicts -> list of ProductRuntime objects
    final_product_list: List[ProductRuntime] = []

    # Xử lý dữ liệu Local
    for item in local_data:
        if isinstance(item, dict) and not item.get("error"):
            try:
                # **item giải nén dict thành các tham số cho constructor
                final_product_list.append(ProductRuntime(**item))
            except Exception as e:
                print(f"Lỗi parse item Local: {e}")

    # Xử lý dữ liệu eBay
    for item in ebay_data:
        if isinstance(item, dict) and not item.get("error"):
            try:
                final_product_list.append(ProductRuntime(**item))
            except Exception as e:
                print(f"Lỗi parse item eBay: {e}")

    print(f"---NODE: DATA AGENT HOÀN THÀNH. Tổng sản phẩm tìm thấy: {len(final_product_list)}---")

    # 6. Trả về kết quả cập nhật State
    return {
        "product_list": final_product_list
    }
