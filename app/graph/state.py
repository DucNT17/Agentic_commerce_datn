# app/graph/state.py
"""
Định nghĩa State cho hệ thống Multi-Agent Shopping Assistant.

AgentState là "bảng trắng" (whiteboard) chung được chia sẻ giữa tất cả các agents.
Mỗi agent đọc dữ liệu cần thiết từ state và ghi kết quả của mình vào state.
"""

from typing import List, TypedDict, Annotated, Optional, Dict, Any
from langchain_core.messages import BaseMessage
import operator
from app.schemas.product import ProductRuntime


class AgentState(TypedDict):
    """
    Trạng thái toàn cục (Global State) của hệ thống Agentic AI Hỗ trợ Mua sắm.
    
    Nó đóng vai trò là "bộ nhớ chung" hay "bảng trắng" (whiteboard) 
    được chia sẻ và cập nhật bởi tất cả các agent (nodes) trong đồ thị.
    
    Attributes:
        messages: Lịch sử hội thoại (operator.add để nối thêm, không ghi đè)
        user_request: Yêu cầu gốc của người dùng
        plan: Kế hoạch từ PlannerAgent
        product_list: Danh sách sản phẩm từ DataAgent
        final_report: Báo cáo cuối cùng từ BuyerAgent
        report_generated: Flag đánh dấu đã tạo báo cáo lần đầu
        critique: Ý kiến phản biện từ CriticAgent (tùy chọn)
        next_agent_to_call: Agent tiếp theo cần gọi (dùng cho Manager)
        next_agent: Agent tiếp theo (dùng cho routing sau Buyer)
        previous_agent: Agent vừa xử lý xong (để debug/tracking)
    """

    # =========================================================================
    # 1. QUẢN LÝ HỘI THOẠI
    # =========================================================================
    
    # Lịch sử chat (input của user và output của agent)
    # operator.add đảm bảo các tin nhắn mới được NỐI vào list, thay vì GHI ĐÈ.
    messages: Annotated[List[BaseMessage], operator.add]

    # =========================================================================
    # 2. INPUT NGƯỜI DÙNG
    # =========================================================================
    
    # Yêu cầu bằng ngôn ngữ tự nhiên cuối cùng của người dùng
    user_request: str

    # =========================================================================
    # 3. KẾT QUẢ TỪ CÁC AGENTS
    # =========================================================================
    
    # Từ PlannerAgent: Bản kế hoạch chi tiết (dạng dict)
    plan: Optional[Dict[str, Any]]
    
    # Từ DataAgent: Danh sách sản phẩm đã được chuẩn hóa
    product_list: Optional[List[ProductRuntime]]
    
    # Từ BuyerAgent: Báo cáo cuối cùng (dạng Markdown)
    final_report: Optional[str]
    
    # Flag: Đã tạo báo cáo lần đầu chưa?
    # Quan trọng để BuyerAgent biết xử lý theo mode nào (initial vs follow-up)
    report_generated: Optional[bool]

    # =========================================================================
    # 4. ĐIỀU HƯỚNG VÀ TRACKING
    # =========================================================================
    
    # Từ CriticAgent (tùy chọn): Ý kiến phản biện hoặc yêu cầu sửa đổi
    critique: Optional[str]
    
    # Dùng cho Manager node: Quyết định agent tiếp theo
    # Ví dụ: 'planner', 'buyer', 'end'
    next_agent_to_call: Optional[str]
    
    # Dùng cho routing sau Buyer: Chuyển về manager nếu cần
    # Ví dụ: 'manager' (khi user yêu cầu tìm kiếm mới)
    next_agent: Optional[str]
    
    # Tracking: Agent vừa xử lý xong (để debug)
    previous_agent: Optional[str]
    
    # Mức intent của người dùng:
    # - 1: greeting/simple Q&A -> trả lời ngắn gọn
    # - 2: product_comparison -> so sánh sản phẩm cụ thể
    # - 3: shopping_report -> tạo báo cáo đầy đủ theo tiêu chí
    intent_level: Optional[int]

    # Ghi chú nới lỏng truy vấn khi DataAgent tự động mở rộng bộ lọc (Self-Correction)
    relaxation_notes: Optional[List[str]]

    # Điểm chấm tiêu chí & cấu hình trọng số hiện hành (dùng cho follow-up re-ranking & Critic)
    scored_products: Optional[List[Dict[str, Any]]]
    scoring_weights: Optional[Dict[str, float]]
    scoring_profile_label: Optional[str]

    # Báo cáo kiểm định độ trung thực (Grounding / Factuality Critic)
    grounding_report: Optional[Dict[str, Any]]

    # Hồ sơ cá nhân hóa mua sắm dài hạn của người dùng (UserPreference)
    user_preferences: Optional[Dict[str, Any]]