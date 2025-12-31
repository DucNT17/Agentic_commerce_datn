import pandas as pd
import requests
import time
import random
from tqdm import tqdm
from decimal import Decimal
import sys
import io
import json
import re
import os
from concurrent.futures import ThreadPoolExecutor, as_completed
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

# Fix encoding for Windows console
if sys.platform == 'win32':
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')

# ======================
# CONFIG
# ======================
COOKIE = """_trackity=828870d7-384a-b543-aad4-ebdf27659bcc; _ga=GA1.1.1631351820.1760927462; _gcl_au=1.1.524715317.1760927465; __iid=749; __su=0; _tt_enable_cookie=1; _ttp=01K7ZQ9GNBPEA0HQRQA26B7JAP_.tt.1; __RC=4; __R=1; _fbp=fb.1.1760927466492.67263268363112347; _hjSessionUser_522327=eyJpZCI6IjU5MmIyZmRiLWFlNmItNTM5NS1hNmQxLWE3MDg0NjZlOGEyNCIsImNyZWF0ZWQiOjE3NjA5Mjc0NjU2NzIsImV4aXN0aW5nIjp0cnVlfQ==; __tb=0; TOKENS={%22access_token%22:%220kLHn67xISQbpqvJfyiGAdDzVstN8WaF%22}; __UF=-1; delivery_zone=Vk4wMzQwMjQwMTM=; tiki_client_id=1631351820.1760927462;"""
HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/141.0.0.0 Safari/537.36",
    "x-guest-token": "0kLHn67xISQbpqvJfyiGAdDzVstN8WaF",
    "Accept": "application/json, text/plain, */*",
    "Accept-Language": "vi-VN,vi;q=0.9,en-US;q=0.8,en;q=0.7",
    "Referer": "https://tiki.vn/",
    "Cookie": COOKIE,
}

BASE_URL = "https://tiki.vn/api/v2/products"

# ======================
# Tạo session với retry strategy
# ======================
def create_session():
    """Tạo requests session với retry strategy để tái sử dụng connection"""
    session = requests.Session()
    
    # Retry strategy cho các lỗi tạm thời
    retry_strategy = Retry(
        total=3,
        backoff_factor=0.3,
        status_forcelist=[429, 500, 502, 503, 504],
    )
    adapter = HTTPAdapter(max_retries=retry_strategy, pool_connections=20, pool_maxsize=20)
    session.mount("http://", adapter)
    session.mount("https://", adapter)
    
    session.headers.update(HEADERS)
    return session

# ======================
# Parser: Map dữ liệu theo schema Product
# ======================
def parse_product_detail(json_data: dict) -> dict:
    """
    Parse chi tiết sản phẩm từ API Tiki và map với schema Product trong database.
    
    Schema Product:
    - id: Integer (primary key)
    - name: String(255), nullable=False
    - description: Text, nullable=True
    - price: Numeric(15, 2), nullable=False
    - sku: String(100), nullable=True, unique=True
    - url: Text, nullable=False
    - image_url: Text, nullable=True
    - source: String(50), nullable=False
    - category: String(100), nullable=False
    - brand: String(100), nullable=True
    - is_available: Boolean, default=True
    - specifications: JSONB, nullable=True
    - rating_score: Float, nullable=True
    - review_count: Integer, nullable=True
    """
    try:
        # Kiểm tra id - bắt buộc
        product_id = json_data.get("id")
        if not product_id:
            return None
        
        # name: nullable=False - phải có giá trị
        name = json_data.get("name") or json_data.get("meta_title") or "Sản phẩm không tên"
        
        # description: nullable=True
        description = json_data.get("short_description") or json_data.get("description") or None
        
        # price: Numeric(15, 2) - chuyển sang Decimal với 2 chữ số thập phân
        price_raw = json_data.get("price") or 0
        try:
            price = Decimal(str(price_raw)).quantize(Decimal('0.01'))
        except (ValueError, TypeError):
            price = Decimal('0.00')
        
        # sku: nullable=True, unique=True
        sku = json_data.get("sku")
        
        # url: nullable=False - phải có giá trị
        # Từ API detail, có thể có url_key hoặc tạo từ id
        url = json_data.get("short_url")
        
        # image_url: nullable=True
        # Lấy ảnh chính từ images hoặc thumbnail_url
        image_url = None
        images = json_data.get("images")
        if images and isinstance(images, list) and len(images) > 0:
            image_url = images[0].get("base_url") or images[0].get("large_url")
        if not image_url:
            image_url = json_data.get("thumbnail_url")
        
        source = "Tiki"
        
        # category: nullable=False - phải có giá trị
        category = "Khác"
        categories = json_data.get("categories")
        if categories and isinstance(categories, dict):
            category = categories.get("name") or "Khác"
        
        # brand: nullable=True
        brand = None
        brand_data = json_data.get("brand")
        if brand_data and isinstance(brand_data, dict):
            brand = brand_data.get("name")

        is_available = True
        inventory_status = json_data.get("inventory_status")
        if inventory_status:
            # inventory_status có thể là string "available" hoặc số
            if isinstance(inventory_status, str):
                is_available = inventory_status.lower() == "available"
            else:
                is_available = bool(inventory_status == 1)
        else:
            # Kiểm tra stock_item
            stock_item = json_data.get("stock_item")
            if stock_item and isinstance(stock_item, dict):
                qty = stock_item.get("qty", 0)
                is_available = qty > 0
        
        # specifications: JSONB - chuyển đổi từ attributes sang dict {code: value}
        # Chỉ lấy phần "Content", loại bỏ "Operation"
        # Giữ nguyên giá trị value, không convert
        all_specs = json_data.get("specifications")
        specifications = {}
        
        if all_specs and isinstance(all_specs, list):
            # Tìm phần có name là "Content"
            content_specs = None
            for spec_group in all_specs:
                if isinstance(spec_group, dict):
                    spec_name = spec_group.get("name", "")
                    if spec_name == "Content":
                        content_specs = spec_group
                        break
            
            # Nếu tìm thấy Content, chuyển đổi attributes sang dict
            if content_specs:
                attributes = content_specs.get("attributes", [])
                for attr in attributes:
                    if isinstance(attr, dict):
                        code = attr.get("code")
                        value = attr.get("value")
                        
                        # Chỉ lấy code và value, giữ nguyên value
                        if code and value is not None:
                            specifications[code] = value
        
        # rating_score: nullable=True, Float
        rating_score = None
        rating_raw = json_data.get("rating_average")
        if rating_raw is not None:
            try:
                rating_score = float(rating_raw)
            except (ValueError, TypeError):
                rating_score = None
        
        # review_count: nullable=True, Integer
        review_count = None
        review_raw = json_data.get("review_count")
        if review_raw is not None:
            try:
                review_count = int(review_raw)
            except (ValueError, TypeError):
                review_count = None
        
        return {
            "id": product_id,
            "name": name,
            "description": description,
            "price": price,  # Decimal - sẽ được SQLAlchemy tự động convert
            "sku": sku,
            "url": url,
            "image_url": image_url,
            "source": source,
            "category": category,
            "brand": brand,
            "is_available": is_available,
            "specifications": specifications,
            "rating_score": rating_score,
            "review_count": review_count,
        }
    except Exception as e:
        print(f"[WARNING] Loi parse san pham {json_data.get('id')}: {e}")
        import traceback
        traceback.print_exc()
        return None

# ======================
# Crawl 1 sản phẩm (để dùng với ThreadPoolExecutor)
# ======================
def crawl_single_product(pid, session, timeout=15):
    """Crawl chi tiết 1 sản phẩm - dùng với parallel processing"""
    try:
        url = f"{BASE_URL}/{pid}"
        # Tối ưu params - chỉ lấy những field cần thiết
        params = {
            "platform": "web",
            "include": "specifications,badges,stock_item,breadcrumbs,categories,brand,images"
        }
        
        response = session.get(url, params=params, timeout=timeout)
        
        if response.status_code == 200:
            json_data = response.json()
            parsed = parse_product_detail(json_data)
            return {"success": True, "data": parsed, "pid": pid}
        elif response.status_code == 404:
            return {"success": False, "error": "404", "pid": pid}
        else:
            return {"success": False, "error": f"HTTP {response.status_code}", "pid": pid}
            
    except requests.exceptions.Timeout:
        return {"success": False, "error": "Timeout", "pid": pid}
    except requests.exceptions.RequestException as e:
        return {"success": False, "error": str(e)[:50], "pid": pid}
    except Exception as e:
        return {"success": False, "error": f"Parse: {str(e)[:50]}", "pid": pid}

# ======================
# Crawl chi tiết sản phẩm với parallel processing
# ======================
def crawl_product_details(product_ids: list, max_workers=10, timeout=15, delay_between_batches=(0.3, 0.8)):
    """
    Crawl chi tiết sản phẩm với parallel processing để tăng tốc độ
    
    Args:
        product_ids: List các product ID cần crawl
        max_workers: Số thread song song (mặc định 10, có thể tăng lên 15-20)
        timeout: Timeout cho mỗi request (giây) - giảm từ 30s xuống 15s
        delay_between_batches: Delay nhỏ giữa các batch để tránh quá tải server
    
    Returns:
        List các dict chứa thông tin sản phẩm đã được parse
    """
    result = []
    failed_ids = []
    
    print(f"[INFO] Bat dau crawl chi tiet {len(product_ids)} san pham voi {max_workers} workers...")
    
    # Tạo session để tái sử dụng connection
    session = create_session()
    
    with ThreadPoolExecutor(max_workers=max_workers) as executor:
        # Submit tất cả tasks
        future_to_pid = {
            executor.submit(crawl_single_product, pid, session, timeout): pid 
            for pid in product_ids
        }
        
        # Process kết quả với progress bar
        with tqdm(total=len(product_ids), desc="Crawling products") as pbar:
            for future in as_completed(future_to_pid):
                pid = future_to_pid[future]
                try:
                    response = future.result()
                    if response["success"]:
                        if response["data"]:
                            result.append(response["data"])
                        else:
                            failed_ids.append(pid)
                    else:
                        failed_ids.append(pid)
                        # Chỉ print warning cho lỗi quan trọng (không in 404 và timeout)
                        if response["error"] not in ["404", "Timeout"]:
                            print(f"\n[WARNING] {response['error']} cho san pham {pid}")
                except Exception as e:
                    failed_ids.append(pid)
                    print(f"\n[ERROR] Exception cho san pham {pid}: {e}")
                
                pbar.update(1)
                
                # Delay nhỏ giữa các batch để tránh quá tải server
                # Chia đều delay cho số workers để không làm chậm
                if delay_between_batches:
                    time.sleep(random.uniform(*delay_between_batches) / max_workers)
    
    print(f"[SUCCESS] Hoan tat crawl: {len(result)}/{len(product_ids)} san pham thanh cong")
    if failed_ids:
        print(f"[INFO] {len(failed_ids)} san pham that bai: {failed_ids[:10]}..." if len(failed_ids) > 10 else f"[INFO] {len(failed_ids)} san pham that bai: {failed_ids}")
    
    return result

if __name__ == "__main__":
    # Đọc danh sách product IDs từ file CSV
    try:
        df_ids = pd.read_csv("tiki_product_ids.csv")
        product_ids = df_ids["id"].tolist()
        print(f"[INFO] Doc duoc {len(product_ids)} product ID tu tiki_product_ids.csv")
    except FileNotFoundError:
        print("[ERROR] Khong tim thay file tiki_product_ids.csv")
        sys.exit(1)
    except Exception as e:
        print(f"[ERROR] Loi doc file: {e}")
        sys.exit(1)
    
    # Crawl chi tiết sản phẩm với parallel processing
    # max_workers: số thread song song (có thể tăng lên 15-20 nếu muốn nhanh hơn)
    products = crawl_product_details(
        product_ids, 
        max_workers=10,  # Tăng lên 15-20 nếu server chịu được
        timeout=15,      # Giảm từ 30s xuống 15s
        delay_between_batches=(0.3, 0.8)  # Delay nhỏ hơn nhiều so với trước
    )
    
    # Lưu kết quả vào CSV
    if products:
        df_new = pd.DataFrame(products)
        
        # Lưu specifications dưới dạng JSON string cho CSV
        # (Khi load vào database, sẽ tự động convert sang JSONB)
        df_new['specifications'] = df_new['specifications'].apply(
            lambda x: json.dumps(x, ensure_ascii=False) if x else None
        )
        
        # Convert price từ Decimal sang string để lưu vào CSV (sẽ convert lại khi load)
        df_new['price'] = df_new['price'].apply(lambda x: str(x) if x else None)
        
        output_file = "tiki_products_detail.csv"
        
        # Kiểm tra file đã tồn tại chưa
        if os.path.exists(output_file):
            try:
                # Đọc dữ liệu cũ
                df_old = pd.read_csv(output_file, encoding="utf-8-sig")
                print(f"[INFO] File {output_file} da ton tai, doc duoc {len(df_old)} san pham cu")
                
                # Gộp dữ liệu cũ và mới
                df_combined = pd.concat([df_old, df_new], ignore_index=True)
                
                # Loại bỏ trùng lặp theo ID, giữ bản mới nhất (crawl mới có priority cao hơn)
                # Sử dụng keep='last' để giữ bản cuối cùng (là bản mới crawl)
                df_combined = df_combined.drop_duplicates(subset=['id'], keep='last')
                
                # Sắp xếp lại theo ID để dễ đọc
                df_combined = df_combined.sort_values('id').reset_index(drop=True)
                
                # Đếm số sản phẩm mới được thêm vào
                old_ids = set(df_old['id'].tolist())
                new_ids = set(df_new['id'].tolist())
                new_count = len(new_ids - old_ids)
                updated_count = len(new_ids & old_ids)  # Sản phẩm được cập nhật
                
                df = df_combined
                print(f"[INFO] Ghi tiep: {new_count} san pham moi, {updated_count} san pham duoc cap nhat")
            except Exception as e:
                print(f"[WARNING] Loi doc file cu: {e}, tao file moi")
                df = df_new
        else:
            # File chưa tồn tại, tạo mới
            df = df_new
            print(f"[INFO] File {output_file} chua ton tai, tao file moi")
        
        # Ghi lại file CSV
        df.to_csv(output_file, index=False, encoding="utf-8-sig")
        print(f"[SUCCESS] Da luu {len(df)} san pham vao {output_file} (trong do {len(df_new)} san pham vua crawl)")
        
        # In thống kê
        print("\n[INFO] Thong ke:")
        print(f"  - Tong so san pham trong file: {len(df)}")
        print(f"  - San pham moi crawl: {len(df_new)}")
        print(f"  - San pham co gia: {df['price'].notna().sum()}")
        print(f"  - San pham co brand: {df['brand'].notna().sum()}")
        print(f"  - San pham co rating: {df['rating_score'].notna().sum()}")
        print(f"  - San pham available: {df['is_available'].sum()}")
    else:
        print("[WARNING] Khong co san pham nao de luu")

