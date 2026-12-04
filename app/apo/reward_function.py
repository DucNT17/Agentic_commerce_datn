"""
Reward Function for APO Training.

This module defines how to evaluate the quality of generated reports.
The reward function is crucial for APO to learn which prompts produce better results.

Scoring approach:
1. Rule-based scoring (40%): Check required sections, format compliance
2. LLM-as-judge scoring (60%): Quality evaluation using an LLM
"""

import re
from typing import Dict, Any, List, Tuple, Optional
from loguru import logger
from app.agents.critic_agent import evaluate_report_grounding


def compute_report_reward_detailed(
    generated_report: str,
    task: Dict[str, Any],
    use_llm_judge: bool = True,
) -> Dict[str, Any]:
    """
    Tính reward đa chiều cho báo cáo được generate:
    - Structure / Format compliance (rule-based)
    - Grounding / Factuality (URL hợp lệ, nhất quán điểm số, độ phủ sản phẩm)
    - LLM-as-judge (tùy chọn)
    """
    if not generated_report or len(generated_report.strip()) < 100:
        return {
            "total": 0.0,
            "structure": 0.0,
            "grounding": 0.0,
            "llm_judge": None,
            "rule_details": {},
            "grounding_details": {"grounding_score": 0.0, "issues": ["Báo cáo quá ngắn."]},
        }

    rule_score, rule_details = _rule_based_scoring(generated_report, task)
    grounding_details = evaluate_report_grounding(
        report=generated_report,
        product_list=task.get("product_list"),
        scored_products=task.get("scored_products"),
    )
    grounding_score = float(grounding_details["grounding_score"])

    llm_score: Optional[float] = None
    if use_llm_judge:
        llm_score = _llm_judge_scoring(generated_report, task)
        final_score = (rule_score * 0.25) + (grounding_score * 0.35) + (llm_score * 0.40)
    else:
        final_score = (rule_score * 0.50) + (grounding_score * 0.50)

    return {
        "total": round(min(max(final_score, 0.0), 1.0), 4),
        "structure": round(rule_score, 4),
        "grounding": round(grounding_score, 4),
        "llm_judge": round(llm_score, 4) if llm_score is not None else None,
        "rule_details": rule_details,
        "grounding_details": grounding_details,
    }


def compute_report_reward(
    generated_report: str, 
    task: Dict[str, Any],
    use_llm_judge: bool = True
) -> float:
    """
    Tính reward tổng (0.0 - 1.0) cho báo cáo được generate.
    """
    detailed = compute_report_reward_detailed(
        generated_report=generated_report,
        task=task,
        use_llm_judge=use_llm_judge,
    )
    return float(detailed["total"])


def _rule_based_scoring(
    report: str, 
    task: Dict[str, Any]
) -> Tuple[float, Dict[str, bool]]:
    """
    Check các sections bắt buộc và format compliance.
    
    Returns:
        Tuple of (score, details dict showing which rules passed)
    """
    score = 0.0
    details = {}
    
    # ========================================
    # 1. Required sections (0.6 total)
    # ========================================
    section_checks = [
        ("has_recommendation", r"🏆|KHUYẾN NGHỊ|Best Overall|Best Value", 0.15),
        ("has_comparison_table", r"📊|BẢNG SO SÁNH|\|.*\|.*\|", 0.15),
        ("has_pros_cons", r"✅.*❌|Ưu điểm|Nhược điểm", 0.10),
        ("has_guide", r"💡|HƯỚNG DẪN|Nếu ưu tiên", 0.10),
        ("has_follow_up", r"❓|CÂU HỎI|gợi ý.*hỏi", 0.10),
    ]
    
    for name, pattern, points in section_checks:
        passed = bool(re.search(pattern, report, re.IGNORECASE | re.MULTILINE))
        details[name] = passed
        if passed:
            score += points
    
    # ========================================
    # 2. Format quality (0.25 total)
    # ========================================
    
    # Has markdown table
    has_table = bool(re.search(r"\|.+\|.+\|", report))
    details["has_markdown_table"] = has_table
    if has_table:
        score += 0.10
    
    # Uses emojis appropriately
    emoji_count = len(re.findall(r"[🏆📊✅❌💡❓🥇💰⚡👤🎯⚖️]", report))
    details["uses_emojis"] = emoji_count >= 3
    if emoji_count >= 3:
        score += 0.05
    
    # Has numbered items (STT)
    has_numbered = bool(re.search(r"^\s*\d+\.", report, re.MULTILINE))
    details["has_numbered_items"] = has_numbered
    if has_numbered:
        score += 0.05
    
    # Uses bold/headers  
    has_formatting = bool(re.search(r"\*\*|##|###", report))
    details["has_formatting"] = has_formatting
    if has_formatting:
        score += 0.05
    
    # ========================================
    # 3. Content quality (0.15 total)
    # ========================================
    
    # Mentions specific product names from task
    product_list = task.get("product_list", [])
    products_mentioned = 0
    for product in product_list:
        product_name = product.get("name", "")
        if product_name and product_name[:20].lower() in report.lower():
            products_mentioned += 1
    
    mention_ratio = products_mentioned / max(len(product_list), 1)
    details["products_mentioned_ratio"] = mention_ratio
    score += mention_ratio * 0.10
    
    # Has price information
    has_prices = bool(re.search(r"\d{1,3}[.,]\d{3}[.,]\d{3}|triệu|VND|đ", report, re.IGNORECASE))
    details["has_prices"] = has_prices
    if has_prices:
        score += 0.05
    
    return score, details


def _llm_judge_scoring(report: str, task: Dict[str, Any]) -> float:
    """
    Sử dụng LLM để đánh giá chất lượng báo cáo.
    
    LLM đánh giá dựa trên các tiêu chí:
    1. Độ chính xác
    2. Độ chi tiết
    3. Tính thuyết phục
    4. Dễ đọc
    5. Phù hợp yêu cầu
    """
    user_request = task.get('user_request', 'Không có')
    
    # Truncate report để tiết kiệm tokens
    report_truncated = report[:4000] if len(report) > 4000 else report
    
    judge_prompt = f"""Bạn là chuyên gia đánh giá chất lượng báo cáo tư vấn sản phẩm điện tử.

## YÊU CẦU GỐC CỦA NGƯỜI DÙNG ##
"{user_request}"

## BÁO CÁO CẦN ĐÁNH GIÁ ##
---
{report_truncated}
---

## TIÊU CHÍ ĐÁNH GIÁ ##
Đánh giá báo cáo trên thang điểm 0.0 đến 1.0 dựa trên:

1. **Đầy đủ thông tin** (0-0.2): Có đủ bảng so sánh, ưu/nhược điểm, khuyến nghị?
2. **Chính xác & Chi tiết** (0-0.2): Thông tin có cụ thể, có số liệu không?
3. **Thuyết phục** (0-0.2): Khuyến nghị có rõ ràng, có lý do không?
4. **Dễ đọc** (0-0.2): Format Markdown, có emoji, bảng biểu hợp lý?
5. **Phù hợp yêu cầu** (0-0.2): Có trả lời đúng yêu cầu người dùng?

## TRẢ LỜI ##
Chỉ trả về MỘT SỐ từ 0.0 đến 1.0 (ví dụ: 0.85).
Không giải thích, không viết thêm gì khác.
"""
    
    try:
        from app.config.config import llm

        response = llm.invoke(judge_prompt)
        content = response.content.strip()
        
        # Parse score from response
        # Try to extract a float from the response
        match = re.search(r"(\d+\.?\d*)", content)
        if match:
            score = float(match.group(1))
            # Normalize if score > 1
            if score > 1.0:
                score = score / 10.0 if score <= 10 else score / 100.0
            return min(max(score, 0.0), 1.0)
        
        return 0.5  # Default if parsing fails
        
    except Exception as e:
        logger.warning("LLM judge error: {}", e)
        return 0.5  # Default on error


def compute_comparison_reward(
    generated_comparison: str, 
    task: Dict[str, Any],
    use_llm_judge: bool = False  # Not used but needed for consistent API
) -> float:
    """
    Reward function cho comparison-only mode (Mức 2).
    
    Args:
        generated_comparison: So sánh được generate
        task: Task object
        use_llm_judge: (Ignored) For API consistency
    """
    if not generated_comparison or len(generated_comparison.strip()) < 50:
        return 0.0
    
    score = 0.0
    
    # Check for comparison table
    if re.search(r"\|.+\|.+\|.+\|", generated_comparison):
        score += 0.25
    
    # Check for "Thắng" column or winner indicators
    if re.search(r"🏆|Thắng|thắng|Winner", generated_comparison, re.IGNORECASE):
        score += 0.20
    
    # Check for summary/conclusion
    if re.search(r"TỔNG KẾT|KẾT LUẬN|KHUYẾN NGHỊ", generated_comparison, re.IGNORECASE):
        score += 0.20
    
    # Check for "Chọn X nếu" pattern
    if re.search(r"Chọn.+nếu|nếu.+chọn", generated_comparison, re.IGNORECASE):
        score += 0.15
    
    # Check for specific numbers/specs
    if re.search(r"\d+GB|\d+MP|\d+mAh|\d+Hz", generated_comparison):
        score += 0.10
    
    # Check for bold text formatting
    if re.search(r"\*\*", generated_comparison):
        score += 0.10
    
    return min(score, 1.0)


def compute_follow_up_reward(
    generated_response: str, 
    task: Dict[str, Any],
    use_llm_judge: bool = False  # Not used but needed for consistent API
) -> float:
    """
    Reward function cho follow-up query responses.
    
    Args:
        generated_response: Response được generate
        task: Task object
        use_llm_judge: (Ignored) For API consistency
    """
    if not generated_response or len(generated_response.strip()) < 30:
        return 0.0
    
    score = 0.0
    user_message = task.get("user_message", "")
    
    # Response length appropriate (not too short, not too long)
    length = len(generated_response)
    if 100 <= length <= 2000:
        score += 0.20
    elif length > 2000:
        score += 0.10  # Too verbose
    
    # Contains specific data (numbers, specs)
    if re.search(r"\d+", generated_response):
        score += 0.20
    
    # Uses markdown formatting
    if re.search(r"\*\*|##|\|", generated_response):
        score += 0.15
    
    # Mentions products by name
    product_list = task.get("product_list", [])
    for product in product_list[:3]:  # Check first 3 products
        if product.get("name", "")[:15].lower() in generated_response.lower():
            score += 0.10
            break
    
    # Answers the specific question
    # Simple heuristic: if user asks about X, response should contain X
    key_terms = re.findall(r"\b(pin|ram|giá|camera|màn hình|chip|cpu|gpu|bộ nhớ)\b", 
                           user_message.lower())
    for term in key_terms:
        if term in generated_response.lower():
            score += 0.10
            break
    
    # Professional but friendly tone (has "bạn", "anh/chị", etc.)
    if re.search(r"bạn|anh|chị|quý khách", generated_response.lower()):
        score += 0.10
    
    return min(score, 1.0)


# ==============================================================================
# REWARD FUNCTION REGISTRY
# ==============================================================================

REWARD_FUNCTIONS = {
    "report_generation": compute_report_reward,
    "comparison_only": compute_comparison_reward,
    "follow_up_query": compute_follow_up_reward,
}


def get_reward_function(prompt_name: str):
    """Get the appropriate reward function for a prompt type."""
    return REWARD_FUNCTIONS.get(prompt_name, compute_report_reward)
