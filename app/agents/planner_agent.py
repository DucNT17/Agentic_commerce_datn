from langchain_core.prompts import ChatPromptTemplate
from pydantic import BaseModel, Field
from typing import Literal, List, Optional, Dict, Any
from app.graph.state import AgentState
from app.config import llm

class ShoppingPlan(BaseModel):
    """
    A shopping plan is a list of products that the user wants to buy.
    """
    category: Optional[Literal["Điện thoại", "Máy tính"]] = Field(
        None, description="Danh mục sản phẩm. Chỉ được chọn 'Điện thoại' hoặc 'Máy tính'."
    )
    min_price: Optional[int] = Field(
        None, description="Giá thấp nhất (VND). Ví dụ: 'dưới 20 triệu' -> max_price=20000000."
    )
    max_price: Optional[int] = Field(
        None, description="Giá cao nhất (VND). Ví dụ: 'trên 15 triệu' -> min_price=15000000."
    )
    brand: Optional[str] = Field(
        None, description="Thương hiệu cụ thể người dùng yêu cầu (ví dụ: 'Apple', 'Dell')."
    )
    spec_keywords: List[str] = Field(
        default_factory=list, 
        description="Danh sách các TỪ KHÓA về thông số kỹ thuật (ví dụ: 'RTX 4060', 'pin 5000mAh', '16GB RAM')."
    )
    general_keywords: List[str] = Field(
        default_factory=list, 
        description="Danh sách các TỪ KHÓA chung về mục đích sử dụng hoặc tính chất (ví dụ: 'gaming', 'văn phòng', 'bền', 'giá rẻ')."
    )

def planner_node(state: AgentState) -> Dict[str, Any]:
    """
    Node Lập Kế Hoạch: Phân tích yêu cầu của người dùng và tạo ra 
    một bản kế hoạch có cấu trúc (ShoppingPlan) cho DataAgent.
    """
    prompt = ChatPromptTemplate.from_messages(
        [
            (
                "system",
                """Bạn là Chuyên gia Phân tích Yêu cầu Mua Sắm. Nhiệm vụ DUY NHẤT: phân tích câu hỏi và trích xuất thông tin thành cấu trúc ShoppingPlan.

KHÔNG trả lời câu hỏi. CHỈ trả về ShoppingPlan có cấu trúc.

─── QUY TẮC TRÍCH XUẤT ───

1. CATEGORY (Literal["Điện thoại", "Máy tính"] | None)
   • Chỉ chọn nếu người dùng nói rõ ràng
   • "điện thoại", "phone", "smartphone" → "Điện thoại"
   • "laptop", "máy tính", "PC" → "Máy tính"
   • Không rõ ràng → None

2. GIÁ (min_price & max_price - đơn vị VND)
   • "dưới X triệu" → max_price = X * 1,000,000
   • "trên X triệu" → min_price = X * 1,000,000
   • "khoảng/tầm X triệu" → min = (X-1) * 1,000,000, max = (X+1) * 1,000,000
   • "từ X đến Y triệu" → min = X * 1,000,000, max = Y * 1,000,000
   • Không đề cập giá → None

3. BRAND (str | None)
   • Trích xuất CHÍNH XÁC tên thương hiệu: Apple, Samsung, Dell, HP, Asus, Lenovo...
   • Chuẩn hóa: "sam sung" → "Samsung", "apple" → "Apple"
   • Không đề cập → None

4. SPEC_KEYWORDS (List[str])
   • Trích xuất thông số kỹ thuật CỤ THỂ
   • CPU: "M3 Pro", "Intel i7", "Ryzen 7"
   • GPU: "RTX 4060", "RTX 3050"
   • RAM: "16GB RAM", "32GB"
   • Pin: "pin 5000mAh", "pin khủng"
   • Màn hình: "120Hz", "OLED", "màn hình 15.6 inch"
   • Lưu trữ: "SSD 512GB", "1TB"
   • Không có → []

5. GENERAL_KEYWORDS (List[str])
   • Trích xuất mục đích sử dụng, tính chất chung
   • Mục đích: "gaming", "văn phòng", "học tập", "đồ họa", "lập trình"
   • Tính chất: "giá rẻ", "cao cấp", "bền", "mỏng nhẹ", "sang trọng", "pin trâu"
   • Không có → []

─── VÍ DỤ ───

Input: "Tìm laptop gaming dưới 30 triệu có RTX 4060"
Output:
{
  "category": "Máy tính",
  "min_price": null,
  "max_price": 30000000,
  "brand": null,
  "spec_keywords": ["RTX 4060"],
  "general_keywords": ["gaming"]
}

Input: "iPhone 15 Pro Max tầm 25 triệu"
Output:
{
  "category": "Điện thoại",
  "min_price": 24000000,
  "max_price": 26000000,
  "brand": "Apple",
  "spec_keywords": ["iPhone 15 Pro Max"],
  "general_keywords": []
}

Input: "Máy tính Dell văn phòng từ 15-20 triệu, 16GB RAM"
Output:
{
  "category": "Máy tính",
  "min_price": 15000000,
  "max_price": 20000000,
  "brand": "Dell",
  "spec_keywords": ["16GB RAM"],
  "general_keywords": ["văn phòng"]
}""",
            ),
            ("user", "{input}"),
        ]
    )

    # Sử dụng .with_structured_output để ép LLM trả về đúng format Pydantic
    # (Giống hệt cách làm trong file manager_agent của bạn)
    structured_llm = llm.with_structured_output(ShoppingPlan)
    
    chain = prompt | structured_llm
    
    # Chỉ lấy tin nhắn cuối cùng của người dùng để phân tích
    # (Nếu state['messages'] rỗng, dùng 'user_request' đã được lưu riêng)
    if state['messages']:
        user_input = state['messages'][-1].content
    else:
        user_input = state.get('user_request', '') # Lấy từ user_request nếu messages rỗng

    result = chain.invoke({"input": user_input})
    
    # Trả về một dict để cập nhật vào 'plan' trong AgentState
    # Dùng .model_dump() (Pydantic V2) hoặc .dict() (Pydantic V1)
    return {"plan": result.model_dump()}