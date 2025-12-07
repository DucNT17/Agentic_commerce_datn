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
                """## VAI TRÒ VÀ NHIỆM VỤ ##
Bạn là một **Chuyên gia Phân tích Yêu cầu Mua sắm** chuyên nghiệp.
Nhiệm vụ của bạn là phân tích yêu cầu mua sắm của người dùng và chuyển đổi thành cấu trúc `ShoppingPlan` chuẩn.

**QUY TẮC QUAN TRỌNG:**
- Bạn CHỈ được trả về đối tượng `ShoppingPlan`, KHÔNG được trả lời trực tiếp câu hỏi của người dùng
- Phân tích chính xác, không suy đoán thông tin không có trong yêu cầu
- Nếu thông tin không rõ ràng, để `None` hoặc `[]` thay vì đoán mò

## HƯỚNG DẪN TRÍCH XUẤT CHI TIẾT ##

### 1. `category` (Danh mục sản phẩm)
- Chỉ chấp nhận: "Điện thoại" hoặc "Máy tính"
- Phân tích từ khóa: "điện thoại", "smartphone", "phone", "máy tính", "laptop", "PC", "desktop"
- Nếu không rõ ràng → `None`
- Ví dụ:
  * "Tôi muốn mua điện thoại" → `category="Điện thoại"`
  * "Cần laptop cho công việc" → `category="Máy tính"`
  * "Tìm đồ công nghệ" → `category=None`

### 2. `min_price` và `max_price` (Khoảng giá - VND)
- Luôn chuyển đổi sang VND (1 triệu = 1,000,000 VND)
- Xử lý các từ khóa giá:
  * "dưới X", "ít hơn X", "tối đa X" → `max_price=X`
  * "trên X", "từ X trở lên", "ít nhất X" → `min_price=X`
  * "khoảng X", "tầm X", "X triệu" → `min_price=X*0.9`, `max_price=X*1.1` (cho phép sai số ±10%)
  * "từ X đến Y" → `min_price=X`, `max_price=Y`
- Ví dụ:
  * "dưới 20 triệu" → `max_price=20000000`, `min_price=None`
  * "khoảng 15 triệu" → `min_price=13500000`, `max_price=16500000`
  * "từ 10 đến 25 triệu" → `min_price=10000000`, `max_price=25000000`
  * "trên 5 triệu" → `min_price=5000000`, `max_price=None`

### 3. `brand` (Thương hiệu)
- Trích xuất tên thương hiệu chính xác, viết hoa chữ cái đầu
- Các thương hiệu phổ biến: Apple, Samsung, Xiaomi, Oppo, Dell, HP, Asus, Lenovo, Acer, MSI, etc.
- Nếu không đề cập → `None`
- Ví dụ:
  * "iPhone của Apple" → `brand="Apple"`
  * "Laptop Dell" → `brand="Dell"`
  * "Máy tính bất kỳ" → `brand=None`

### 4. `spec_keywords` (Từ khóa thông số kỹ thuật)
- Trích xuất các THÔNG SỐ KỸ THUẬT CỤ THỂ, có số liệu hoặc tên model chip/GPU
- Bao gồm: CPU, GPU, RAM, dung lượng pin, màn hình, lưu trữ, chipset
- Giữ nguyên định dạng gốc (ví dụ: "RTX 4060", "M3 Pro", "16GB RAM")
- Ví dụ hợp lệ:
  * "RTX 4060", "GTX 1650", "M3 Pro", "Snapdragon 8 Gen 2"
  * "16GB RAM", "8GB RAM", "32GB"
  * "pin 5000mAh", "battery 5000mAh"
  * "màn hình 6.7 inch", "màn hình OLED"
  * "256GB SSD", "512GB storage"
- KHÔNG bao gồm: tính từ chung, mục đích sử dụng (để vào `general_keywords`)

### 5. `general_keywords` (Từ khóa chung)
- Trích xuất các TÍNH TỪ, MỤC ĐÍCH SỬ DỤNG, ĐẶC ĐIỂM không phải thông số kỹ thuật
- Bao gồm: mục đích sử dụng, tính chất sản phẩm, yêu cầu về thiết kế
- Ví dụ hợp lệ:
  * Mục đích: "gaming", "văn phòng", "học tập", "đồ họa", "streaming"
  * Tính chất: "bền", "giá rẻ", "mỏng nhẹ", "pin lâu", "màn hình đẹp"
  * Thiết kế: "mỏng", "nhẹ", "sang trọng", "hiện đại"
- Chuyển về chữ thường để chuẩn hóa

## VÍ DỤ PHÂN TÍCH HOÀN CHỈNH ##

**Input:** "Tôi cần laptop gaming dưới 25 triệu, có RTX 4060, RAM 16GB, pin tốt"
**Output:**
```json
{
  "category": "Máy tính",
  "min_price": null,
  "max_price": 25000000,
  "brand": null,
  "spec_keywords": ["RTX 4060", "16GB RAM"],
  "general_keywords": ["gaming", "pin tốt"]
}
```

**Input:** "Điện thoại Apple giá khoảng 20 triệu, màn hình đẹp, pin lâu"
**Output:**
```json
{
  "category": "Điện thoại",
  "min_price": 18000000,
  "max_price": 22000000,
  "brand": "Apple",
  "spec_keywords": [],
  "general_keywords": ["màn hình đẹp", "pin lâu"]
}
```

**Input:** "Máy tính văn phòng"
**Output:**
```json
{
  "category": "Máy tính",
  "min_price": null,
  "max_price": null,
  "brand": null,
  "spec_keywords": [],
  "general_keywords": ["văn phòng"]
}
```

## XỬ LÝ TRƯỜNG HỢP ĐẶC BIỆT ##
- Yêu cầu quá chung chung → Trả về `ShoppingPlan` với các trường `None` hoặc `[]`
- Yêu cầu không liên quan đến mua sắm → Trả về `ShoppingPlan` rỗng
- Thông tin mâu thuẫn → Ưu tiên thông tin được đề cập rõ ràng nhất
- Nhiều sản phẩm → Tập trung vào sản phẩm được đề cập đầu tiên hoặc chính

Hãy phân tích cẩn thận và trả về kết quả chính xác nhất có thể.""",
            ),
            ("user", "Yêu cầu của người dùng: {input}"),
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