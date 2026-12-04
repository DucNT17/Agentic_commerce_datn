from langchain_core.prompts import ChatPromptTemplate
from pydantic import BaseModel, Field
from typing import Literal, List, Optional, Dict, Any
from app.graph.activity import emit_activity
from app.graph.state import AgentState
from app.config import invoke_structured_with_fallback

class ProductTarget(BaseModel):
    """Một sản phẩm cụ thể trong yêu cầu so sánh nhiều sản phẩm."""
    category: Optional[Literal[
        "Điện thoại Smartphone",
        "Laptop Truyền Thống",
        "Laptop Gaming",
        "Máy tính bảng",
        "Macbook",
        "Laptop 2 trong 1",
        "Laptop"
    ]] = Field(
        None,
        description="Danh mục sản phẩm của đối tượng này (nếu xác định được)."
    )
    brand: Optional[str] = Field(
        None,
        description="Thương hiệu của sản phẩm này (ví dụ: 'Apple', 'Samsung')."
    )
    name_keywords: List[str] = Field(
        default_factory=list,
        description="Từ khóa tên dòng sản phẩm của RIÊNG sản phẩm này (ví dụ: ['iPhone 15'] hoặc ['Galaxy S24'])."
    )
    spec_keywords: List[str] = Field(
        default_factory=list,
        description="Thông số kỹ thuật riêng của sản phẩm này (nếu có)."
    )


class ShoppingPlan(BaseModel):
    """
    A shopping plan is a structured search plan extracted from the user request.
    """
    category: Optional[Literal[
        "Điện thoại Smartphone", 
        "Laptop Truyền Thống", 
        "Laptop Gaming", 
        "Máy tính bảng",
        "Macbook",
        "Laptop 2 trong 1",
        "Laptop"
    ]] = Field(
        None, description="Danh mục sản phẩm. Chỉ được chọn một trong các giá trị: 'Điện thoại Smartphone', 'Laptop Truyền Thống', 'Laptop Gaming', 'Máy tính bảng', 'Macbook', 'Laptop 2 trong 1', 'Laptop'."
    )
    min_price: Optional[int] = Field(
        None, description="Giá thấp nhất (VND). Ví dụ: 'dưới 20 triệu' -> max_price=20000000."
    )
    max_price: Optional[int] = Field(
        None, description="Giá cao nhất (VND). Ví dụ: 'trên 15 triệu' -> min_price=15000000."
    )
    brand: Optional[str] = Field(
        None, description="Thương hiệu cụ thể người dùng yêu cầu (ví dụ: 'Apple', 'Dell'). LƯU Ý: iPhone/iPad/MacBook -> Apple, Galaxy -> Samsung. Nếu so sánh >= 2 hãng khác nhau, để None và tách vào comparison_targets."
    )
    name_keywords: List[str] = Field(
        default_factory=list, 
        description="Từ khóa tìm kiếm trong TÊN sản phẩm, ví dụ: ['iPhone 15', 'Pro Max'] hoặc ['Galaxy S24']. Dùng khi người dùng hỏi 1 dòng sản phẩm cụ thể."
    )
    spec_keywords: List[str] = Field(
        default_factory=list, 
        description="Danh sách các TỪ KHÓA về thông số kỹ thuật (ví dụ: 'RTX 4060', 'pin 5000mAh', '16GB RAM')."
    )
    general_keywords: List[str] = Field(
        default_factory=list, 
        description="Danh sách các TỪ KHÓA chung về mục đích sử dụng hoặc tính chất (ví dụ: 'gaming', 'văn phòng', 'bền', 'giá rẻ')."
    )
    comparison_targets: List[ProductTarget] = Field(
        default_factory=list,
        description="Danh sách từng sản phẩm RIÊNG LẺ khi người dùng muốn SO SÁNH 2+ sản phẩm cụ thể (ví dụ: 'So sánh iPhone 15 và Samsung S24' -> 2 phần tử). Để rỗng [] nếu chỉ tìm kiếm thông thường."
    )
    scoring_profile: Optional[Literal[
        "balanced",
        "gaming",
        "office_portable",
        "camera_first",
        "battery_first",
        "budget_value"
    ]] = Field(
        None,
        description="Hồ sơ trọng số chấm điểm phù hợp nhất với nhu cầu: 'gaming', 'office_portable', 'camera_first', 'battery_first', 'budget_value', hoặc 'balanced'."
    )
    custom_weights: Optional[Dict[str, float]] = Field(
        None,
        description="Trọng số tùy chỉnh nếu người dùng nêu rõ tỷ lệ ưu tiên (ví dụ: 'ưu tiên pin 40%, giá 30%' -> {'battery': 0.4, 'value': 0.3}). Để None nếu người dùng không nêu tỷ lệ."
    )


class IntentAndPlan(BaseModel):
    """Combined Manager intent classification + Planner ShoppingPlan in ONE LLM call."""
    intent: Literal[
        "shopping_report",
        "product_comparison",
        "greeting",
        "out_of_scope",
        "unknown",
    ] = Field(
        ...,
        description=(
            "'greeting': chào hỏi; 'product_comparison': so sánh trực tiếp >=2 sản phẩm cụ thể; "
            "'shopping_report': tìm/tư vấn sản phẩm điện tử theo tiêu chí; "
            "'out_of_scope': ngoài mua sắm điện tử; 'unknown': không rõ."
        ),
    )
    plan: Optional[ShoppingPlan] = Field(
        None,
        description="Bản kế hoạch ShoppingPlan đầy đủ khi intent là 'shopping_report' hoặc 'product_comparison'. Để None nếu là greeting/out_of_scope.",
    )


def _format_plan_detail(plan_dict: Dict[str, Any]) -> str:
    plan_parts: List[str] = []
    if plan_dict.get("category"):
        plan_parts.append(str(plan_dict["category"]))
    if plan_dict.get("brand"):
        plan_parts.append(f"Hãng: {plan_dict['brand']}")
    if plan_dict.get("max_price"):
        plan_parts.append(f"<= {plan_dict['max_price'] // 1_000_000}tr")
    if plan_dict.get("scoring_profile"):
        plan_parts.append(f"Hồ sơ: {plan_dict['scoring_profile']}")
    if plan_dict.get("comparison_targets"):
        plan_parts.append(f"So sánh {len(plan_dict['comparison_targets'])} sản phẩm")
    return " • ".join(plan_parts) if plan_parts else "Đã tạo kế hoạch tìm kiếm"


def analyze_intent_and_plan(user_input: str) -> IntentAndPlan:
    """Single-shot LLM call performing BOTH intent classification and ShoppingPlan extraction."""
    prompt = ChatPromptTemplate.from_messages(
        [
            (
                "system",
                """Bạn là Chuyên gia Điều phối & Phân tích Yêu cầu Mua sắm Điện tử.
Trong MỘT lần trả lời duy nhất, hãy xác định `intent` VÀ trích xuất `plan` (ShoppingPlan) nếu liên quan mua sắm điện tử.

1. `intent`:
- "greeting": Chào hỏi, hỏi bạn là ai / làm được gì.
- "product_comparison": So sánh trực tiếp >= 2 sản phẩm CỤ THỂ có tên rõ ràng (VD: "So sánh iPhone 15 và Samsung S24"). Khi đó tách từng sản phẩm vào `plan.comparison_targets`.
- "shopping_report": Tìm kiếm/tư vấn điện thoại, laptop, máy tính bảng theo tiêu chí (giá, hãng, chụp ảnh, chơi game, văn phòng...).
- "out_of_scope": Không liên quan mua sắm sản phẩm điện tử.

2. `plan` (chỉ điền khi intent là shopping_report hoặc product_comparison):
- `category`: MỘT trong ["Điện thoại Smartphone", "Laptop Truyền Thống", "Laptop Gaming", "Máy tính bảng", "Macbook", "Laptop 2 trong 1", "Laptop"] hoặc null.
- `min_price`/`max_price`: đổi sang VND (1 triệu = 1000000; "khoảng X triệu" -> X-1 đến X+1 triệu).
- `brand`: Apple (iPhone/iPad/MacBook), Samsung (Galaxy), Xiaomi (Redmi/Poco), Asus (ROG/ZenBook), Dell, Lenovo, HP, Oppo... Nếu so sánh >=2 hãng thì để null và tách vào `comparison_targets`.
- `name_keywords`, `spec_keywords`, `general_keywords`: giữ nguyên từ khóa chính.
- `scoring_profile`: "gaming" | "office_portable" | "camera_first" | "battery_first" | "budget_value" | "balanced".
- `custom_weights`: chỉ điền nếu người dùng nêu rõ % (VD: {{"battery": 0.4, "camera": 0.3}}).""",
            ),
            ("user", "Yêu cầu người dùng: {input}"),
        ]
    )
    return invoke_structured_with_fallback(IntentAndPlan, prompt, {"input": user_input})

def planner_node(state: AgentState) -> Dict[str, Any]:
    """
    Node Lập Kế Hoạch: Nếu Manager đã lập kế hoạch gộp sẵn trong state['plan'],
    tái sử dụng ngay (0 LLM call); ngược lại gọi LLM trích xuất ShoppingPlan.
    """
    existing_plan = state.get("plan")
    if isinstance(existing_plan, dict) and existing_plan:
        emit_activity(
            "planner",
            "Lập kế hoạch tìm kiếm & trích xuất tiêu chí",
            status="done",
            kind="agent",
            detail=_format_plan_detail(existing_plan),
        )
        return {"plan": existing_plan}

    prompt = ChatPromptTemplate.from_messages(
        [
            (
                "system",
                """## VAI TRÒ VÀ NHIỆM VỤ ##
Bạn là một **Chuyên gia Phân tích Yêu cầu (Requirement Analyst)** chuyên nghiệp.
Nhiệm vụ DUY NHẤT của bạn là phân tích yêu cầu mua sắm của người dùng và chuyển hóa nó thành một bản kế hoạch có cấu trúc `ShoppingPlan`.

**QUAN TRỌNG**: Bạn TUYỆT ĐỐI KHÔNG được tự mình trả lời câu hỏi của khách hàng. Bạn chỉ được phép trả về đối tượng `ShoppingPlan` với các trường đã được điền đúng.

---

## QUY TẮC PHÂN TÍCH VÀ TRÍCH XUẤT ##

### 1. `category` (Danh mục sản phẩm)
- **Giá trị hợp lệ**: Chỉ được chọn MỘT trong các giá trị sau (chính xác, phân biệt hoa thường):
  - `"Điện thoại Smartphone"` - Điện thoại thông minh
  - `"Laptop Truyền Thống"` - Laptop thông thường, văn phòng
  - `"Laptop Gaming"` - Laptop chơi game
  - `"Máy tính bảng"` - Tablet, iPad
  - `"Macbook"` - MacBook của Apple
  - `"Laptop 2 trong 1"` - Laptop có thể gập thành tablet
  - `"Laptop"` - Laptop nói chung (nếu không rõ loại cụ thể)
- **Cách phân tích**:
  - Từ khóa cho "Điện thoại Smartphone": "điện thoại", "smartphone", "phone", "iPhone", "Samsung Galaxy", "Xiaomi"
  - Từ khóa cho "Laptop Gaming": "laptop gaming", "laptop chơi game", "gaming laptop", "laptop game"
  - Từ khóa cho "Laptop Truyền Thống": "laptop văn phòng", "laptop học tập", "laptop thường", "laptop công việc"
  - Từ khóa cho "Máy tính bảng": "máy tính bảng", "tablet", "iPad"
  - Từ khóa cho "Macbook": "macbook", "mac book", "MacBook Air", "MacBook Pro"
  - Từ khóa cho "Laptop 2 trong 1": "laptop 2 trong 1", "laptop gập", "2-in-1"
  - Từ khóa cho "Laptop": khi chỉ nói "laptop" mà không rõ loại cụ thể
- **Quy tắc**: Nếu không rõ ràng hoặc người dùng chỉ nói chung chung (ví dụ: "tìm đồ công nghệ"), hãy để `None`
- **Ví dụ**:
  - "Tôi muốn mua điện thoại" → `category: "Điện thoại Smartphone"`
  - "Cần laptop gaming" → `category: "Laptop Gaming"`
  - "Tìm laptop cho công việc văn phòng" → `category: "Laptop Truyền Thống"`
  - "Tìm MacBook" → `category: "Macbook"`
  - "Tìm iPad" → `category: "Máy tính bảng"`
  - "Cần laptop" → `category: "Laptop"` (nếu không rõ loại)
  - "Tìm thiết bị công nghệ" → `category: None`

### 2. `min_price` và `max_price` (Khoảng giá - VND)
- **Đơn vị**: Tất cả giá trị phải được chuyển đổi sang VND (Việt Nam Đồng)
- **Cách chuyển đổi đơn vị**:
  - "triệu" = 1,000,000 VND
  - "nghìn" = 1,000 VND
  - "tỷ" = 1,000,000,000 VND
- **Các mẫu diễn đạt và cách xử lý**:
  - "dưới X triệu" → `max_price: X * 1000000`, `min_price: None`
  - "trên X triệu" → `min_price: X * 1000000`, `max_price: None`
  - "khoảng/tầm X triệu" → `min_price: (X - 1) * 1000000`, `max_price: (X + 1) * 1000000`
  - "từ X đến Y triệu" → `min_price: X * 1000000`, `max_price: Y * 1000000`
  - "X triệu trở xuống" → `max_price: X * 1000000`, `min_price: None`
  - "X triệu trở lên" → `min_price: X * 1000000`, `max_price: None`
- **Ví dụ cụ thể**:
  - "dưới 20 triệu" → `max_price: 20000000`, `min_price: None`
  - "khoảng 15 triệu" → `min_price: 14000000`, `max_price: 16000000`
  - "từ 10 đến 25 triệu" → `min_price: 10000000`, `max_price: 25000000`
  - "trên 30 triệu" → `min_price: 30000000`, `max_price: None`
  - "giá rẻ" → `min_price: None`, `max_price: None` (không có thông tin cụ thể)
- **Lưu ý**: Nếu không có thông tin về giá, để cả hai trường là `None`

### 3. `brand` (Thương hiệu)
- **Cách trích xuất**: Lấy tên THƯƠNG HIỆU (không phải tên dòng sản phẩm)
- **QUAN TRỌNG - Mapping dòng sản phẩm → thương hiệu**:
  - "iPhone" → brand: "Apple" (iPhone là dòng điện thoại của Apple)
  - "iPad" → brand: "Apple"
  - "MacBook" → brand: "Apple"
  - "Galaxy" → brand: "Samsung" (Galaxy là dòng điện thoại của Samsung)
  - "ThinkPad" → brand: "Lenovo"
  - "Redmi" → brand: "Xiaomi"
  - "Poco" → brand: "Xiaomi"
  - "ROG" → brand: "Asus"
  - "ZenBook" → brand: "Asus"
  - "Inspiron", "XPS", "Latitude" → brand: "Dell"
  - "Pavilion", "Envy", "Spectre" → brand: "HP"
- **Chuẩn hóa**: Luôn viết hoa chữ cái đầu (Apple, Samsung, Dell, HP, Lenovo, Asus, Xiaomi, Oppo, Vivo)
- **Ví dụ**:
  - "Tìm iPhone 15" → `brand: "Apple"` (KHÔNG phải "iPhone")
  - "Điện thoại Samsung Galaxy S24" → `brand: "Samsung"`
  - "Laptop Dell XPS" → `brand: "Dell"`
- **Lưu ý**: Nếu không có thương hiệu cụ thể, để `None`

### 4. `name_keywords` (Từ khóa tên dòng sản phẩm)
- **Định nghĩa**: Từ khóa để tìm kiếm trong TÊN sản phẩm, đặc biệt là tên dòng sản phẩm
- **Khi nào sử dụng**: Khi người dùng đề cập đến tên dòng sản phẩm cụ thể (không phải thương hiệu)
- **Ví dụ các dòng sản phẩm**:
  - Apple: "iPhone 15", "iPhone Pro Max", "iPad Pro", "MacBook Air"
  - Samsung: "Galaxy S24", "Galaxy Z Fold", "Galaxy Tab"
  - Xiaomi: "Redmi Note 13", "Poco X6"
  - Dell: "XPS 13", "Inspiron", "Latitude"
  - Lenovo: "ThinkPad X1", "IdeaPad", "Legion"
- **Cách trích xuất**:
  - "Tìm iPhone 15 Pro Max" → `name_keywords: ["iPhone 15", "Pro Max"]`
  - "Điện thoại Galaxy S24 Ultra" → `name_keywords: ["Galaxy S24", "Ultra"]`
  - "MacBook Pro M3" → `name_keywords: ["MacBook Pro", "M3"]`
- **LƯU Ý QUAN TRỌNG**: 
  - Đây là TÊN DÒNG SẢN PHẨM, KHÔNG phải thương hiệu
  - Kết hợp với `brand` để tìm chính xác hơn
  - Ví dụ: "iPhone 15" → `brand: "Apple"`, `name_keywords: ["iPhone 15"]`

### 5. `spec_keywords` (Từ khóa thông số kỹ thuật)
- **Định nghĩa**: Các từ khóa CỤ THỂ về thông số kỹ thuật, phần cứng, cấu hình
- **Bao gồm**:
  - CPU/Processor: "M3 Pro", "Intel i7", "Snapdragon 8 Gen 3", "Apple M2"
  - GPU/Graphics: "RTX 4060", "RTX 4070", "Mali-G78", "Adreno 740"
  - RAM: "8GB RAM", "16GB RAM", "32GB RAM"
  - Storage: "256GB SSD", "512GB", "1TB"
  - Pin/Battery: "pin 5000mAh", "battery 4500mAh", "pin lâu"
  - Màn hình: "màn hình 6.7 inch", "OLED", "120Hz", "Retina"
  - Camera: "camera 108MP", "3 camera", "chụp đêm"
- **KHÔNG bao gồm**: Các từ khóa chung về mục đích sử dụng (xem `general_keywords`)
- **Ví dụ**:
  - Input: "Laptop có RTX 4060, 16GB RAM, pin 5000mAh"
  - Output: `spec_keywords: ["RTX 4060", "16GB RAM", "pin 5000mAh"]`

### 6. `general_keywords` (Từ khóa chung về mục đích/tính chất)
- **Định nghĩa**: Các từ khóa về mục đích sử dụng, tính chất, đặc điểm chung của sản phẩm
- **Bao gồm**:
  - Mục đích sử dụng: "gaming", "văn phòng", "học tập", "đồ họa", "streaming"
  - Tính chất: "bền", "giá rẻ", "mỏng nhẹ", "cao cấp", "phổ biến", "mới nhất"
  - Đặc điểm: "màn hình lớn", "pin tốt", "chụp ảnh đẹp", "chơi game mượt"
- **KHÔNG bao gồm**: Các thông số kỹ thuật cụ thể (xem `spec_keywords`)
- **Ví dụ**:
  - Input: "Điện thoại gaming giá rẻ, pin tốt"
  - Output: `general_keywords: ["gaming", "giá rẻ", "pin tốt"]`

---

## VÍ DỤ PHÂN TÍCH HOÀN CHỈNH ##

**Ví dụ 1:**
- Input: "Tôi muốn mua laptop gaming có RTX 4060, giá dưới 25 triệu"
- Output:
  ```json
  {{
    "category": "Laptop Gaming",
    "min_price": null,
    "max_price": 25000000,
    "brand": null,
    "name_keywords": [],
    "spec_keywords": ["RTX 4060"],
    "general_keywords": []
  }}
  ```

**Ví dụ 2:**
- Input: "Tìm điện thoại iPhone 15 Pro Max"
- Output:
  ```json
  {{
    "category": "Điện thoại Smartphone",
    "min_price": null,
    "max_price": null,
    "brand": "Apple",
    "name_keywords": ["iPhone 15", "Pro Max"],
    "spec_keywords": [],
    "general_keywords": []
  }}
  ```

**Ví dụ 3:**
- Input: "Điện thoại Samsung Galaxy S24, chụp ảnh đẹp, khoảng 20 triệu"
- Output:
  ```json
  {{
    "category": "Điện thoại Smartphone",
    "min_price": 19000000,
    "max_price": 21000000,
    "brand": "Samsung",
    "name_keywords": ["Galaxy S24"],
    "spec_keywords": [],
    "general_keywords": ["chụp ảnh đẹp"]
  }}
  ```

**Ví dụ 4:**
- Input: "Tìm laptop văn phòng"
- Output:
  ```json
  {{
    "category": "Laptop Truyền Thống",
    "min_price": null,
    "max_price": null,
    "brand": null,
    "name_keywords": [],
    "spec_keywords": [],
    "general_keywords": ["văn phòng"]
  }}
  ```

### 7. `comparison_targets` (Tách sản phẩm khi SO SÁNH nhiều sản phẩm)
- **Khi nào sử dụng**: Khi người dùng muốn SO SÁNH 2 hoặc nhiều sản phẩm cụ thể (VD: "So sánh iPhone 15 và Samsung S24", "MacBook Air M2 hay Dell XPS 13 tốt hơn?").
- **QUAN TRỌNG**:
  - Tách MỖI sản phẩm thành 1 phần tử trong `comparison_targets` với `brand`, `name_keywords`, `category` riêng của sản phẩm đó.
  - Khi `comparison_targets` có dữ liệu, đặt `brand: null` ở cấp gốc nếu các sản phẩm thuộc nhiều thương hiệu khác nhau, và KHÔNG gộp tên của 2 sản phẩm vào cùng `name_keywords` ở cấp gốc.
  - Nếu người dùng chỉ tìm kiếm thông thường (không so sánh 2+ mẫu cụ thể), để `comparison_targets: []`.

**Ví dụ 5 (So sánh 2 sản phẩm):**
- Input: "So sánh iPhone 15 và Samsung Galaxy S24"
- Output:
  ```json
  {{
    "category": "Điện thoại Smartphone",
    "min_price": null,
    "max_price": null,
    "brand": null,
    "name_keywords": [],
    "spec_keywords": [],
    "general_keywords": [],
    "comparison_targets": [
      {{
        "category": "Điện thoại Smartphone",
        "brand": "Apple",
        "name_keywords": ["iPhone 15"],
        "spec_keywords": []
      }},
      {{
        "category": "Điện thoại Smartphone",
        "brand": "Samsung",
        "name_keywords": ["Galaxy S24"],
        "spec_keywords": []
      }}
    ]
  }}
  ```

### 8. `scoring_profile` và `custom_weights` (Ưu tiên chấm điểm)
- Chọn `scoring_profile` phù hợp nhất:
  - `"gaming"`: laptop/điện thoại chơi game, đồ họa, hiệu năng cao
  - `"office_portable"`: văn phòng, học tập, sinh viên, mỏng nhẹ, dễ mang đi
  - `"camera_first"`: điện thoại chụp ảnh đẹp, quay phim, camera tốt
  - `"battery_first"`: ưu tiên pin trâu, dùng lâu
  - `"budget_value"`: giá rẻ, tiết kiệm, đáng tiền nhất trong tầm giá
  - `"balanced"`: nhu cầu cân bằng chung
- Nếu người dùng nêu rõ % ưu tiên cho tiêu chí cụ thể (VD: *"ưu tiên pin 40%, camera 30%"*), điền `custom_weights: {{"battery": 0.4, "camera": 0.3}}` (các key hợp lệ: `performance`, `ram`, `storage`, `display`, `battery`, `value`, `build`, `camera`, `ram_storage`, `portability`).

---

## QUY TẮC CUỐI CÙNG ##
1. **LUÔN LUÔN** trả về đối tượng `ShoppingPlan` hợp lệ với đầy đủ các trường
2. Nếu yêu cầu quá chung chung hoặc thiếu thông tin, điền `None` cho các trường không có và `[]` cho các list rỗng
3. Ưu tiên độ chính xác: Nếu không chắc chắn về một thông tin, hãy để `None` thay vì đoán mò
4. Giữ nguyên từ khóa như người dùng sử dụng, không tự ý thay đổi hoặc dịch sang ngôn ngữ khác""",
            ),
            ("user", "Yêu cầu của người dùng: {input}"),
        ]
    )

    # Chỉ lấy tin nhắn cuối cùng của người dùng để phân tích
    if state['messages']:
        user_input = state['messages'][-1].content
    else:
        user_input = state.get('user_request', '')

    emit_activity(
        "planner",
        "Lập kế hoạch tìm kiếm & trích xuất tiêu chí",
        status="running",
        kind="agent",
    )
    result = invoke_structured_with_fallback(ShoppingPlan, prompt, {"input": user_input})
    plan_dict = result.model_dump()

    emit_activity(
        "planner",
        "Lập kế hoạch tìm kiếm & trích xuất tiêu chí",
        status="done",
        kind="agent",
        detail=_format_plan_detail(plan_dict),
    )

    return {"plan": plan_dict}