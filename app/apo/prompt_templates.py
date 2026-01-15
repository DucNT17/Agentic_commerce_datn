"""
Prompt Templates Module for APO Optimization.

This module contains all prompt templates used by the Buyer Agent.
These templates can be optimized using Agent Lightning APO.
"""

from dataclasses import dataclass
from typing import Optional
from pathlib import Path
import os


@dataclass
class PromptTemplate:
    """Simple prompt template wrapper compatible with APO."""
    template: str
    name: str
    description: str = ""
    
    def format(self, **kwargs) -> str:
        """Format the template with provided arguments."""
        return self.template.format(**kwargs)


# ==============================================================================
# 1. BUYER SYSTEM PROMPT (Có thể optimize)
# ==============================================================================

BUYER_SYSTEM_PROMPT = PromptTemplate(
    name="buyer_system",
    description="System prompt định nghĩa vai trò của Buyer Agent",
    template="""## Vai trò ##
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
)


# ==============================================================================
# 2. REPORT GENERATION PROMPT (Có thể optimize - Quan trọng nhất)
# ==============================================================================

REPORT_GENERATION_PROMPT = PromptTemplate(
    name="report_generation",
    description="Prompt tạo báo cáo so sánh sản phẩm ban đầu",
    template="""## YÊU CẦU CỦA NGƯỜI DÙNG ##
"{user_request}"

## DỮ LIỆU SẢN PHẨM ##
---
{products_json}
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
| STT | Tên sản phẩm | Giá | CPU/Chip | RAM | Bộ nhớ | Màn hình | Pin | Điểm tổng |

**Quy tắc bảng:**
- Đánh STT từ 1, 2, 3... cho mỗi sản phẩm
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
)


# ==============================================================================
# 3. COMPARISON ONLY PROMPT (Có thể optimize)
# ==============================================================================

COMPARISON_ONLY_PROMPT = PromptTemplate(
    name="comparison_only",
    description="Prompt so sánh trực tiếp 2 sản phẩm (Mức 2)",
    template="""## YÊU CẦU SO SÁNH ##
"{user_request}"

## DỮ LIỆU SẢN PHẨM ##
---
{products_json}
---

## NHIỆM VỤ: SO SÁNH TRỰC TIẾP ##
Mục tiêu: Giúp người dùng chọn được sản phẩm PHÙ HỢP NHẤT trong thời gian ngắn nhất.

### CẤU TRÚC SO SÁNH ###

#### 1. 📊 BẢNG SO SÁNH SONG SONG
Tạo bảng Markdown đối chiếu trực tiếp:
| Tiêu chí | [Tên SP 1] | [Tên SP 2] | Thắng |
|----------|------------|------------|-------|
| Giá | xxx | xxx | 🏆 SP nào |
| CPU/Chip | xxx | xxx | 🏆 SP nào |
| RAM | xxx | xxx | 🏆 SP nào |
| ... | ... | ... | ... |

**Lưu ý:** Cột "Thắng" ghi rõ sản phẩm nào tốt hơn ở tiêu chí đó.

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
)


# ==============================================================================
# 4. FOLLOW-UP QUERY PROMPT (Có thể optimize)
# ==============================================================================

FOLLOW_UP_QUERY_PROMPT = PromptTemplate(
    name="follow_up_query",
    description="Prompt trả lời câu hỏi follow-up",
    template="""{report_reference}

## THÔNG TIN CHI TIẾT SẢN PHẨM ##
(Dữ liệu đầy đủ để trả lời câu hỏi)
---
{products_json}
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
   - Nếu hỏi so sánh: Tạo bảng Markdown so sánh các thông số.
   - Nếu hỏi ý kiến/gợi ý: Đưa ra lý do cụ thể dựa trên thông số.
   - Nếu hỏi về giá: Đưa ra giá chính xác và so sánh tương đối.
5. **PHONG CÁCH**: Thân thiện nhưng chuyên nghiệp. Dùng Markdown để format.

**LƯU Ý QUAN TRỌNG**: 
- KHÔNG trả lời chung chung. Mọi thông tin phải có nguồn từ dữ liệu sản phẩm.
- Nếu thông tin không có trong dữ liệu, hãy nói rõ "Thông tin này không có trong dữ liệu sản phẩm".
"""
)


# ==============================================================================
# 5. FOLLOW-UP INTENT ANALYSIS PROMPT (Có thể optimize)
# ==============================================================================

FOLLOW_UP_INTENT_PROMPT = PromptTemplate(
    name="follow_up_intent",
    description="Prompt phân tích ý định câu hỏi follow-up",
    template="""Bạn là một AI phân tích. Đọc yêu cầu cuối cùng của người dùng.

Người dùng vừa xem một báo cáo sản phẩm gồm các sản phẩm sau:
{product_summary}

Yêu cầu mới nhất của họ là: "{user_message}"

Hãy xác định:
1. Đây có phải là câu hỏi follow-up liên quan đến báo cáo (so sánh, hỏi chi tiết)?
2. Nếu có, họ muốn so sánh sản phẩm nào (số thứ tự)?
3. Nếu có, họ muốn biết thêm chi tiết về sản phẩm nào (số thứ tự)?
4. Đây có phải là yêu cầu tìm kiếm HOÀN TOÀN MỚI không?
"""
)


# ==============================================================================
# PROMPT REGISTRY - Quản lý tất cả prompts
# ==============================================================================

PROMPT_REGISTRY = {
    "buyer_system": BUYER_SYSTEM_PROMPT,
    "report_generation": REPORT_GENERATION_PROMPT,
    "comparison_only": COMPARISON_ONLY_PROMPT,
    "follow_up_query": FOLLOW_UP_QUERY_PROMPT,
    "follow_up_intent": FOLLOW_UP_INTENT_PROMPT,
}


def get_prompt(name: str) -> PromptTemplate:
    """Get a prompt template by name."""
    if name not in PROMPT_REGISTRY:
        raise ValueError(f"Unknown prompt: {name}. Available: {list(PROMPT_REGISTRY.keys())}")
    return PROMPT_REGISTRY[name]


def get_active_prompt(name: str) -> str:
    """
    Get the active prompt template string.
    
    First checks for an optimized version in the data directory,
    falls back to the default template if not found.
    """
    # Check for optimized prompt
    optimized_path = Path(__file__).parent.parent / "data" / "optimized_prompts" / f"{name}.txt"
    
    if optimized_path.exists():
        with open(optimized_path, "r", encoding="utf-8") as f:
            return f.read()
    
    # Return default
    return PROMPT_REGISTRY[name].template


def save_optimized_prompt(name: str, template: str) -> Path:
    """Save an optimized prompt template."""
    output_dir = Path(__file__).parent.parent / "data" / "optimized_prompts"
    output_dir.mkdir(parents=True, exist_ok=True)
    
    output_path = output_dir / f"{name}.txt"
    with open(output_path, "w", encoding="utf-8") as f:
        f.write(template)
    
    return output_path


def list_all_prompts() -> dict:
    """List all available prompts with their descriptions."""
    return {
        name: {
            "description": prompt.description,
            "template_length": len(prompt.template)
        }
        for name, prompt in PROMPT_REGISTRY.items()
    }
