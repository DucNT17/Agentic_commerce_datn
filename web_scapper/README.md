# Tiki Crawler

Công cụ crawl dữ liệu sản phẩm từ Tiki.vn với hỗ trợ xử lý song song để tăng tốc độ.

## Tính năng

- **Crawl Product IDs**: Thu thập danh sách ID sản phẩm từ các category trên Tiki
- **Crawl Product Details**: Lấy thông tin chi tiết của từng sản phẩm (tên, giá, mô tả, rating, specifications, v.v.)
- **Xử lý song song**: Sử dụng ThreadPoolExecutor để crawl nhiều sản phẩm đồng thời
- **Tự động retry**: Xử lý lỗi và retry tự động cho các request thất bại
- **Lưu CSV**: Kết quả được lưu vào file CSV với encoding UTF-8

## Yêu cầu

- Python >= 3.13
- Dependencies: pandas, requests, tqdm

## Cài đặt

```bash
pip install -e .
```

## Sử dụng

### Bước 1: Crawl Product IDs

Chạy script để thu thập ID sản phẩm từ một category:

```bash
python crawl_product_id.py
```

Cấu hình trong file:

- `category`: ID category (ví dụ: 1794)
- `url_key`: URL key của category (ví dụ: "may-tinh-bang")
- `max_pages`: Số trang tối đa để crawl
- `max_workers`: Số thread song song (mặc định: 15)

Kết quả: `tiki_product_ids.csv`

### Bước 2: Crawl Product Details

Chạy script để lấy chi tiết các sản phẩm từ file IDs:

```bash
python crawl_data_detail.py
```

Script sẽ đọc `tiki_product_ids.csv` và crawl chi tiết từng sản phẩm.

Kết quả: `tiki_products_detail.csv` với các trường:

- id, name, description, price, sku, url
- image_url, source, category, brand
- is_available, specifications, rating_score, review_count

## Lưu ý

- Script tự động loại bỏ trùng lặp và gộp dữ liệu khi chạy lại
- Có delay giữa các batch để tránh quá tải server
- Cần cập nhật COOKIE và HEADERS trong code nếu bị chặn
