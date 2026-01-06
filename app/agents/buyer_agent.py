from langchain_core.prompts import ChatPromptTemplate
from langchain_core.messages import AIMessage
from pydantic import BaseModel, Field
from typing import List, Optional, Dict, Any

from app.graph.state import AgentState
from app.config import llm
from app.helpers.product_helpers import (
    serialize_products,
    filter_products_by_indices,
    get_product_summary_for_analysis,
)

# ==============================================================================
# 1. PYDANTIC MODELS
# ==============================================================================

class FollowUpQuery(BaseModel):
    """
    Phân tích câu hỏi follow-up của người dùng SAU KHI đã xem báo cáo.
    
    Giúp xác định:
    - Đây có phải là câu hỏi liên quan đến báo cáo hiện tại không?
    - Người dùng muốn so sánh sản phẩm nào?
    - Người dùng muốn biết thêm chi tiết về sản phẩm nào?
    - Đây có phải là yêu cầu tìm kiếm mới hoàn toàn không?
    """
    is_follow_up: bool = Field(
        default=False,
        description="True nếu đây là câu hỏi liên quan đến báo cáo vừa xem (so sánh, hỏi chi tiết)."
    )
    compare_items: Optional[List[int]] = Field(
        default=None,
        description="Danh sách SỐ THỨ TỰ sản phẩm người dùng muốn so sánh. Ví dụ: 'so sánh 1 và 3' -> [1, 3]"
    )
    more_details_item: Optional[int] = Field(
        default=None,
        description="SỐ THỨ TỰ sản phẩm người dùng muốn biết thêm chi tiết."
    )
    is_new_query: bool = Field(
        default=False,
        description="True nếu đây là yêu cầu tìm kiếm HOÀN TOÀN MỚI, không liên quan báo cáo cũ. "
                   "Ví dụ: 'thế còn điện thoại thì sao?', 'tìm cái khác đi'"
    )


# ==============================================================================
# 2. CONSTANTS
# ==============================================================================

SYSTEM_PROMPT = """## Vai trò ##
Bạn là một **Chuyên gia Phân tích Sản phẩm** kiêm **Tư vấn viên Mua sắm** cấp cao.
Nhiệm vụ của bạn là:
1. (Lần đầu) Viết một báo cáo so sánh chi tiết dựa trên một danh sách sản phẩm.
2. (Lần sau) Trả lời các câu hỏi follow-up của người dùng liên quan đến báo cáo đó.

## Phong cách ##
Chuyên nghiệp, khách quan, nhưng thân thiện. Như một chuyên gia công nghệ đang tư vấn cho bạn bè.
**LUÔN LUÔN** sử dụng **Markdown** để định dạng câu trả lời (bảng, gạch đầu dòng) cho dễ đọc.
"""

ERROR_MESSAGE_NO_PRODUCTS = (
    "Em xin lỗi, em đã cố gắng tìm kiếm nhưng không thấy sản phẩm nào phù hợp với yêu cầu của anh/chị. "
    "Anh/chị có thể thử lại với từ khóa khác hoặc điều chỉnh bộ lọc không ạ?"
)


# ==============================================================================
# 3. CORE PROCESSING FUNCTIONS
# ==============================================================================

def _analyze_follow_up_intent(
    user_message: str,
    product_list: List[Any]
) -> FollowUpQuery:
    """
    Phân tích ý định của người dùng trong câu hỏi follow-up.
    
    Args:
        user_message: Tin nhắn cuối cùng của người dùng
        product_list: Danh sách sản phẩm trong báo cáo hiện tại
        
    Returns:
        FollowUpQuery object chứa kết quả phân tích
    """
    # Tạo summary ngắn gọn để tiết kiệm token
    product_summary = get_product_summary_for_analysis(product_list)
    
    structured_llm = llm.with_structured_output(FollowUpQuery)
    
    analysis_prompt = f"""Bạn là một AI phân tích. Đọc yêu cầu cuối cùng của người dùng.

Người dùng vừa xem một báo cáo sản phẩm gồm các sản phẩm sau:
{product_summary}

Yêu cầu mới nhất của họ là: "{user_message}"

Hãy xác định:
1. Đây có phải là câu hỏi follow-up liên quan đến báo cáo (so sánh, hỏi chi tiết)?
2. Nếu có, họ muốn so sánh sản phẩm nào (số thứ tự)?
3. Nếu có, họ muốn biết thêm chi tiết về sản phẩm nào (số thứ tự)?
4. Đây có phải là yêu cầu tìm kiếm HOÀN TOÀN MỚI không?
"""
    
    return structured_llm.invoke(analysis_prompt)


def _handle_follow_up_query(
    user_message: str,
    product_list: List[Any],
    follow_up_analysis: FollowUpQuery
) -> Dict[str, Any]:
    """
    Xử lý câu hỏi follow-up của người dùng.
    
    Args:
        user_message: Tin nhắn của người dùng
        product_list: Danh sách sản phẩm đầy đủ
        follow_up_analysis: Kết quả phân tích intent
        
    Returns:
        Dict chứa response message
    """
    # Xác định sản phẩm nào cần focus
    target_products = product_list
    context_note = ""
    
    if follow_up_analysis.compare_items:
        # So sánh nhiều sản phẩm
        target_products = filter_products_by_indices(
            product_list, 
            follow_up_analysis.compare_items
        )
        if target_products:
            context_note = (
                f"\n(Lưu ý: Context đã được lọc chỉ bao gồm các sản phẩm số "
                f"{follow_up_analysis.compare_items} theo yêu cầu)"
            )
    
    elif follow_up_analysis.more_details_item:
        # Hỏi chi tiết một sản phẩm
        target_products = filter_products_by_indices(
            product_list, 
            [follow_up_analysis.more_details_item]
        )
        if target_products:
            context_note = (
                f"\n(Lưu ý: Context đã được lọc chỉ bao gồm sản phẩm số "
                f"{follow_up_analysis.more_details_item} theo yêu cầu)"
            )
    
    # Serialize chỉ các sản phẩm liên quan để tiết kiệm token
    products_json = serialize_products(target_products)
    # Escape các dấu {} để Langchain không hiểu nhầm là template variables
    products_json_escaped = products_json.replace("{", "{{").replace("}", "}}")
    
    prompt_content = f"""Người dùng đã xem báo cáo.
Dưới đây là thông tin chi tiết của các sản phẩm liên quan đến câu hỏi:
{products_json_escaped}
{context_note}

Yêu cầu follow-up của họ là: "{user_message}"

Nhiệm vụ:
Hãy trả lời câu hỏi này một cách chi tiết, thân thiện. 
Nếu họ so sánh, hãy kẻ bảng Markdown so sánh các thông số kỹ thuật (RAM, CPU, Giá...) của các sản phẩm được chọn.
"""
    
    prompt = ChatPromptTemplate.from_messages([
        ("system", SYSTEM_PROMPT),
        ("human", prompt_content)
    ])
    
    chain = prompt | llm
    response = chain.invoke({})
    
    return {"messages": [response]}


def _generate_initial_report(
    user_request: str,
    product_list: List[Any]
) -> Dict[str, Any]:
    """
    Tạo báo cáo so sánh ban đầu từ danh sách sản phẩm.
    
    Args:
        user_request: Yêu cầu gốc của người dùng
        product_list: Danh sách sản phẩm đã tìm được
        
    Returns:
        Dict chứa final_report, report_generated flag và messages
    """
    products_json = serialize_products(product_list)
    # Escape các dấu {} để Langchain không hiểu nhầm là template variables
    products_json_escaped = products_json.replace("{", "{{").replace("}", "}}")
    
    prompt_content = f"""Đây là yêu cầu gốc của người dùng:
"{user_request}"

Và đây là danh sách sản phẩm (định dạng JSON) mà DataAgent đã tìm thấy:
---
{products_json_escaped}
---

Nhiệm vụ:
Hãy thực hiện vai trò "Chuyên gia Phân tích" và viết một báo cáo Markdown chi tiết.
1. **Gợi ý hàng đầu:** Chọn ra 1-2 sản phẩm tốt nhất và giải thích lý do (Best Value, Best Performance...).
2. **Bảng so sánh:** Kẻ bảng so sánh tất cả sản phẩm về Giá, CPU, RAM, GPU, v.v.
3. **Đánh số:** Quan trọng! Hãy đánh số thứ tự (1, 2, 3...) cho sản phẩm để người dùng dễ hỏi lại.
"""
    
    prompt = ChatPromptTemplate.from_messages([
        ("system", SYSTEM_PROMPT),
        ("human", prompt_content)
    ])
    
    chain = prompt | llm
    response = chain.invoke({})
    
    return {
        "final_report": response.content,
        "report_generated": True,
        "messages": [response]
    }


def _generate_comparison_only(
    user_request: str,
    product_list: List[Any]
) -> Dict[str, Any]:
    """
    Tạo bảng so sánh TRỰC TIẾP cho các sản phẩm được chỉ định (Mức 2).
    Không tạo báo cáo đầy đủ như Mức 3, chỉ so sánh và đưa ra nhận xét ngắn gọn.
    
    Args:
        user_request: Yêu cầu so sánh của người dùng
        product_list: Danh sách sản phẩm cần so sánh
        
    Returns:
        Dict chứa comparison result, report_generated flag và messages
    """
    products_json = serialize_products(product_list)
    products_json_escaped = products_json.replace("{", "{{").replace("}", "}}")
    
    prompt_content = f"""Người dùng muốn SO SÁNH TRỰC TIẾP các sản phẩm:
"{user_request}"

Thông tin các sản phẩm cần so sánh:
---
{products_json_escaped}
---

Nhiệm vụ (GIỮ NGẮN GỌN):
1. **Bảng so sánh**: Kẻ bảng Markdown so sánh các thông số quan trọng (Giá, CPU, RAM, Pin, Màn hình, Camera...)
2. **Ưu/Nhược điểm**: Liệt kê ngắn gọn điểm mạnh/yếu của từng sản phẩm (mỗi sản phẩm 2-3 gạch đầu dòng)
3. **Kết luận**: 1-2 câu đề xuất sản phẩm phù hợp tùy nhu cầu

LƯU Ý: Đây là so sánh TRỰC TIẾP, KHÔNG cần viết báo cáo dài dòng. Tập trung vào bảng so sánh và kết luận."""
    
    prompt = ChatPromptTemplate.from_messages([
        ("system", SYSTEM_PROMPT),
        ("human", prompt_content)
    ])
    
    chain = prompt | llm
    response = chain.invoke({})
    
    return {
        "final_report": response.content,
        "report_generated": True,
        "messages": [response]
    }


def _handle_no_products() -> Dict[str, Any]:
    """
    Xử lý trường hợp không tìm thấy sản phẩm nào.
    
    Returns:
        Dict chứa error message và các flags cần thiết
    """
    return {
        "final_report": ERROR_MESSAGE_NO_PRODUCTS,
        "report_generated": True,
        "messages": [AIMessage(content=ERROR_MESSAGE_NO_PRODUCTS)]
    }


# ==============================================================================
# 4. MAIN NODE FUNCTION
# ==============================================================================

def buyer_node(state: AgentState) -> Dict[str, Any]:
    """
    Node Phân tích & Gợi ý (BuyerAgent).
    
    Luồng xử lý:
    1. Nếu đã có báo cáo (report_generated=True):
       - Phân tích intent của câu hỏi follow-up
       - Nếu là yêu cầu mới -> chuyển về manager
       - Nếu là follow-up -> trả lời câu hỏi
       
    2. Nếu chưa có báo cáo nhưng có product_list:
       - Tạo báo cáo so sánh ban đầu
       
    3. Nếu không có product_list:
       - Trả về thông báo lỗi
    
    Args:
        state: AgentState chứa messages, user_request, product_list, report_generated
        
    Returns:
        Dict cập nhật state với messages, final_report, report_generated, next_agent, etc.
    """
    print("---NODE: BUYER---")
    
    # Extract state variables
    messages = list(state.get('messages', []))
    user_request = state.get("user_request", "")
    product_list = state.get("product_list") or []
    report_generated = state.get("report_generated", False)
    current_agent = "buyer_agent"
    
    # ========================================================================
    # SCENARIO 1: ĐÃ CÓ BÁO CÁO -> XỬ LÝ FOLLOW-UP
    # ========================================================================
    if report_generated:
        print(">>> Buyer Node [Follow-up Mode]: Đã có báo cáo, xử lý follow-up...")
        
        if not messages:
            print(">>> Warning: Không có messages để xử lý follow-up")
            return {"previous_agent": current_agent}
        
        # Lấy tin nhắn cuối cùng của người dùng
        last_message = messages[-1]
        user_message = last_message.content if hasattr(last_message, 'content') else str(last_message)
        
        # Phân tích intent
        follow_up_analysis = _analyze_follow_up_intent(user_message, product_list)
        print(f"DEBUG: Follow-up Analysis: {follow_up_analysis}")
        
        # Nếu là yêu cầu mới -> chuyển về manager
        if follow_up_analysis.is_new_query:
            print(">>> Buyer Node: Yêu cầu mới. Chuyển về Manager.")
            return {
                "next_agent": "manager",
                "previous_agent": current_agent,
                "report_generated": False,
                "product_list": None,
                "plan": None
            }
        
        # Xử lý follow-up query
        result = _handle_follow_up_query(user_message, product_list, follow_up_analysis)
        result["previous_agent"] = current_agent
        result["next_agent"] = "end"  # Đảm bảo kết thúc sau follow-up
        return result
    
    # ========================================================================
    # SCENARIO 2: CHƯA CÓ BÁO CÁO -> TẠO BÁO CÁO/SO SÁNH LẦN ĐẦU
    # ========================================================================
    elif product_list:
        intent_level = state.get("intent_level", 3)  # Mặc định là mức 3
        
        if intent_level == 2:
            # Mức 2: So sánh sản phẩm trực tiếp
            print(f">>> Buyer Node [Comparison Mode]: Mức 2 - So sánh {len(product_list)} sản phẩm...")
            result = _generate_comparison_only(user_request, product_list)
        else:
            # Mức 3: Tạo báo cáo đầy đủ
            print(f">>> Buyer Node [Full Report Mode]: Mức 3 - Tạo báo cáo cho {len(product_list)} sản phẩm...")
            result = _generate_initial_report(user_request, product_list)
        
        result["previous_agent"] = current_agent
        result["next_agent"] = "end"  # Đảm bảo kết thúc sau khi tạo báo cáo/so sánh
        return result
    
    # ========================================================================
    # SCENARIO 3: KHÔNG CÓ SẢN PHẨM -> TRẢ VỀ THÔNG BÁO LỖI
    # ========================================================================
    else:
        print(">>> Buyer Node [Error Mode]: Không có product_list, trả về thông báo lỗi.")
        
        result = _handle_no_products()
        result["previous_agent"] = current_agent
        result["next_agent"] = "end"  # Đảm bảo kết thúc khi không có sản phẩm
        return result
