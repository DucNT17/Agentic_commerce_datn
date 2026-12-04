from pathlib import Path
from langchain_core.prompts import ChatPromptTemplate
from langchain_core.messages import AIMessage
from loguru import logger
from pydantic import BaseModel, Field
from typing import List, Optional, Dict, Any, Literal

from app.graph.activity import emit_activity
from app.graph.state import AgentState
from app.config import (
    invoke_chat_with_fallback,
    invoke_structured_with_fallback,
    settings,
)
from app.config.config import extract_text_content
from app.services.scoring_service import (
    ScoringError,
    detect_category,
    format_scores_for_prompt,
    rerank_scored_products,
    resolve_weights,
    score_products_with_llm,
)
from app.helpers.product_helpers import (
    serialize_products_compact,
    filter_products_by_indices,
    get_product_summary_for_analysis,
)

OPTIMIZED_PROMPTS_DIR = Path(__file__).parent.parent / "data" / "optimized_prompts"


def _load_optimized_system_prompt(default_prompt: str) -> str:
    """Optionally load APO-optimized buyer system prompt when enabled via settings."""
    if not settings.use_optimized_prompts:
        return default_prompt
    candidate = OPTIMIZED_PROMPTS_DIR / "buyer_system.txt"
    try:
        if candidate.exists():
            text = candidate.read_text(encoding="utf-8").strip()
            if len(text) >= 100:
                logger.info("Buyer: using APO-optimized system prompt ({})", candidate.name)
                return text
    except Exception as exc:  # noqa: BLE001
        logger.warning("Buyer: failed loading optimized prompt, using default: {}", exc)
    return default_prompt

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
    re_rank_profile: Optional[Literal[
        "balanced",
        "gaming",
        "office_portable",
        "camera_first",
        "battery_first",
        "budget_value"
    ]] = Field(
        default=None,
        description="Nếu người dùng yêu cầu xếp hạng lại theo một ưu tiên/nhu cầu mới (VD: 'ưu tiên pin trâu hơn', 'ưu tiên chụp ảnh'), chọn hồ sơ phù hợp."
    )
    re_rank_weights: Optional[Dict[str, float]] = Field(
        default=None,
        description="Nếu người dùng chỉ rõ tỷ lệ trọng số mới (VD: 'ưu tiên pin 40% và giá 30%' -> {'battery': 0.4, 'value': 0.3})."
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
    
    analysis_prompt = f"""Bạn là một AI phân tích. Đọc yêu cầu cuối cùng của người dùng.

Người dùng vừa xem một báo cáo sản phẩm gồm các sản phẩm sau:
{product_summary}

Yêu cầu mới nhất của họ là: "{user_message}"

Hãy xác định:
1. Đây có phải là câu hỏi follow-up liên quan đến báo cáo (so sánh, hỏi chi tiết, xếp hạng lại)?
2. Nếu có, họ muốn so sánh sản phẩm nào (số thứ tự)?
3. Nếu có, họ muốn biết thêm chi tiết về sản phẩm nào (số thứ tự)?
4. Đây có phải là yêu cầu tìm kiếm HOÀN TOÀN MỚI không?
5. Người dùng có yêu cầu THAY ĐỔI TRỌNG SỐ / ƯU TIÊN để xếp hạng lại các sản phẩm hiện tại không (re_rank_profile / re_rank_weights)?
"""
    
    return invoke_structured_with_fallback(FollowUpQuery, analysis_prompt)


def _handle_follow_up_query(
    user_message: str,
    product_list: List[Any],
    follow_up_analysis: FollowUpQuery,
    previous_report: str = "",
    existing_scored_products: Optional[List[Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    """
    Xử lý câu hỏi follow-up của người dùng (bao gồm xếp hạng lại theo trọng số mới).
    """
    # Xác định sản phẩm nào cần focus
    target_products = product_list
    context_note = ""
    reranked_scores: Optional[List[Dict[str, Any]]] = existing_scored_products
    updated_weights: Optional[Dict[str, float]] = None
    updated_profile_label: Optional[str] = None
    rerank_section = ""

    if follow_up_analysis.re_rank_profile or follow_up_analysis.re_rank_weights:
        category = detect_category(product_list)
        updated_weights, updated_profile_label = resolve_weights(
            category=category,
            profile=follow_up_analysis.re_rank_profile,
            custom_weights=follow_up_analysis.re_rank_weights,
            user_request=user_message,
        )
        emit_activity(
            "rerank",
            "Xếp hạng lại sản phẩm theo trọng số mới",
            status="running",
            kind="tool",
            tool="weighted-scoring-engine",
            detail=updated_profile_label,
        )
        if existing_scored_products:
            reranked_scores = rerank_scored_products(existing_scored_products, category, updated_weights)
        else:
            try:
                reranked_scores = score_products_with_llm(product_list, category, weights=updated_weights)
            except ScoringError as exc:
                logger.warning("Buyer [follow-up rerank]: scoring unavailable: {}", exc)
                reranked_scores = []
        emit_activity(
            "rerank",
            "Xếp hạng lại sản phẩm theo trọng số mới",
            status="done",
            kind="tool",
            tool="weighted-scoring-engine",
            detail=(
                f"Top #1: {reranked_scores[0]['product_name']} ({reranked_scores[0]['weighted_total']}/10)"
                if reranked_scores
                else updated_profile_label
            ),
        )

        if reranked_scores:
            table = format_scores_for_prompt(
                reranked_scores,
                category,
                product_list,
                weights=updated_weights,
                profile_label=updated_profile_label,
            ).replace("{", "{{").replace("}", "}}")
            rerank_section = f"""
## BẢNG XẾP HẠNG MỚI SAU KHI CẬP NHẬT TRỌNG SỐ ##
(Hệ thống vừa tính lại điểm tổng bằng Python theo ưu tiên mới — BẮT BUỘC dùng bảng điểm này)
---
{table}
---
"""
            context_note += (
                f"\n**[Xếp hạng lại]**: Người dùng vừa thay đổi trọng số sang '{updated_profile_label}'. "
                "Hãy trình bày bảng xếp hạng mới và giải thích ngắn gọn sự thay đổi thứ hạng."
            )
    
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
    
    # Serialize gọn chỉ các sản phẩm liên quan để tiết kiệm token & tăng tốc độ
    products_json = serialize_products_compact(target_products, max_items=settings.buyer_report_max_products)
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
    
    prompt_content = f"""{report_reference}{rerank_section}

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
   - Nếu yêu cầu xếp hạng lại theo trọng số mới: Hiển thị rõ bảng điểm mới từ hệ thống và chỉ ra sản phẩm nào vươn lên dẫn đầu.
   - Nếu hỏi ý kiến/gợi ý: Đưa ra lý do cụ thể dựa trên thông số.
   - Nếu hỏi về giá: Đưa ra giá chính xác và so sánh tương đối.
5. **LUÔN LUÔN bao gồm LINK sản phẩm**: Khi đề cập đến sản phẩm, sử dụng format `[Tên sản phẩm](url)` để người dùng có thể click xem chi tiết.
6. **PHONG CÁCH**: Thân thiện nhưng chuyên nghiệp. Dùng Markdown để format.

**LƯU Ý QUAN TRỌNG**: 
- KHÔNG trả lời chung chung. Mọi thông tin phải có nguồn từ dữ liệu sản phẩm.
- Nếu thông tin không có trong dữ liệu, hãy nói rõ "Thông tin này không có trong dữ liệu sản phẩm".
"""
    
    active_system_prompt = _load_optimized_system_prompt(SYSTEM_PROMPT)
    prompt = ChatPromptTemplate.from_messages([
        ("system", active_system_prompt),
        ("human", prompt_content)
    ])
    
    emit_activity(
        "buyer_followup",
        "Tổng hợp câu trả lời theo dữ liệu sản phẩm",
        status="running",
        kind="agent",
    )
    response = invoke_chat_with_fallback(prompt, {}, tags=["buyer_response"])
    response_text = extract_text_content(response.content)
    emit_activity(
        "buyer_followup",
        "Tổng hợp câu trả lời theo dữ liệu sản phẩm",
        status="done",
        kind="agent",
    )
    
    output: Dict[str, Any] = {"messages": [AIMessage(content=response_text)]}
    if reranked_scores is not None:
        output["scored_products"] = reranked_scores
    if updated_weights is not None:
        output["scoring_weights"] = updated_weights
    if updated_profile_label is not None:
        output["scoring_profile_label"] = updated_profile_label
    return output


def _generate_initial_report(
    user_request: str,
    product_list: List[Any],
    plan: Optional[Dict[str, Any]] = None,
    relaxation_notes: Optional[List[str]] = None,
    user_preferences: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """
    Tạo báo cáo so sánh ban đầu từ danh sách sản phẩm.
    
    Pipeline:
    1. Detect category (laptop/phone/tablet)
    2. Resolve dynamic intent-aware weights từ plan, hồ sơ người dùng & yêu cầu
    3. LLM chấm điểm từng tiêu chí qua structured output
    4. Python tính điểm tổng với trọng số đã chuẩn hóa
    5. LLM viết báo cáo dựa trên điểm số đã tính sẵn
    """
    plan = plan or {}
    prefs = user_preferences or {}
    # --- Bước 1 & 2: Xác định danh mục & trọng số thích ứng ---
    category = detect_category(product_list)
    active_weights, profile_label = resolve_weights(
        category=category,
        profile=plan.get("scoring_profile") or prefs.get("default_scoring_profile"),
        custom_weights=plan.get("custom_weights") or prefs.get("custom_weights"),
        general_keywords=plan.get("general_keywords"),
        user_request=user_request,
    )
    logger.info("Buyer: detected category={} profile='{}'", category, profile_label)
    
    # --- Bước 3 & 4: LLM chấm điểm + Python tính tổng ---
    logger.info("Buyer: scoring {} products", len(product_list))
    emit_activity(
        "scoring",
        "Chấm điểm đa tiêu chí & xếp hạng trọng số",
        status="running",
        kind="tool",
        tool="weighted-scoring-engine",
        detail=f"{len(product_list)} sản phẩm • {profile_label}",
    )
    try:
        scored_list = score_products_with_llm(product_list, category, weights=active_weights)
    except ScoringError as exc:
        logger.warning("Buyer: scoring unavailable, falling back to data-only report: {}", exc)
        scored_list = []
    emit_activity(
        "scoring",
        "Chấm điểm đa tiêu chí & xếp hạng trọng số",
        status="done",
        kind="tool",
        tool="weighted-scoring-engine",
        detail=(
            f"Top #1: {scored_list[0]['product_name'][:45]} ({scored_list[0]['weighted_total']}/10)"
            if scored_list
            else "Chuyển sang so sánh trực tiếp theo thông số"
        ),
    )
    # --- Bước 5: Chọn Top N sản phẩm điểm cao nhất & serialize gọn cho LLM ---
    top_n = settings.buyer_report_max_products
    if scored_list:
        top_scored = scored_list[:top_n]
        top_products = [
            product_list[int(s["product_index"])]
            for s in top_scored
            if 0 <= int(s["product_index"]) < len(product_list)
        ]
    else:
        top_scored = []
        top_products = product_list[:top_n]

    scores_table = format_scores_for_prompt(
        top_scored,
        category,
        top_products,
        weights=active_weights,
        profile_label=profile_label,
    )
    products_json = serialize_products_compact(top_products)
    products_json_escaped = products_json.replace("{", "{{").replace("}", "}}")
    scores_table_escaped = scores_table.replace("{", "{{").replace("}", "}}")

    relaxation_section = ""
    if relaxation_notes:
        joined = "\n".join(f"- {note}" for note in relaxation_notes)
        relaxation_section = (
            "\n## GHI CHÚ NỚI LỎNG BỘ LỌC (BẮT BUỘC THÔNG BÁO NGẮN GỌN ĐẦU BÁO CÁO) ##\n"
            f"{joined}\n"
        )
    
    if category == "laptop":
        comparison_cols = "| STT | Hình ảnh | Tên sản phẩm | Giá | CPU | RAM | Lưu trữ | Màn hình | Pin | **Điểm tổng** |"
        category_label = "Laptop"
        top_reco_hint = "Best Performance, Best Value (pin+giá), Best Build"
    elif category == "tablet":
        comparison_cols = "| STT | Hình ảnh | Tên sản phẩm | Giá | Chipset | Màn hình | Pin | RAM/ROM | Di động | **Điểm tổng** |"
        category_label = "Máy tính bảng"
        top_reco_hint = "Best Overall, Best Display, Best Battery, Best Value"
    else:
        comparison_cols = "| STT | Hình ảnh | Tên sản phẩm | Giá | Chipset | Camera | Pin | Màn hình | RAM/ROM | **Điểm tổng** |"
        category_label = "Điện thoại"
        top_reco_hint = "Best Overall, Best Camera, Best Battery, Best Value"
    
    prompt_content = f"""## YÊU CẦU CỦA NGƯỜI DÙNG ##
"{user_request}"
{relaxation_section}
## ĐIỂM SỐ ĐÃ ĐƯỢC TÍNH BỞI HỆ THỐNG ##
(Hồ sơ trọng số đang áp dụng: {profile_label}. Nếu có bảng điểm: đây là điểm CHÍNH THỨC, BẮT BUỘC dùng đúng.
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
- Chọn **1-2 sản phẩm điểm cao nhất** (dựa vào bảng điểm trên) và giải thích lý do theo hồ sơ trọng số **{profile_label}**
- Gắn nhãn: **{top_reco_hint}**
- Nêu rõ sản phẩm này phù hợp với ai

#### 2. 📊 BẢNG SO SÁNH CHI TIẾT
Tạo bảng Markdown:
{comparison_cols}

**Quy tắc BẮT BUỘC:**
- Liệt kê TẤT CẢ sản phẩm, đánh STT theo hạng điểm (#1 điểm cao nhất)
- **Cột Hình ảnh**: `![](image_url)` từ dữ liệu sản phẩm
- **Tên sản phẩm**: `[Tên sản phẩm](url)` — PHẢI là link chính xác từ dữ liệu sản phẩm (không tự tạo URL)
- **Điểm tổng**: Nếu bảng điểm hệ thống có dữ liệu, ghi in đậm CHÍNH XÁC `**X.X/10**` từ đó; nếu không, ghi "Chưa chấm điểm"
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
Cuối báo cáo, gợi ý 2-3 câu hỏi người dùng có thể hỏi tiếp (bao gồm gợi ý thay đổi trọng số, VD: *"Ưu tiên pin 40% và giá 30% rồi xếp hạng lại"*).

### NGUYÊN TẮC VIẾT ###
- **SÚC TÍCH, DỄ ĐỌC**: Viết ngắn gọn, tập trung số liệu quan trọng (mỗi sản phẩm 2-3 ưu điểm, 1-2 nhược điểm ngắn), tránh dài dòng lặp ý.
- **SỬ DỤNG ĐIỂM SỐ TỪ BẢNG HỆ THỐNG** — không tự tính lại; nếu bảng trống thì không bịa điểm
- Dùng **Markdown** với emoji để dễ đọc
- Mọi nhận định PHẢI dựa trên DỮ LIỆU CỤ THỂ
- TRÁNH nói chung chung như "tốt", "ổn" mà không có số liệu
"""
    
    active_system_prompt = _load_optimized_system_prompt(SYSTEM_PROMPT)
    prompt = ChatPromptTemplate.from_messages([
        ("system", active_system_prompt),
        ("human", prompt_content)
    ])
    
    emit_activity(
        "buyer_write",
        "Tổng hợp báo cáo tư vấn & so sánh chi tiết",
        status="running",
        kind="agent",
    )
    response = invoke_chat_with_fallback(prompt, {}, tags=["buyer_response"])
    report_text = extract_text_content(response.content)
    emit_activity(
        "buyer_write",
        "Tổng hợp báo cáo tư vấn & so sánh chi tiết",
        status="done",
        kind="agent",
    )
    
    return {
        "final_report": report_text,
        "report_generated": True,
        "scored_products": scored_list,
        "scoring_weights": active_weights,
        "scoring_profile_label": profile_label,
        "messages": [AIMessage(content=report_text)]
    }


def _generate_comparison_only(
    user_request: str,
    product_list: List[Any],
    plan: Optional[Dict[str, Any]] = None,
    relaxation_notes: Optional[List[str]] = None,
    user_preferences: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """
    Tạo bảng so sánh TRỰC TIẾP cho các sản phẩm được chỉ định (Mức 2).
    """
    plan = plan or {}
    prefs = user_preferences or {}
    # --- Detect category & Resolve Dynamic Weights ---
    category = detect_category(product_list)
    active_weights, profile_label = resolve_weights(
        category=category,
        profile=plan.get("scoring_profile") or prefs.get("default_scoring_profile"),
        custom_weights=plan.get("custom_weights") or prefs.get("custom_weights"),
        general_keywords=plan.get("general_keywords"),
        user_request=user_request,
    )
    logger.info(
        "Buyer [comparison]: category={} profile='{}' products={}",
        category,
        profile_label,
        len(product_list),
    )
    emit_activity(
        "scoring",
        "Chấm điểm tiêu chí các sản phẩm so sánh",
        status="running",
        kind="tool",
        tool="weighted-scoring-engine",
        detail=f"{len(product_list)} sản phẩm • {profile_label}",
    )
    try:
        scored_list = score_products_with_llm(product_list, category, weights=active_weights)
    except ScoringError as exc:
        logger.warning("Buyer [comparison]: scoring unavailable: {}", exc)
        scored_list = []
    emit_activity(
        "scoring",
        "Chấm điểm tiêu chí các sản phẩm so sánh",
        status="done",
        kind="tool",
        tool="weighted-scoring-engine",
        detail=(
            f"Dẫn đầu: {scored_list[0]['product_name'][:45]} ({scored_list[0]['weighted_total']}/10)"
            if scored_list
            else "So sánh trực tiếp theo thông số"
        ),
    )
    top_n = min(4, settings.buyer_report_max_products)
    top_scored = scored_list[:top_n] if scored_list else []
    top_products = (
        [
            product_list[int(s["product_index"])]
            for s in top_scored
            if 0 <= int(s["product_index"]) < len(product_list)
        ]
        if top_scored
        else product_list[:top_n]
    )
    scores_table = format_scores_for_prompt(
        top_scored,
        category,
        top_products,
        weights=active_weights,
        profile_label=profile_label,
    )
    
    products_json = serialize_products_compact(top_products)
    products_json_escaped = products_json.replace("{", "{{").replace("}", "}}")
    scores_table_escaped = scores_table.replace("{", "{{").replace("}", "}}")
    relaxation_section = ""
    if relaxation_notes:
        relaxation_section = "\n## GHI CHÚ BỘ LỌC ##\n" + "\n".join(f"- {n}" for n in relaxation_notes) + "\n"
    
    prompt_content = f"""## YÊU CẦU SO SÁNH ##
"{user_request}"
{relaxation_section}
## ĐIỂM SỐ ĐÃ ĐƯỢC TÍNH BỞI HỆ THỐNG ##
(Hồ sơ trọng số: {profile_label}. Nếu có bảng điểm: bắt buộc dùng đúng, không tự tính lại. Nếu bảng trống: không bịa điểm.)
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
Với mỗi sản phẩm, hiển thị hình ảnh `![](image_url)` và tên với link `[Tên](url)` chính xác từ dữ liệu.

#### 1. 📊 BẢNG ĐIỂM TIÊU CHÍ (từ bảng hệ thống)
Tạo bảng so sánh song song dựa trên điểm số đã cho:
| Tiêu chí | [Tên SP 1](url1) | [Tên SP 2](url2) | ... | Thắng |
|----------|------------|------------|-----|-------|
| Hình ảnh | ![](img1) | ![](img2) | ... | - |
| **Điểm tổng** | **X.X/10** | **X.X/10** | ... | 🏆 |
| Hiệu năng | X/10 | X/10 | ... | 🏆 |
| (các tiêu chí khác tương tự...) | | | | |
| Giá | xxx | xxx | ... | 🏆 |

Cột "Thắng" ghi tên SP thắng ở tiêu chí đó. Điểm số lấy CHÍNH XÁC từ bảng hệ thống.

#### 2. ⚖️ TỔNG KẾT
- Sản phẩm nào thắng nhiều tiêu chí nhất?
- Điểm tổng (từ bảng hệ thống): SP A = **X.X/10** vs SP B = **X.X/10**

#### 3. 🎯 KHUYẾN NGHỊ CUỐI CÙNG
- **Chọn [SP A] nếu:** (lý do cụ thể)
- **Chọn [SP B] nếu:** (lý do cụ thể)
- **💡 Gợi ý của chuyên gia:** 1 lựa chọn cuối cùng với lý do rõ ràng

### NGUYÊN TẮC ###
- Điểm số PHẢI lấy từ bảng hệ thống, không tự tính lại
- Mọi so sánh PHẢI dựa trên CON SỐ CỤ THỂ từ dữ liệu sản phẩm
- Kết luận PHẢI có khuyến nghị rõ ràng
"""
    
    active_system_prompt = _load_optimized_system_prompt(SYSTEM_PROMPT)
    prompt = ChatPromptTemplate.from_messages([
        ("system", active_system_prompt),
        ("human", prompt_content)
    ])
    
    emit_activity(
        "buyer_compare",
        "Tổng hợp bảng so sánh & khuyến nghị cuối cùng",
        status="running",
        kind="agent",
    )
    response = invoke_chat_with_fallback(prompt, {}, tags=["buyer_response"])
    report_text = extract_text_content(response.content)
    emit_activity(
        "buyer_compare",
        "Tổng hợp bảng so sánh & khuyến nghị cuối cùng",
        status="done",
        kind="agent",
    )
    
    return {
        "final_report": report_text,
        "report_generated": True,
        "scored_products": scored_list,
        "scoring_weights": active_weights,
        "scoring_profile_label": profile_label,
        "messages": [AIMessage(content=report_text)]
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
        
        # Xử lý follow-up query với báo cáo trước đó (kèm re-ranking nếu user đổi trọng số)
        logger.info(">>> Buyer Node: Xử lý follow-up query dựa trên data có sẵn...")
        result = _handle_follow_up_query(
            user_message, 
            product_list, 
            follow_up_analysis,
            previous_report,
            existing_scored_products=state.get("scored_products"),
        )
        result["previous_agent"] = current_agent
        result["next_agent"] = "end"  # Đảm bảo kết thúc sau follow-up
        return result
    
    # ========================================================================
    # SCENARIO 2: CHƯA CÓ BÁO CÁO -> TẠO BÁO CÁO/SO SÁNH LẦN ĐẦU
    # ========================================================================
    elif product_list:
        intent_level = state.get("intent_level", 3)  # Mặc định là mức 3
        plan = state.get("plan")
        relaxation_notes = state.get("relaxation_notes")
        user_preferences = state.get("user_preferences")
        
        if intent_level == 2:
            # Mức 2: So sánh sản phẩm trực tiếp
            logger.info(f">>> Buyer Node [Comparison Mode]: Mức 2 - So sánh {len(product_list)} sản phẩm...")
            result = _generate_comparison_only(
                user_request,
                product_list,
                plan=plan,
                relaxation_notes=relaxation_notes,
                user_preferences=user_preferences,
            )
        else:
            # Mức 3: Tạo báo cáo đầy đủ
            logger.info(f">>> Buyer Node [Full Report Mode]: Mức 3 - Tạo báo cáo cho {len(product_list)} sản phẩm...")
            result = _generate_initial_report(
                user_request,
                product_list,
                plan=plan,
                relaxation_notes=relaxation_notes,
                user_preferences=user_preferences,
            )
        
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
