# app/graph/workflow.py
"""
LangGraph Workflow Definition cho hệ thống Multi-Agent Shopping Assistant.

File này định nghĩa luồng xử lý chính của hệ thống, bao gồm:
1. Định nghĩa các nodes (agents)
2. Định nghĩa các edges (kết nối giữa các agents)
3. Điều kiện routing (conditional edges)
4. Compile graph thành executable workflow

Luồng chính:
    User Input -> Manager -> Planner -> DataAgent -> BuyerAgent -> Response
                    ^                                     |
                    |_____________________________________|
                              (nếu cần xử lý yêu cầu mới)
"""

import re
from typing import Literal, Dict, Any
from langgraph.graph import StateGraph, START, END
from langchain_core.messages import HumanMessage, AIMessage
from loguru import logger

from app.graph.activity import emit_activity
from app.graph.state import AgentState
from app.agents.planner_agent import analyze_intent_and_plan, planner_node
from app.agents.data_agent import data_node
from app.agents.buyer_agent import buyer_node
from app.agents.critic_agent import critic_node
from app.config import llm
from app.config.config import extract_text_content

_FAST_GREETING_RE = re.compile(
    r"^\s*(xin\s*chào|chào(\s+bạn|\s+em|\s+anh|\s+chị|\s+bot|\s+shop)?|hello|hi|hey|alo|bạn\s+là\s+ai|bạn\s+làm\s+(được\s+)?gì\??)\s*[!.?]*\s*$",
    re.IGNORECASE,
)


def is_fast_greeting(text: str) -> bool:
    """Zero-latency fast-path for unambiguous short greetings."""
    return bool(_FAST_GREETING_RE.match((text or "").strip()))


# ==============================================================================
# 1. MANAGER NODE - Điều phối luồng xử lý
# ==============================================================================

def manager_node(state: AgentState) -> Dict[str, Any]:
    """
    Node Điều phối (Manager/Orchestrator):
    
    Nhiệm vụ:
    1. Phân tích tin nhắn đầu vào của người dùng
    2. Xác định agent tiếp theo cần gọi
    3. Xử lý các trường hợp đặc biệt (greeting, out-of-scope, etc.)
    
    Returns:
        Dict cập nhật state với next_agent_to_call
    """
    logger.info("---NODE: MANAGER---")
    
    messages = state.get("messages", [])
    report_generated = state.get("report_generated", False)
    
    if not messages:
        logger.info(">>> Manager: Không có messages, kết thúc.")
        return {"next_agent_to_call": "end"}
    
    # Lấy tin nhắn cuối cùng
    last_message = messages[-1]
    user_input = last_message.content if hasattr(last_message, 'content') else str(last_message)
    
    # Nếu đã có báo cáo -> chuyển thẳng đến buyer để xử lý follow-up
    if report_generated:
        product_list = state.get("product_list", [])
        product_count = len(product_list) if product_list else 0
        logger.info(f">>> Manager: report_generated=True, product_count={product_count}")
        logger.info(f">>> Manager: Chuyển đến Buyer để xử lý follow-up cho: {user_input[:80]}...")
        emit_activity(
            "manager",
            "Phân tích ngữ cảnh câu hỏi tiếp theo",
            status="done",
            kind="agent",
            detail=f"Đang sử dụng {product_count} sản phẩm từ báo cáo trước",
        )
        return {
            "next_agent_to_call": "buyer",
            "user_request": user_input
        }
    
    # Fast-path greeting (0 LLM calls, < 1ms)
    if is_fast_greeting(user_input):
        emit_activity(
            "manager",
            "Phân tích ý định yêu cầu",
            status="done",
            kind="agent",
            detail="Chào hỏi (nhận diện nhanh)",
        )
        greeting_response = _generate_greeting_response(user_input)
        return {
            "next_agent_to_call": "end",
            "messages": [AIMessage(content=greeting_response)],
            "intent_level": 1,
        }

    emit_activity(
        "manager",
        "Phân tích ý định & lập kế hoạch tìm kiếm",
        status="running",
        kind="agent",
    )
    # Single-shot combined Manager + Planner LLM call (saves 1 full round-trip!)
    combined = analyze_intent_and_plan(user_input)
    intent = combined.intent
    plan_dict = combined.plan.model_dump() if combined.plan is not None else None
    logger.info(">>> Manager: Intent={} has_plan={}", intent, bool(plan_dict))
    intent_labels = {
        "shopping_report": "Tư vấn & lập báo cáo mua sắm",
        "product_comparison": "So sánh trực tiếp sản phẩm",
        "greeting": "Chào hỏi",
        "out_of_scope": "Ngoài phạm vi mua sắm điện tử",
        "unknown": "Tư vấn mua sắm tổng quát",
    }
    emit_activity(
        "manager",
        "Phân tích ý định & lập kế hoạch tìm kiếm",
        status="done",
        kind="agent",
        detail=intent_labels.get(intent, intent),
    )
    
    if intent == "shopping_report":
        # Mức 3: Tìm kiếm theo tiêu chí -> Tạo báo cáo đầy đủ
        logger.info(">>> Manager: Mức 3 - Shopping Report. Chuyển đến Planner.")
        return {
            "next_agent_to_call": "planner",
            "user_request": user_input,
            "plan": plan_dict,
            "intent_level": 3
        }
    elif intent == "product_comparison":
        # Mức 2: So sánh sản phẩm cụ thể -> So sánh trực tiếp
        logger.info(">>> Manager: Mức 2 - Product Comparison. Chuyển đến Planner.")
        return {
            "next_agent_to_call": "planner",
            "user_request": user_input,
            "plan": plan_dict,
            "intent_level": 2
        }
    elif intent == "greeting":
        # Mức 1: Chào hỏi -> Trả lời trực tiếp và kết thúc
        logger.info(">>> Manager: Mức 1 - Greeting. Trả lời ngắn gọn.")
        greeting_response = _generate_greeting_response(user_input)
        return {
            "next_agent_to_call": "end",
            "messages": [AIMessage(content=greeting_response)],
            "intent_level": 1
        }
    elif intent == "out_of_scope":
        # Ngoài phạm vi -> Từ chối lịch sự
        decline_response = _generate_decline_response(user_input)
        return {
            "next_agent_to_call": "end",
            "messages": [AIMessage(content=decline_response)]
        }
    else:
        # Mặc định -> Planner (xử lý như shopping_report)
        logger.info(">>> Manager: Unknown intent, mặc định xử lý như Shopping Report.")
        return {
            "next_agent_to_call": "planner",
            "user_request": user_input,
            "plan": plan_dict,
            "intent_level": 3
        }


def _analyze_user_intent(user_input: str) -> Literal["shopping_report", "product_comparison", "greeting", "out_of_scope", "unknown"]:
    """
    Phân tích intent của người dùng sử dụng LLM.
    
    Returns:
        Một trong các giá trị: 
        - shopping_report: Tìm kiếm sản phẩm theo tiêu chí (tạo báo cáo đầy đủ)
        - product_comparison: So sánh sản phẩm cụ thể (so sánh trực tiếp)
        - greeting: Chào hỏi đơn giản
        - out_of_scope: Ngoài phạm vi hỗ trợ
        - unknown: Không rõ ý định
    """
    prompt = f"""Phân tích câu sau và xác định ý định của người dùng.

Câu: "{user_input}"

Trả về DUY NHẤT một trong các giá trị sau:
- "greeting": Chào hỏi, hỏi thăm đơn giản (xin chào, hello, bạn là ai, bạn làm gì được những gì)
- "product_comparison": Người dùng muốn SO SÁNH TRỰC TIẾP các sản phẩm CỤ THỂ đã được ĐỀ CẬP TÊN RÕ RÀNG (ít nhất 2 sản phẩm).
  Ví dụ: "So sánh iPhone 15 và Samsung S24", "iPhone 15 hay Galaxy S24 tốt hơn?", "Nên mua MacBook Air hay Dell XPS?"
- "shopping_report": Người dùng muốn TÌM KIẾM sản phẩm theo TIÊU CHÍ (giá, đặc trưng, thương hiệu, mục đích sử dụng).
  Ví dụ: "Tìm điện thoại dưới 20 triệu", "Laptop gaming cho sinh viên", "Điện thoại pin tốt", "MacBook nào tốt nhất?"
- "out_of_scope": Yêu cầu không liên quan đến mua sắm điện tử (hỏi thời tiết, làm bài tập, code, etc.)
- "unknown": Không rõ ý định

LƯU Ý QUAN TRỌNG:
- "product_comparison" CHỈ khi có TÊN CỤ THỂ của 2+ sản phẩm để so sánh
- Nếu chỉ hỏi về 1 sản phẩm (VD: "iPhone 15 có tốt không?") -> "shopping_report"
- Nếu hỏi chung (VD: "điện thoại nào tốt?") -> "shopping_report"

Chỉ trả về một từ, không giải thích."""

    response = llm.invoke(prompt)
    result = extract_text_content(response.content).strip().lower().replace('"', '').replace("'", "")
    
    valid_intents = ["shopping_report", "product_comparison", "greeting", "out_of_scope", "unknown"]
    return result if result in valid_intents else "unknown"


def _generate_greeting_response(user_input: str) -> str:
    """Tạo câu trả lời cho greeting."""
    return """Xin chào! 👋 

Tôi là **Trợ lý Mua sắm AI** - chuyên gia tư vấn sản phẩm điện tử.

Tôi có thể giúp bạn:
- 🔍 **Tìm kiếm** điện thoại, laptop phù hợp với nhu cầu
- 📊 **So sánh** các sản phẩm để đưa ra lựa chọn tốt nhất
- 💡 **Tư vấn** dựa trên ngân sách và yêu cầu cụ thể

**Ví dụ**: "Tìm laptop gaming dưới 25 triệu" hoặc "So sánh iPhone 15 và Samsung S24"

Bạn cần tìm sản phẩm gì ạ?"""


def _generate_decline_response(user_input: str) -> str:
    """Tạo câu từ chối lịch sự cho yêu cầu ngoài phạm vi."""
    return """Xin lỗi, tôi là **Trợ lý Mua sắm AI** chuyên về sản phẩm điện tử.

Tôi chỉ có thể hỗ trợ:
- 📱 Tìm kiếm và so sánh **điện thoại**
- 💻 Tìm kiếm và so sánh **laptop, máy tính**

Nếu bạn cần tìm sản phẩm điện tử, hãy cho tôi biết yêu cầu cụ thể nhé!

**Ví dụ**: "Tìm điện thoại Samsung dưới 10 triệu" hoặc "Laptop cho sinh viên"."""


# ==============================================================================
# 2. ROUTING FUNCTIONS - Điều hướng giữa các nodes
# ==============================================================================

def route_after_manager(state: AgentState) -> Literal["planner", "buyer", "end"]:
    """
    Router sau Manager node.
    Xác định node tiếp theo dựa trên next_agent_to_call.
    """
    next_agent = state.get("next_agent_to_call", "end")
    logger.info(f">>> Routing after Manager: next_agent = {next_agent}")
    
    if next_agent == "planner":
        return "planner"
    elif next_agent == "buyer":
        return "buyer"
    else:
        return "end"


def route_after_buyer(state: AgentState) -> Literal["manager", "critic", "end"]:
    """
    Router sau Buyer node.
    - Nếu buyer yêu cầu tìm kiếm mới -> quay về manager.
    - Nếu có product_list & báo cáo -> chạy Critic kiểm định độ trung thực trước khi kết thúc.
    - Ngược lại -> kết thúc ngay.
    """
    next_agent = state.get("next_agent", "")
    logger.info(f">>> Routing after Buyer: next_agent = {next_agent}")
    
    if next_agent == "manager":
        return "manager"
    if state.get("product_list") and state.get("final_report"):
        return "critic"
    return "end"


# ==============================================================================
# 3. BUILD GRAPH - Xây dựng đồ thị LangGraph
# ==============================================================================

def build_shopping_graph() -> StateGraph:
    """
    Xây dựng và trả về đồ thị LangGraph cho hệ thống Shopping Assistant.
    
    Cấu trúc đồ thị:
    
        START
          |
          v
       [Manager] -----> [END] (greeting/out_of_scope)
          |
          v
       [Planner]
          |
          v
       [DataAgent]
          |
          v
        [Buyer] -----> [END] (normal flow)
          |
          +---------> [Manager] (new query request)
    
    Returns:
        StateGraph đã được định nghĩa với nodes và edges
    """
    # Khởi tạo graph với AgentState
    graph = StateGraph(AgentState)
    
    # === Thêm các Nodes ===
    graph.add_node("manager", manager_node)
    graph.add_node("planner", planner_node)
    graph.add_node("data_agent", data_node)
    graph.add_node("buyer", buyer_node)
    graph.add_node("critic", critic_node)
    
    # === Thêm các Edges ===
    
    # 1. Entry point: START -> Manager
    graph.add_edge(START, "manager")
    
    # 2. Manager -> (conditional) Planner/Buyer/END
    graph.add_conditional_edges(
        "manager",
        route_after_manager,
        {
            "planner": "planner",
            "buyer": "buyer",
            "end": END
        }
    )
    
    # 3. Planner -> DataAgent (luôn luôn)
    graph.add_edge("planner", "data_agent")
    
    # 4. DataAgent -> Buyer (luôn luôn)
    graph.add_edge("data_agent", "buyer")
    
    # 5. Buyer -> (conditional) Manager/Critic/END
    graph.add_conditional_edges(
        "buyer",
        route_after_buyer,
        {
            "manager": "manager",
            "critic": "critic",
            "end": END
        }
    )

    # 6. Critic -> END
    graph.add_edge("critic", END)
    
    return graph


def compile_graph():
    """
    Compile graph thành executable workflow.
    
    Returns:
        CompiledStateGraph có thể invoke với input state
    """
    graph = build_shopping_graph()
    return graph.compile()


# ==============================================================================
# 4. HELPER FUNCTIONS - Các hàm tiện ích
# ==============================================================================

def create_initial_state(user_message: str) -> AgentState:
    """
    Tạo state ban đầu từ tin nhắn người dùng.
    
    Args:
        user_message: Tin nhắn đầu vào của người dùng
        
    Returns:
        AgentState đã được khởi tạo
    """
    return {
        "messages": [HumanMessage(content=user_message)],
        "user_request": user_message,
        "plan": None,
        "product_list": None,
        "final_report": None,
        "critique": None,
        "report_generated": False,
        "next_agent_to_call": None,
        "next_agent": None,
        "previous_agent": None,
        "intent_level": None,
        "relaxation_notes": [],
        "scored_products": None,
        "scoring_weights": None,
        "scoring_profile_label": None,
        "grounding_report": None,
        "user_preferences": None,
    }


def run_shopping_assistant(user_message: str) -> str:
    """
    Hàm tiện ích để chạy toàn bộ workflow với một tin nhắn.
    
    Args:
        user_message: Tin nhắn của người dùng
        
    Returns:
        Nội dung response cuối cùng
    """
    # Compile graph
    app = compile_graph()
    
    # Tạo initial state
    initial_state = create_initial_state(user_message)
    
    # Invoke graph
    final_state = app.invoke(initial_state)
    
    # Lấy response cuối cùng
    if final_state.get("messages"):
        last_message = final_state["messages"][-1]
        return extract_text_content(last_message.content) if hasattr(last_message, 'content') else str(last_message)
    
    return "Xin lỗi, đã có lỗi xảy ra trong quá trình xử lý."


# ==============================================================================
# 5. EXPORTS
# ==============================================================================

# Export compiled graph để sử dụng trong API
shopping_graph = compile_graph()

__all__ = [
    "shopping_graph",
    "build_shopping_graph", 
    "compile_graph",
    "create_initial_state",
    "run_shopping_assistant",
    "manager_node"
]
