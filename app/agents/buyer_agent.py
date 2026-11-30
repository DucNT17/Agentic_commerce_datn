from langchain_core.prompts import ChatPromptTemplate
from langchain_core.messages import AIMessage
from pydantic import BaseModel, Field
from typing import List, Optional, Dict, Any, Literal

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


class LaptopCriteriaScore(BaseModel):
    """Điểm số từng tiêu chí cho LAPTOP (0-10 mỗi tiêu chí)."""
    product_name: str = Field(description="Tên sản phẩm (ngắn gọn để nhận dạng)")
    
    performance_score: float = Field(
        ge=0, le=10,
        description=(
            "Hiệu năng CPU: Xem thế hệ chip, số nhân, TDP. "
            "Intel Core Ultra/AMD Ryzen 9 mới nhất = 9-10. "
            "Intel i7/Ryzen 7 thế hệ mới = 7-8. "
            "Intel i5/Ryzen 5 = 5-7. "
            "Các chip cũ/yếu hơn = 3-5."
        )
    )
    ram_score: float = Field(
        ge=0, le=10,
        description=(
            "RAM: 4GB = 3, 8GB = 6, 16GB = 8, 32GB = 9.5, 64GB+ = 10. "
            "LPDDR5 > LPDDR4X. Bonus +0.5 nếu có 2 khe RAM (có thể nâng cấp)."
        )
    )
    storage_score: float = Field(
        ge=0, le=10,
        description=(
            "Bộ nhớ: SSD NVMe PCIe 4 > SSD NVMe PCIe 3 > SSD SATA > HDD. "
            "128GB = 3, 256GB = 5, 512GB = 7, 1TB = 9, 2TB+ = 10. "
            "Cộng thêm 0.5 nếu SSD NVMe PCIe 4."
        )
    )
    display_score: float = Field(
        ge=0, le=10,
        description=(
            "Màn hình: OLED = +2 bonus. IPS = chuẩn. 4K = 10, 2K = 8, FHD = 6. "
            "Refresh rate: 120Hz+ = +1 bonus. "
            "Kích thước: 14-16 inch là lý tưởng = chuẩn, nhỏ hơn/lớn hơn = -0.5."
        )
    )
    battery_score: float = Field(
        ge=0, le=10,
        description=(
            "Pin & Sạc: Dung lượng pin (Wh): <40Wh = 4, 40-55Wh = 6, 55-72Wh = 8, >72Wh = 9.5. "
            "Công suất sạc nhanh (W): >100W = +0.5 bonus."
        )
    )
    value_score: float = Field(
        ge=0, le=10,
        description=(
            "Giá trị/Giá tiền: So sánh TƯƠNG ĐỐI trong nhóm sản phẩm này. "
            "Sản phẩm cùng cấu hình mà giá rẻ hơn đáng kể = điểm cao hơn. "
            "Đánh giá tổng thể: cấu hình nhận được so với số tiền bỏ ra."
        )
    )
    build_score: float = Field(
        ge=0, le=10,
        description=(
            "Chất lượng thiết kế & xây dựng: Vỏ kim loại (nhôm, magie) = 8-10. "
            "Vỏ nhựa cao cấp = 6-7. Vỏ nhựa thường = 4-5. "
            "Có chứng nhận MIL-SPEC = +0.5 bonus. Trọng lượng <1.5kg = +0.5."
        )
    )


class PhoneCriteriaScore(BaseModel):
    """Điểm số từng tiêu chí cho ĐIỆN THOẠI (0-10 mỗi tiêu chí)."""
    product_name: str = Field(description="Tên sản phẩm (ngắn gọn để nhận dạng)")
    
    performance_score: float = Field(
        ge=0, le=10,
        description=(
            "Chipset: Snapdragon 8 Gen 3/Apple A17+ = 10. "
            "Snapdragon 8 Gen 2/A16 = 9. Dimensity 9200+/SD 8 Gen 1 = 8. "
            "Snapdragon 7s/Dimensity 8200 = 6-7. Helio/SD 4xx = 3-5."
        )
    )
    camera_score: float = Field(
        ge=0, le=10,
        description=(
            "Hệ thống camera: Xem số ống kính, MP, khẩu độ, OIS, zoom quang. "
            "Triple camera flagship (main ≥50MP + tele + ultrawide) = 9-10. "
            "Triple camera mid-range = 7-8. Dual = 5-6. Single = 3-4. "
            "Quay 4K@60fps = +0.5. OIS = +0.5."
        )
    )
    battery_score: float = Field(
        ge=0, le=10,
        description=(
            "Pin: <3500mAh = 4, 3500-4500mAh = 6, 4500-5500mAh = 8, >5500mAh = 9.5. "
            "Sạc nhanh: >100W = +1, 65-100W = +0.7, 33-65W = +0.4, <33W = 0. "
            "Có sạc không dây = +0.3."
        )
    )
    display_score: float = Field(
        ge=0, le=10,
        description=(
            "Màn hình: LTPO AMOLED = 10, AMOLED thường = 8.5, IPS LCD = 6. "
            "120Hz = +1, 90Hz = +0.5, 60Hz = 0. "
            "Full HD+ = chuẩn, QHD+ = +0.5. Kích thước 6.1-6.7 inch = lý tưởng."
        )
    )
    ram_storage_score: float = Field(
        ge=0, le=10,
        description=(
            "RAM + Storage: RAM 4GB = 5, 6GB = 6.5, 8GB = 8, 12GB = 9, 16GB+ = 10. "
            "Storage 64GB = 5, 128GB = 7, 256GB = 8.5, 512GB+ = 10. "
            "Tính trung bình 2 yếu tố. Bonus +0.5 nếu có khe thẻ nhớ SD."
        )
    )
    value_score: float = Field(
        ge=0, le=10,
        description=(
            "Giá trị/Giá tiền: So sánh TƯƠNG ĐỐI trong nhóm sản phẩm này. "
            "Flagship rẻ hơn flagship khác cùng cấu hình = điểm cao. "
            "Mid-range có tính năng flagship = điểm cao."
        )
    )


class LaptopScoringResult(BaseModel):
    """Kết quả chấm điểm toàn bộ danh sách laptop."""
    scores: List[LaptopCriteriaScore]


class PhoneScoringResult(BaseModel):
    """Kết quả chấm điểm toàn bộ danh sách điện thoại."""
    scores: List[PhoneCriteriaScore]


# ==============================================================================
# 2. CONSTANTS — TRỌNG SỐ TIÊU CHÍ
# ==============================================================================

# Trọng số cho LAPTOP (tổng = 1.0)
LAPTOP_WEIGHTS: Dict[str, float] = {
    "performance": 0.25,   # CPU là yếu tố quyết định nhất
    "ram":         0.15,   # RAM ảnh hưởng đa nhiệm
    "storage":     0.10,   # SSD/HDD
    "display":     0.15,   # Màn hình quan trọng với trải nghiệm hàng ngày
    "battery":     0.15,   # Pin quan trọng với laptop
    "value":       0.12,   # Giá trị đồng tiền
    "build":       0.08,   # Thiết kế & độ bền
}

# Trọng số cho ĐIỆN THOẠI (tổng = 1.0)
PHONE_WEIGHTS: Dict[str, float] = {
    "performance":   0.25,   # Chipset = trải nghiệm tổng thể
    "camera":        0.20,   # Camera là lý do mua phone mới
    "battery":       0.20,   # Pin quan trọng nhất với người dùng điện thoại
    "display":       0.15,   # Màn hình
    "ram_storage":   0.10,   # RAM + bộ nhớ trong
    "value":         0.10,   # Giá trị
}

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
# 3. SCORING ENGINE
# ==============================================================================

def _detect_category(product_list: List[Any]) -> Literal["laptop", "phone"]:
    """
    Xác định danh mục sản phẩm (laptop hoặc điện thoại) dựa trên dữ liệu.
    Kiểm tra field 'category' của sản phẩm đầu tiên trong danh sách.
    """
    if not product_list:
        return "laptop"
    
    first = product_list[0]
    category_str = ""
    if hasattr(first, "category"):
        category_str = (first.category or "").lower()
    elif isinstance(first, dict):
        category_str = str(first.get("category", "")).lower()
    
    phone_keywords = ["điện thoại", "phone", "smartphone", "mobile"]
    if any(kw in category_str for kw in phone_keywords):
        return "phone"
    return "laptop"


def _score_products_with_llm(
    product_list: List[Any],
    category: Literal["laptop", "phone"]
) -> List[Dict[str, Any]]:
    """
    Yêu cầu LLM chấm điểm từng tiêu chí cho mỗi sản phẩm bằng structured output.
    
    LLM nhận toàn bộ thông số kỹ thuật và trả về điểm số có cấu trúc.
    Sau đó Python tính điểm tổng với trọng số cố định.
    
    Returns:
        Danh sách dict chứa điểm số từng tiêu chí + điểm tổng + tên sản phẩm.
    """
    products_json = serialize_products(product_list)
    
    if category == "laptop":
        output_model = LaptopScoringResult
        criteria_guide = """
Tiêu chí đánh giá LAPTOP:
- performance_score (0-10): Hiệu năng CPU — thế hệ chip, số nhân, TDP
- ram_score (0-10): RAM — dung lượng (GB) và loại (LPDDR5 > LPDDR4X > LPDDR4)
- storage_score (0-10): Bộ nhớ — loại (NVMe PCIe 4 > PCIe 3 > SATA) và dung lượng (GB/TB)
- display_score (0-10): Màn hình — panel (OLED > IPS), độ phân giải, refresh rate, kích thước
- battery_score (0-10): Pin — dung lượng Wh, công suất sạc W
- value_score (0-10): Giá trị đồng tiền — so sánh TƯƠNG ĐỐI trong nhóm này
- build_score (0-10): Chất liệu, trọng lượng, độ bền (MIL-SPEC), thiết kế tổng thể
"""
    else:
        output_model = PhoneScoringResult
        criteria_guide = """
Tiêu chí đánh giá ĐIỆN THOẠI:
- performance_score (0-10): Chipset — dòng chip, năm ra mắt, hiệu năng
- camera_score (0-10): Camera — số ống kính, độ phân giải, khẩu độ, OIS, zoom
- battery_score (0-10): Pin — dung lượng mAh + tốc độ sạc W + sạc không dây
- display_score (0-10): Màn hình — panel (LTPO AMOLED > AMOLED > IPS), refresh rate, độ phân giải
- ram_storage_score (0-10): RAM (GB) + bộ nhớ trong (GB), có khe thẻ nhớ không
- value_score (0-10): Giá trị đồng tiền — so sánh TƯƠNG ĐỐI trong nhóm này
"""

    scoring_prompt = f"""Bạn là chuyên gia đánh giá sản phẩm công nghệ. Nhiệm vụ: chấm điểm khách quan từng sản phẩm.

{criteria_guide}

**QUAN TRỌNG:**
- Mỗi tiêu chí chấm từ 0-10 (float, 1 chữ số thập phân)
- Chấm điểm DỰA TRÊN THÔNG SỐ KỸ THUẬT CỤ THỂ, KHÔNG dựa trên thương hiệu
- value_score phải so sánh TƯƠNG ĐỐI trong nhóm — sản phẩm rẻ nhất mà cấu hình tốt = điểm cao

Dữ liệu sản phẩm cần chấm điểm:
{products_json}

Hãy chấm điểm CHO TẤT CẢ {len(product_list)} sản phẩm trên.
"""
    
    structured_llm = llm.with_structured_output(output_model)
    result = structured_llm.invoke(scoring_prompt)
    
    # Tính điểm tổng có trọng số bằng Python
    weights = LAPTOP_WEIGHTS if category == "laptop" else PHONE_WEIGHTS
    scored_list = []
    
    for score_obj in result.scores:
        score_dict = score_obj.model_dump()
        
        # Tính weighted total
        if category == "laptop":
            total = (
                score_dict["performance_score"] * weights["performance"]
                + score_dict["ram_score"]         * weights["ram"]
                + score_dict["storage_score"]     * weights["storage"]
                + score_dict["display_score"]     * weights["display"]
                + score_dict["battery_score"]     * weights["battery"]
                + score_dict["value_score"]       * weights["value"]
                + score_dict["build_score"]       * weights["build"]
            )
        else:
            total = (
                score_dict["performance_score"]  * weights["performance"]
                + score_dict["camera_score"]     * weights["camera"]
                + score_dict["battery_score"]    * weights["battery"]
                + score_dict["display_score"]    * weights["display"]
                + score_dict["ram_storage_score"] * weights["ram_storage"]
                + score_dict["value_score"]      * weights["value"]
            )
        
        score_dict["weighted_total"] = round(total, 1)
        scored_list.append(score_dict)
    
    # Sắp xếp theo điểm tổng giảm dần (để LLM dễ tham chiếu)
    scored_list.sort(key=lambda x: x["weighted_total"], reverse=True)
    return scored_list


def _format_scores_for_prompt(
    scored_list: List[Dict[str, Any]],
    category: Literal["laptop", "phone"]
) -> str:
    """
    Format kết quả chấm điểm thành bảng Markdown để đưa vào prompt cho LLM.
    Giúp LLM tham chiếu điểm số đã tính sẵn khi viết báo cáo.
    """
    if not scored_list:
        return "Không có dữ liệu điểm số."
    
    lines = ["### 📊 BẢNG ĐIỂM SỐ ĐÃ TÍNH (Python Weighted Scoring)\n"]
    lines.append("*Điểm tổng được tính bởi hệ thống với trọng số cố định — KHÔNG tự ý thay đổi*\n")
    
    if category == "laptop":
        lines.append("| Hạng | Tên SP | Hiệu năng (25%) | RAM (15%) | Lưu trữ (10%) | Màn hình (15%) | Pin (15%) | Giá trị (12%) | Thiết kế (8%) | **TỔNG** |")
        lines.append("|------|--------|-----------------|-----------|----------------|---------------|-----------|---------------|----------------|----------|")
        for rank, s in enumerate(scored_list, 1):
            lines.append(
                f"| #{rank} | {s['product_name']} "
                f"| {s['performance_score']}/10 "
                f"| {s['ram_score']}/10 "
                f"| {s['storage_score']}/10 "
                f"| {s['display_score']}/10 "
                f"| {s['battery_score']}/10 "
                f"| {s['value_score']}/10 "
                f"| {s['build_score']}/10 "
                f"| **{s['weighted_total']}/10** |"
            )
    else:
        lines.append("| Hạng | Tên SP | Chipset (25%) | Camera (20%) | Pin (20%) | Màn hình (15%) | RAM/Storage (10%) | Giá trị (10%) | **TỔNG** |")
        lines.append("|------|--------|---------------|-------------|-----------|---------------|-------------------|--------------|----------|")
        for rank, s in enumerate(scored_list, 1):
            lines.append(
                f"| #{rank} | {s['product_name']} "
                f"| {s['performance_score']}/10 "
                f"| {s['camera_score']}/10 "
                f"| {s['battery_score']}/10 "
                f"| {s['display_score']}/10 "
                f"| {s['ram_storage_score']}/10 "
                f"| {s['value_score']}/10 "
                f"| **{s['weighted_total']}/10** |"
            )
    
    lines.append("\n*Trọng số dựa trên tiêu chí quan trọng nhất với người dùng Việt Nam (khảo sát thực tế)*")
    return "\n".join(lines)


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
    
    chain = prompt | llm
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
    category = _detect_category(product_list)
    print(f">>> Buyer Node: Detected category = {category}")
    
    # --- Bước 2 & 3: LLM chấm điểm + Python tính tổng ---
    print(f">>> Buyer Node: Scoring {len(product_list)} products...")
    scored_list = _score_products_with_llm(product_list, category)
    scores_table = _format_scores_for_prompt(scored_list, category)
    print(f">>> Buyer Node: Scoring done. Top product: {scored_list[0]['product_name'] if scored_list else 'N/A'}")
    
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
(Đây là điểm số CHÍNH THỨC, đã tính bằng trọng số cố định. BẮT BUỘC dùng điểm số này trong báo cáo)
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
- **Điểm tổng**: Lấy CHÍNH XÁC từ bảng điểm hệ thống ở trên (ví dụ: 7.8/10)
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
- **SỬ DỤNG ĐIỂM SỐ TỪ BẢNG HỆ THỐNG** — không tự tính lại hay sáng tạo điểm khác
- Dùng **Markdown** với emoji để dễ đọc
- Mọi nhận định PHẢI dựa trên DỮ LIỆU CỤ THỂ
- TRÁNH nói chung chung như "tốt", "ổn" mà không có số liệu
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
    
    Pipeline: Detect category → Score → Format → LLM viết so sánh
    
    Args:
        user_request: Yêu cầu so sánh của người dùng
        product_list: Danh sách sản phẩm cần so sánh
        
    Returns:
        Dict chứa comparison result, report_generated flag và messages
    """
    # --- Detect category & Score ---
    category = _detect_category(product_list)
    print(f">>> Buyer Node [Comparison]: category={category}, scoring {len(product_list)} products...")
    scored_list = _score_products_with_llm(product_list, category)
    scores_table = _format_scores_for_prompt(scored_list, category)
    
    products_json = serialize_products(product_list)
    products_json_escaped = products_json.replace("{", "{{").replace("}", "}}")
    scores_table_escaped = scores_table.replace("{", "{{").replace("}", "}}")
    
    prompt_content = f"""## YÊU CẦU SO SÁNH ##
"{user_request}"

## ĐIỂM SỐ ĐÃ ĐƯỢC TÍNH BỞI HỆ THỐNG ##
(BẮT BUỘC dùng điểm số này — không tự tính lại)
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
