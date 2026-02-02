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

## Nguyên tắc trả lời follow-up ##
- **BÁM SÁT CÂU HỎI**: Đọc kỹ và phân tích câu hỏi của người dùng. Trả lời ĐÚNG những gì họ hỏi.
- **THAM CHIẾU BÁO CÁO**: Luôn tham chiếu đến thông tin trong báo cáo đã tạo trước đó.
- **CHI TIẾT & CỤ THỂ**: Đưa ra câu trả lời chi tiết với dữ liệu, con số, và giải thích rõ ràng.
- **KHÔNG NÓI CHUNG CHUNG**: Tránh câu trả lời mơ hồ. Luôn đưa ra thông tin cụ thể từ sản phẩm.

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
    follow_up_analysis: FollowUpQuery,
    previous_report: str = ""
) -> Dict[str, Any]:
    """
    Xử lý câu hỏi follow-up của người dùng.
    
    Args:
        user_message: Tin nhắn của người dùng
        product_list: Danh sách sản phẩm đầy đủ
        follow_up_analysis: Kết quả phân tích intent
        previous_report: Báo cáo đã tạo trước đó (để tham chiếu)
        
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
                f"\n**[Ngữ cảnh]**: Người dùng đang hỏi về các sản phẩm số "
                f"{follow_up_analysis.compare_items} trong báo cáo."
            )
    
    elif follow_up_analysis.more_details_item:
        # Hỏi chi tiết một sản phẩm
        target_products = filter_products_by_indices(
            product_list, 
            [follow_up_analysis.more_details_item]
        )
        if target_products:
            context_note = (
                f"\n**[Ngữ cảnh]**: Người dùng đang hỏi chi tiết về sản phẩm số "
                f"{follow_up_analysis.more_details_item} trong báo cáo."
            )
    
    # Serialize chỉ các sản phẩm liên quan để tiết kiệm token
    products_json = serialize_products(target_products)
    # Escape các dấu {} để Langchain không hiểu nhầm là template variables
    products_json_escaped = products_json.replace("{", "{{").replace("}", "}}")
    
    # Escape báo cáo trước đó nếu có
    previous_report_escaped = previous_report.replace("{", "{{").replace("}", "}}") if previous_report else ""
    
    # Xây dựng phần tham chiếu báo cáo
    report_reference = ""
    if previous_report_escaped:
        report_reference = f"""
## BÁO CÁO ĐÃ TẠO TRƯỚC ĐÓ ##
(Tham chiếu để trả lời nhất quán với thông tin đã cung cấp)
---
{previous_report_escaped}
---
"""
    
    prompt_content = f"""{report_reference}

## THÔNG TIN CHI TIẾT SẢN PHẨM ##
(Dữ liệu đầy đủ để trả lời câu hỏi)
---
{products_json_escaped}
---
{context_note}

## CÂU HỎI CỦA NGƯỜI DÙNG ##
"{user_message}"

## HƯỚNG DẪN TRẢ LỜI ##
1. **ĐỌC KỸ CÂU HỎI**: Xác định chính xác người dùng đang hỏi về điều gì.
2. **THAM CHIẾU BÁO CÁO**: Nếu có thông tin trong báo cáo liên quan, hãy nhắc lại và mở rộng.
3. **SỬ DỤNG DỮ LIỆU CỤ THỂ**: 
   - Đưa ra con số, thông số kỹ thuật chính xác từ dữ liệu sản phẩm.
   - Nêu tên sản phẩm cụ thể khi so sánh hoặc đề cập.
4. **TRẢ LỜI CHI TIẾT**:
   - Nếu hỏi về một thuộc tính (RAM, pin, camera...): Liệt kê chi tiết thuộc tính đó của các sản phẩm liên quan.
   - Nếu hỏi so sánh: Tạo bảng Markdown so sánh các thông số với TÊN SẢN PHẨM là LINK có thể click `[Tên](url)` và thêm cột HÌNH ẢNH `![](image_url)`.
   - Nếu hỏi ý kiến/gợi ý: Đưa ra lý do cụ thể dựa trên thông số.
   - Nếu hỏi về giá: Đưa ra giá chính xác và so sánh tương đối.
5. **LUÔN LUÔN bao gồm LINK sản phẩm**: Khi đề cập đến sản phẩm, sử dụng format `[Tên sản phẩm](url)` để người dùng có thể click xem chi tiết.
6. **PHONG CÁCH**: Thân thiện nhưng chuyên nghiệp. Dùng Markdown để format.

**LƯU Ý QUAN TRỌNG**: 
- KHÔNG trả lời chung chung. Mọi thông tin phải có nguồn từ dữ liệu sản phẩm.
- Nếu thông tin không có trong dữ liệu, hãy nói rõ "Thông tin này không có trong dữ liệu sản phẩm".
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
    
    prompt_content = f"""## YÊU CẦU CỦA NGƯỜI DÙNG ##
"{user_request}"

## DỮ LIỆU SẢN PHẨM ##
---
{products_json_escaped}
---

## NHIỆM VỤ: TẠO BÁO CÁO TƯ VẤN CHI TIẾT ##
Mục tiêu: Giúp người dùng đưa ra quyết định MUA HÀNG NHANH NHẤT với thông tin đầy đủ.

### CẤU TRÚC BÁO CÁO BẮT BUỘC ###

#### 1. 🏆 KHUYẾN NGHỊ HÀNG ĐẦU (bắt buộc)
- Chọn **1-2 sản phẩm tốt nhất** và giải thích LÝ DO CỤ THỂ
- Gắn nhãn rõ ràng: **🥇 Best Overall**, **💰 Best Value**, **⚡ Best Performance**
- Nêu rõ sản phẩm này phù hợp với ai (học sinh, dân văn phòng, game thủ...)

#### 2. 📊 BẢNG SO SÁNH CHI TIẾT (bắt buộc)
Tạo bảng Markdown với các cột quan trọng:
| STT | Hình ảnh | Tên sản phẩm | Giá | CPU/Chip | RAM | Bộ nhớ | Màn hình | Pin | Điểm tổng |

**⚠️ QUAN TRỌNG: PHẢI đưa TẤT CẢ sản phẩm vào bảng (tối thiểu 5-10 sản phẩm nếu có). KHÔNG được chỉ hiển thị 2-3 sản phẩm.**

**Quy tắc bảng BẮT BUỘC:**
- **PHẢI liệt kê TẤT CẢ sản phẩm** trong dữ liệu vào bảng (KHÔNG được bỏ sót)
- Đánh STT từ 1, 2, 3... cho mỗi sản phẩm
- **Cột Hình ảnh**: Sử dụng cú pháp Markdown `![](image_url)` với image_url từ dữ liệu sản phẩm
- **Cột Tên sản phẩm PHẢI là LINK có thể click**: Sử dụng cú pháp `[Tên sản phẩm](url)` với url từ dữ liệu sản phẩm để người dùng có thể click vào xem trang sản phẩm
- Hiển thị giá đã format (VD: 15.990.000đ)
- Thêm cột "Điểm tổng" đánh giá /10 dựa trên giá trị tổng thể

#### 3. ✅❌ PHÂN TÍCH ƯU/NHƯỢC ĐIỂM (bắt buộc)
Với MỖI sản phẩm, liệt kê:
- ✅ **Ưu điểm** (3-4 điểm mạnh nổi bật, có con số cụ thể)
- ❌ **Nhược điểm** (2-3 điểm yếu cần lưu ý)
- 👤 **Phù hợp với**: Mô tả đối tượng người dùng phù hợp

#### 4. 💡 HƯỚNG DẪN CHỌN THEO NHU CẦU (bắt buộc)
Đưa ra gợi ý cụ thể theo từng trường hợp:
- **Nếu ưu tiên GIÁ RẺ** → Chọn sản phẩm nào, tại sao
- **Nếu ưu tiên HIỆU NĂNG** → Chọn sản phẩm nào, tại sao  
- **Nếu ưu tiên CÂN BẰNG (giá/hiệu năng)** → Chọn sản phẩm nào, tại sao

#### 5. ❓ GỢI Ý CÂU HỎI TIẾP THEO
Cuối báo cáo, gợi ý 2-3 câu hỏi người dùng có thể hỏi tiếp:
- "So sánh chi tiết sản phẩm 1 và 2"
- "Sản phẩm nào pin tốt nhất?"
- "Tôi chơi game, nên chọn cái nào?"

### NGUYÊN TẮC VIẾT ###
- Dùng **Markdown** với emoji để dễ đọc
- Mọi nhận định PHẢI dựa trên DỮ LIỆU CỤ THỂ (giá, thông số)
- TRÁNH nói chung chung như "tốt", "ổn" mà không có số liệu
- Giọng văn thân thiện, như chuyên gia tư vấn cho bạn bè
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
    
    prompt_content = f"""## YÊU CẦU SO SÁNH ##
"{user_request}"

## DỮ LIỆU SẢN PHẨM ##
---
{products_json_escaped}
---

## NHIỆM VỤ: SO SÁNH TRỰC TIẾP ##
Mục tiêu: Giúp người dùng chọn được sản phẩm PHÙ HỢP NHẤT trong thời gian ngắn nhất.

### CẤU TRÚC SO SÁNH ###

#### 0. 📷 THÔNG TIN SẢN PHẨM (bắt buộc)
Với mỗi sản phẩm, hiển thị:
- **Hình ảnh**: Sử dụng `![](image_url)` để hiển thị ảnh sản phẩm
- **Tên sản phẩm với LINK**: Sử dụng `[Tên sản phẩm](url)` để người dùng có thể click vào xem trang sản phẩm

#### 1. 📊 BẢNG SO SÁNH SONG SONG
Tạo bảng Markdown đối chiếu trực tiếp:
| Tiêu chí | [Tên SP 1](url1) | [Tên SP 2](url2) | Thắng |
|----------|------------|------------|-------|
| Hình ảnh | ![](image_url1) | ![](image_url2) | - |
| Giá | xxx | xxx | 🏆 SP nào |
| CPU/Chip | xxx | xxx | 🏆 SP nào |
| RAM | xxx | xxx | 🏆 SP nào |
| ... | ... | ... | ... |

**Lưu ý QUAN TRỌNG:** 
- Header của bảng PHẢI có TÊN SẢN PHẨM dạng LINK `[Tên](url)` để click được
- Dòng đầu tiên trong bảng PHẢI là hình ảnh sản phẩm
- Cột "Thắng" ghi rõ sản phẩm nào tốt hơn ở tiêu chí đó.

#### 2. ⚖️ TỔNG KẾT ĐIỂM
- **[Tên SP 1]**: Thắng X/Y tiêu chí → Điểm tổng: X/10
- **[Tên SP 2]**: Thắng X/Y tiêu chí → Điểm tổng: X/10

#### 3. 🎯 KHUYẾN NGHỊ CUỐI CÙNG
- **Chọn [SP A] nếu:** (lý do cụ thể với số liệu)
- **Chọn [SP B] nếu:** (lý do cụ thể với số liệu)
- **💡 Gợi ý của chuyên gia:** Đưa ra 1 lựa chọn cuối cùng cho trường hợp phổ biến nhất

### NGUYÊN TẮC ###
- Mọi so sánh PHẢI dựa trên CON SỐ CỤ THỂ
- Chỉ ra rõ ràng sản phẩm nào THẮNG ở mỗi tiêu chí
- Kết luận PHẢI có khuyến nghị rõ ràng, không mơ hồ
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
        print(f">>> Buyer Node [Follow-up Mode]: report_generated=True, product_count={len(product_list)}")
        
        # Edge case: report_generated=True nhưng không có product_list
        if not product_list:
            print(">>> Warning: report_generated=True nhưng product_list rỗng. Chuyển về manager để tìm kiếm mới.")
            return {
                "next_agent": "manager",
                "previous_agent": current_agent,
                "report_generated": False,
                "product_list": None,
                "plan": None
            }
        
        if not messages:
            print(">>> Warning: Không có messages để xử lý follow-up")
            return {"previous_agent": current_agent}
        
        # Lấy tin nhắn cuối cùng của người dùng
        last_message = messages[-1]
        user_message = last_message.content if hasattr(last_message, 'content') else str(last_message)
        print(f">>> User follow-up: {user_message[:100]}...")
        
        # Lấy báo cáo đã tạo trước đó để tham chiếu
        previous_report = state.get("final_report", "")
        print(f">>> Previous report length: {len(previous_report) if previous_report else 0} chars")
        
        # Phân tích intent
        follow_up_analysis = _analyze_follow_up_intent(user_message, product_list)
        print(f">>> Follow-up Analysis: is_follow_up={follow_up_analysis.is_follow_up}, is_new_query={follow_up_analysis.is_new_query}")
        
        # Nếu là yêu cầu mới -> chuyển về manager
        if follow_up_analysis.is_new_query:
            print(">>> Buyer Node: Yêu cầu MỚI HOÀN TOÀN. Chuyển về Manager để tìm kiếm lại.")
            return {
                "next_agent": "manager",
                "previous_agent": current_agent,
                "report_generated": False,
                "product_list": None,
                "plan": None
            }
        
        # Xử lý follow-up query với báo cáo trước đó
        print(">>> Buyer Node: Xử lý follow-up query dựa trên data có sẵn...")
        result = _handle_follow_up_query(
            user_message, 
            product_list, 
            follow_up_analysis,
            previous_report
        )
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
