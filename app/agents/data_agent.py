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
    # eBay cần một chuỗi từ khóa tổng hợp (keywords string)
    # Chiến lược: Kết hợp Brand + Category + General Keywords + Spec Keywords
    keywords_parts = []
    if plan.get("brand"):
        keywords_parts.append(plan.get("brand"))
    if plan.get("general_keywords"):
        keywords_parts.extend(plan.get("general_keywords"))
    if plan.get("spec_keywords"):
        keywords_parts.extend(plan.get("spec_keywords"))
    if plan.get("category"):
        keywords_parts.append(plan.get("category")) # Ví dụ: thêm "Laptop" vào cuối
    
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
    print(f">>> Data Node: Đang gọi eBay API Tool (Keywords: {ebay_keywords})...")
    try:
        if ebay_keywords.strip():
            ebay_json_str = query_ebay_api_tool.invoke({
                "keywords": ebay_keywords,
                "min_price_usd": min_price_usd,
                "max_price_usd": max_price_usd
            })
            ebay_data = json.loads(ebay_json_str)
        else:
            ebay_data = []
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
