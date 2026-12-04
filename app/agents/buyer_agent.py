from langchain_core.prompts import ChatPromptTemplate
from langchain_core.messages import AIMessage
from loguru import logger
from pydantic import BaseModel, Field
from typing import List, Optional, Dict, Any, Literal

from app.graph.state import AgentState
from app.config import llm
from app.services.scoring_service import (
    ScoringError,
    detect_category,
    format_scores_for_prompt,
    score_products_with_llm,
)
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
# 4. CORE PROCESSING FUNCTIONS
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
    
    chain = prompt | llm.with_config(tags=["buyer_response"])
    response = chain.invoke({})
    
    return {"messages": [response]}


def _generate_initial_report(
    user_request: str,
    product_list: List[Any]
) -> Dict[str, Any]:
    """
    Tạo báo cáo so sánh ban đầu từ danh sách sản phẩm.
    
    Pipeline:
    1. Detect category (laptop/phone)
    2. LLM chấm điểm từng tiêu chí qua structured output
    3. Python tính điểm tổng với trọng số cố định
    4. LLM viết báo cáo dựa trên điểm số đã tính sẵn
    
    Args:
        user_request: Yêu cầu gốc của người dùng
        product_list: Danh sách sản phẩm đã tìm được
        
    Returns:
        Dict chứa final_report, report_generated flag và messages
    """
    # --- Bước 1: Xác định danh mục ---
    category = detect_category(product_list)
    logger.info("Buyer: detected category={}", category)
    
    # --- Bước 2 & 3: LLM chấm điểm + Python tính tổng ---
    logger.info("Buyer: scoring {} products", len(product_list))
    try:
        scored_list = score_products_with_llm(product_list, category)
    except ScoringError as exc:
        logger.warning("Buyer: scoring unavailable, falling back to data-only report: {}", exc)
        scored_list = []
    scores_table = format_scores_for_prompt(scored_list, category, product_list)
    logger.info(
        "Buyer: scoring done, top={}",
        scored_list[0]["product_name"] if scored_list else "N/A",
    )
    
    # --- Bước 4: Serialize sản phẩm để LLM lấy thông tin chi tiết ---
    products_json = serialize_products(product_list)
    products_json_escaped = products_json.replace("{", "{{").replace("}", "}}")
    scores_table_escaped = scores_table.replace("{", "{{").replace("}", "}}")
    
    if category == "laptop":
        comparison_cols = "| STT | Hình ảnh | Tên sản phẩm | Giá | CPU | RAM | Lưu trữ | Màn hình | Pin | **Điểm tổng** |"
        category_label = "Laptop"
        top_reco_hint = "Best Performance, Best Value (pin+giá), Best Build"
    else:
        comparison_cols = "| STT | Hình ảnh | Tên sản phẩm | Giá | Chipset | Camera | Pin | Màn hình | RAM/ROM | **Điểm tổng** |"
        category_label = "Điện thoại"
        top_reco_hint = "Best Overall, Best Camera, Best Battery, Best Value"
    
    prompt_content = f"""## YÊU CẦU CỦA NGƯỜI DÙNG ##
"{user_request}"

## ĐIỂM SỐ ĐÃ ĐƯỢC TÍNH BỞI HỆ THỐNG ##
(Nếu có bảng điểm: đây là điểm CHÍNH THỨC, BẮT BUỘC dùng đúng.
Nếu bảng trống: KHÔNG được tự bịa điểm số.)
---
{scores_table_escaped}
---

## DỮ LIỆU CHI TIẾT SẢN PHẨM ##
(Dùng để lấy thông số, giá, link, ảnh — KHÔNG tự tính lại điểm)
---
{products_json_escaped}
---

## NHIỆM VỤ: TẠO BÁO CÁO TƯ VẤN {category_label.upper()} ##
Mục tiêu: Giúp người dùng đưa ra quyết định MUA HÀNG với thông tin đầy đủ.

### CẤU TRÚC BÁO CÁO BẮT BUỘC ###

#### 1. 🏆 KHUYẾN NGHỊ HÀNG ĐẦU
- Chọn **1-2 sản phẩm điểm cao nhất** (dựa vào bảng điểm trên) và giải thích lý do
- Gắn nhãn: **{top_reco_hint}**
- Nêu rõ sản phẩm này phù hợp với ai

#### 2. 📊 BẢNG SO SÁNH CHI TIẾT
Tạo bảng Markdown:
{comparison_cols}

**Quy tắc BẮT BUỘC:**
- Liệt kê TẤT CẢ sản phẩm, đánh STT theo hạng điểm (#1 điểm cao nhất)
- **Cột Hình ảnh**: `![](image_url)` từ dữ liệu sản phẩm
- **Tên sản phẩm**: `[Tên sản phẩm](url)` — PHẢI là link có thể click
- **Điểm tổng**: Nếu bảng điểm hệ thống có dữ liệu, lấy CHÍNH XÁC từ đó (ví dụ: 7.8/10); nếu không, ghi "Chưa chấm điểm"
- Định dạng giá: 15.990.000đ

#### 3. ✅❌ PHÂN TÍCH ƯU/NHƯỢC ĐIỂM
Với MỖI sản phẩm (theo thứ tự hạng điểm):
- ✅ **Ưu điểm** (3-4 điểm mạnh, có con số cụ thể)
- ❌ **Nhược điểm** (2-3 điểm yếu)
- 👤 **Phù hợp với**: Đối tượng người dùng
- 📈 **Điểm nổi bật nhất**: Tiêu chí đạt điểm cao nhất của sản phẩm này

#### 4. 💡 HƯỚNG DẪN CHỌN THEO NHU CẦU
Gợi ý cụ thể:
- **Nếu ưu tiên HIỆU NĂNG** → Chọn sản phẩm nào (dựa vào điểm performance cao nhất), tại sao
- **Nếu ưu tiên GIÁ TỐT** → Chọn sản phẩm nào (dựa vào điểm value cao nhất), tại sao
- **Nếu ưu tiên CÂN BẰNG** → Chọn sản phẩm nào (dựa vào điểm tổng cao nhất), tại sao

#### 5. ❓ GỢI Ý CÂU HỎI TIẾP THEO
Cuối báo cáo, gợi ý 2-3 câu hỏi người dùng có thể hỏi tiếp.

### NGUYÊN TẮC VIẾT ###
- **SỬ DỤNG ĐIỂM SỐ TỪ BẢNG HỆ THỐNG** — không tự tính lại; nếu bảng trống thì không bịa điểm
- Dùng **Markdown** với emoji để dễ đọc
- Mọi nhận định PHẢI dựa trên DỮ LIỆU CỤ THỂ
- TRÁNH nói chung chung như "tốt", "ổn" mà không có số liệu
"""
    
    prompt = ChatPromptTemplate.from_messages([
        ("system", SYSTEM_PROMPT),
        ("human", prompt_content)
    ])
    
    chain = prompt | llm.with_config(tags=["buyer_response"])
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
    
    Pipeline: Detect category → Score → Format → LLM viết so sánh
    
    Args:
        user_request: Yêu cầu so sánh của người dùng
        product_list: Danh sách sản phẩm cần so sánh
        
    Returns:
        Dict chứa comparison result, report_generated flag và messages
    """
    # --- Detect category & Score ---
    category = detect_category(product_list)
    logger.info("Buyer [comparison]: category={} products={}", category, len(product_list))
    try:
        scored_list = score_products_with_llm(product_list, category)
    except ScoringError as exc:
        logger.warning("Buyer [comparison]: scoring unavailable: {}", exc)
        scored_list = []
    scores_table = format_scores_for_prompt(scored_list, category, product_list)
    
    products_json = serialize_products(product_list)
    products_json_escaped = products_json.replace("{", "{{").replace("}", "}}")
    scores_table_escaped = scores_table.replace("{", "{{").replace("}", "}}")
    
    prompt_content = f"""## YÊU CẦU SO SÁNH ##
"{user_request}"

## ĐIỂM SỐ ĐÃ ĐƯỢC TÍNH BỞI HỆ THỐNG ##
(Nếu có bảng điểm: bắt buộc dùng đúng, không tự tính lại. Nếu bảng trống: không bịa điểm.)
---
{scores_table_escaped}
---

## DỮ LIỆU CHI TIẾT SẢN PHẨM ##
---
{products_json_escaped}
---

## NHIỆM VỤ: SO SÁNH TRỰC TIẾP ##
Mục tiêu: Giúp người dùng chọn được sản phẩm PHÙ HỢP NHẤT nhanh nhất.

### CẤU TRÚC SO SÁNH ###

#### 0. 📷 THÔNG TIN SẢN PHẨM
Với mỗi sản phẩm, hiển thị hình ảnh `![](image_url)` và tên với link `[Tên](url)`.

#### 1. 📊 BẢNG ĐIỂM TIÊU CHÍ (từ bảng hệ thống)
Tạo bảng so sánh song song dựa trên điểm số đã cho:
| Tiêu chí | [Tên SP 1](url1) | [Tên SP 2](url2) | ... | Thắng |
|----------|------------|------------|-----|-------|
| Hình ảnh | ![](img1) | ![](img2) | ... | - |
| **Điểm tổng** | X.X/10 | X.X/10 | ... | 🏆 |
| Hiệu năng | X/10 | X/10 | ... | 🏆 |
| (các tiêu chí khác tương tự...) | | | | |
| Giá | xxx | xxx | ... | 🏆 |

Cột "Thắng" ghi tên SP thắng ở tiêu chí đó. Điểm số lấy CHÍNH XÁC từ bảng hệ thống.

#### 2. ⚖️ TỔNG KẾT
- Sản phẩm nào thắng nhiều tiêu chí nhất?
- Điểm tổng (từ bảng hệ thống): SP A = X.X/10 vs SP B = X.X/10

#### 3. 🎯 KHUYẾN NGHỊ CUỐI CÙNG
- **Chọn [SP A] nếu:** (lý do cụ thể)
- **Chọn [SP B] nếu:** (lý do cụ thể)
- **💡 Gợi ý của chuyên gia:** 1 lựa chọn cuối cùng với lý do rõ ràng

### NGUYÊN TẮC ###
- Điểm số PHẢI lấy từ bảng hệ thống, không tự tính lại
- Mọi so sánh PHẢI dựa trên CON SỐ CỤ THỂ từ dữ liệu sản phẩm
- Kết luận PHẢI có khuyến nghị rõ ràng
"""
    
    prompt = ChatPromptTemplate.from_messages([
        ("system", SYSTEM_PROMPT),
        ("human", prompt_content)
    ])
    
    chain = prompt | llm.with_config(tags=["buyer_response"])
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
# 5. MAIN NODE FUNCTION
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
       - Detect category (laptop/phone)
       - LLM chấm điểm từng tiêu chí (structured output)
       - Python tính điểm tổng với trọng số cố định
       - LLM viết báo cáo dựa trên điểm số đã tính
       
    3. Nếu không có product_list:
       - Trả về thông báo lỗi
    
    Args:
        state: AgentState chứa messages, user_request, product_list, report_generated
        
    Returns:
        Dict cập nhật state với messages, final_report, report_generated, next_agent, etc.
    """
    logger.info("---NODE: BUYER---")
    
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
        logger.info(f">>> Buyer Node [Follow-up Mode]: report_generated=True, product_count={len(product_list)}")
        
        # Edge case: report_generated=True nhưng không có product_list
        if not product_list:
            logger.info(">>> Warning: report_generated=True nhưng product_list rỗng. Chuyển về manager để tìm kiếm mới.")
            return {
                "next_agent": "manager",
                "previous_agent": current_agent,
                "report_generated": False,
                "product_list": None,
                "plan": None
            }
        
        if not messages:
            logger.info(">>> Warning: Không có messages để xử lý follow-up")
            return {"previous_agent": current_agent}
        
        # Lấy tin nhắn cuối cùng của người dùng
        last_message = messages[-1]
        user_message = last_message.content if hasattr(last_message, 'content') else str(last_message)
        logger.info(f">>> User follow-up: {user_message[:100]}...")
        
        # Lấy báo cáo đã tạo trước đó để tham chiếu
        previous_report = state.get("final_report", "")
        logger.info(f">>> Previous report length: {len(previous_report) if previous_report else 0} chars")
        
        # Phân tích intent
        follow_up_analysis = _analyze_follow_up_intent(user_message, product_list)
        logger.info(f">>> Follow-up Analysis: is_follow_up={follow_up_analysis.is_follow_up}, is_new_query={follow_up_analysis.is_new_query}")
        
        # Nếu là yêu cầu mới -> chuyển về manager
        if follow_up_analysis.is_new_query:
            logger.info(">>> Buyer Node: Yêu cầu MỚI HOÀN TOÀN. Chuyển về Manager để tìm kiếm lại.")
            return {
                "next_agent": "manager",
                "previous_agent": current_agent,
                "report_generated": False,
                "product_list": None,
                "plan": None
            }
        
        # Xử lý follow-up query với báo cáo trước đó
        logger.info(">>> Buyer Node: Xử lý follow-up query dựa trên data có sẵn...")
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
            logger.info(f">>> Buyer Node [Comparison Mode]: Mức 2 - So sánh {len(product_list)} sản phẩm...")
            result = _generate_comparison_only(user_request, product_list)
        else:
            # Mức 3: Tạo báo cáo đầy đủ
            logger.info(f">>> Buyer Node [Full Report Mode]: Mức 3 - Tạo báo cáo cho {len(product_list)} sản phẩm...")
            result = _generate_initial_report(user_request, product_list)
        
        result["previous_agent"] = current_agent
        result["next_agent"] = "end"  # Đảm bảo kết thúc sau khi tạo báo cáo/so sánh
        return result
    
    # ========================================================================
    # SCENARIO 3: KHÔNG CÓ SẢN PHẨM -> TRẢ VỀ THÔNG BÁO LỖI
    # ========================================================================
    else:
        logger.info(">>> Buyer Node [Error Mode]: Không có product_list, trả về thông báo lỗi.")
        
        result = _handle_no_products()
        result["previous_agent"] = current_agent
        result["next_agent"] = "end"  # Đảm bảo kết thúc khi không có sản phẩm
        return result
