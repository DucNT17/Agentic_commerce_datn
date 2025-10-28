# app/graph/state.py

from typing import List, TypedDict, Annotated, Optional, Dict, Any
from langchain_core.messages import BaseMessage
import operator
from app.schemas.product import ProductRuntime

# --- Định nghĩa Trạng thái Chính của Đồ thị ---
class AgentState(TypedDict):
    """
    Trạng thái toàn cục (Global State) của hệ thống Agentic AI Hỗ trợ Mua sắm.
    
    Nó đóng vai trò là "bộ nhớ chung" hay "bảng trắng" (whiteboard) 
    được chia sẻ và cập nhật bởi tất cả các agent (nodes) trong đồ thị.
    """

    # 1. Quản lý hội thoại chung
    # messages sẽ lưu trữ toàn bộ lịch sử chat (input của user và output của agent)
    # operator.add đảm bảo các tin nhắn mới được NỐI vào list, thay vì GHI ĐÈ.
    messages: Annotated[List[BaseMessage], operator.add]

    # 2. Input gốc của người dùng
    # Lưu trữ yêu cầu bằng ngôn ngữ tự nhiên cuối cùng của người dùng
    user_request: str

    # 3. Kết quả từ PlannerAgent (Agent Lập Kế Hoạch)
    # Bản kế hoạch chi tiết (dạng dict) mà DataAgent sẽ sử dụng
    plan: Optional[Dict[str, Any]]

    # 4. Kết quả từ DataAgent (Agent Thu Thập Dữ Liệu)
    # Danh sách các đối tượng sản phẩm (từ class Product) đã được chuẩn hóa
    product_list: Optional[List[ProductRuntime]]

    # 5. Kết quả từ BuyerAgent (Agent Hỗ Trợ Mua Sắm)
    # Báo cáo cuối cùng (dạng Markdown) để trả về cho người dùng
    final_report: Optional[str]

    # 6. (Tùy chọn) Kết quả từ CriticAgent (Agent Phản Biện)
    # Lưu trữ các ý kiến phản biện hoặc yêu cầu sửa đổi
    # Ví dụ: "Kế hoạch thiếu thông số GPU", "Báo cáo so sánh chưa khách quan"
    critique: Optional[str]

    # 7. (Tùy chọn) Trường điều hướng
    # Giúp node "Orchestrator/Supervisor" quyết định bước tiếp theo một cách rõ ràng
    # Ví dụ: 'call_planner', 'call_data_agent', 'call_buyer', 'call_critic'
    next_agent_to_call: Optional[str]