# Thư mục CSV Data

Thư mục này chứa các file CSV để import vào database.

## Cấu trúc file CSV cho Products

File CSV cho bảng `products` nên có các cột sau:

### Các cột bắt buộc

- `name`: Tên sản phẩm (string)
- `price`: Giá sản phẩm (number, ví dụ: 1000000.00)
- `url`: Link sản phẩm (string)
- `source`: Nguồn dữ liệu (string, ví dụ "tiki", "shopee", "ebay")
- `category`: Danh mục sản phẩm (string, ví dụ: "Điện thoại", "Máy tính")

### Các cột tùy chọn

- `description`: Mô tả sản phẩm (text)
- `sku`: Mã SKU (string)
- `image_url`: Link ảnh sản phẩm (string)
- `brand`: Thương hiệu (string)
- `is_available`: Còn hàng hay không (true/false, default: true)
- `rating_score`: Điểm đánh giá (float, 0-5)
- `review_count`: Số lượng đánh giá (integer)
- `specifications`: Thông số kỹ thuật (JSON string, ví dụ: `{"ram": "8GB", "storage": "256GB"}`)
