import requests
import time
import random
import pandas as pd
import sys
import io
import os
from concurrent.futures import ThreadPoolExecutor, as_completed
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry
from threading import Lock
from tqdm import tqdm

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

BASE_URL = "https://tiki.vn/api/personalish/v1/blocks/listings"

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
# Crawl 1 trang (để dùng với ThreadPoolExecutor)
# ======================
def crawl_single_page(page: int, category_id: int, url_key: str, session, timeout=15):
    """Crawl 1 trang - dùng với parallel processing"""
    params = {
        "limit": "40",
        "include": "advertisement",
        "is_mweb": "1",
        "aggregations": "2",
        "version": "home-persionalized",
        "_v": "",
        "trackity_id": "828870d7-384a-b543-aad4-ebdf27659bcc",
        "category": str(category_id),
        "page": str(page),
    }
    
    # Thêm urlKey nếu có
    if url_key:
        params["urlKey"] = url_key
    
    try:
        response = session.get(BASE_URL, params=params, timeout=timeout)
        
        if response.status_code != 200:
            return {"success": False, "page": page, "error": f"HTTP {response.status_code}", "ids": []}
        
        data = response.json()
        
        # Kiểm tra cấu trúc response
        if "data" not in data:
            return {"success": False, "page": page, "error": "No 'data' key", "ids": []}
        
        # Lấy ID từ mỗi sản phẩm
        products_data = data.get("data", [])
        page_ids = []
        
        if isinstance(products_data, list):
            for item in products_data:
                if isinstance(item, dict):
                    product_id = item.get("id")
                    if product_id:
                        page_ids.append(product_id)
        
        return {"success": True, "page": page, "ids": page_ids, "count": len(page_ids)}
        
    except requests.exceptions.Timeout:
        return {"success": False, "page": page, "error": "Timeout", "ids": []}
    except requests.exceptions.RequestException as e:
        return {"success": False, "page": page, "error": str(e)[:50], "ids": []}
    except Exception as e:
        return {"success": False, "page": page, "error": f"Parse: {str(e)[:50]}", "ids": []}

# ======================
# Crawl ID sản phẩm với parallel processing
# ======================
def crawl_product_ids(category_id: int, url_key: str = None, max_pages: int = 10, 
                      max_workers=15, timeout=15, delay_between_batches=(0.2, 0.5)):
    """
    Crawl ID sản phẩm từ category Tiki với parallel processing để tăng tốc độ
    
    Args:
        category_id: ID category (ví dụ: 1789)
        url_key: URL key của category (ví dụ: "dien-thoai-may-tinh-bang")
        max_pages: Số trang tối đa để crawl
        max_workers: Số thread song song (mặc định 15)
        timeout: Timeout cho mỗi request (giây)
        delay_between_batches: Delay nhỏ giữa các batch để tránh quá tải server
    
    Returns: List các product ID (đã sắp xếp, không trùng lặp)
    """
    product_ids = set()  # Dùng set để tránh trùng lặp
    lock = Lock()  # Lock để thread-safe khi thêm vào set
    failed_pages = []
    
    print(f"[INFO] Bat dau crawl {max_pages} trang cua category {category_id} voi {max_workers} workers...")
    
    # Tạo session để tái sử dụng connection
    session = create_session()
    
    with ThreadPoolExecutor(max_workers=max_workers) as executor:
        # Submit tất cả tasks
        future_to_page = {
            executor.submit(crawl_single_page, page, category_id, url_key, session, timeout): page 
            for page in range(1, max_pages + 1)
        }
        
        # Process kết quả với progress bar
        with tqdm(total=max_pages, desc="Crawling pages") as pbar:
            for future in as_completed(future_to_page):
                page = future_to_page[future]
                try:
                    result = future.result()
                    if result["success"]:
                        page_ids = result["ids"]
                        if page_ids:
                            # Thread-safe: thêm vào set
                            with lock:
                                product_ids.update(page_ids)
                            pbar.set_postfix({"IDs": len(product_ids), "page": page})
                        else:
                            # Trang không có sản phẩm, có thể đã hết
                            failed_pages.append(page)
                    else:
                        failed_pages.append(page)
                        # Chỉ print warning cho lỗi quan trọng
                        if result["error"] not in ["Timeout", "HTTP 404"]:
                            print(f"\n[WARNING] Trang {page}: {result['error']}")
                except Exception as e:
                    failed_pages.append(page)
                    print(f"\n[ERROR] Exception cho trang {page}: {e}")
                
                pbar.update(1)
                
                # Delay nhỏ giữa các batch để tránh quá tải server
                if delay_between_batches:
                    time.sleep(random.uniform(*delay_between_batches) / max_workers)
    
    product_ids_list = sorted(list(product_ids))  # Sắp xếp và chuyển về list
    print(f"\n[SUCCESS] Hoan tat crawl: thu duoc {len(product_ids_list)} product ID (khong trung lap)")
    if failed_pages:
        print(f"[INFO] {len(failed_pages)} trang that bai: {failed_pages[:10]}..." if len(failed_pages) > 10 else f"[INFO] {len(failed_pages)} trang that bai: {failed_pages}")
    
    return product_ids_list

# ======================
# Luu danh sach ID
# ======================
if __name__ == "__main__":
    category = 1794  # Laptop
    url_key = "may-tinh-bang"  # URL key từ đường dẫn category
    
    # Crawl ID sản phẩm với parallel processing
    # max_workers: số thread song song (có thể tăng lên 20-25 nếu server chịu được)
    product_ids = crawl_product_ids(
        category, 
        url_key=url_key, 
        max_pages=10,
        max_workers=15,  # Tăng lên 20-25 nếu muốn nhanh hơn
        timeout=15,      # Timeout cho mỗi request
        delay_between_batches=(0.2, 0.5)  # Delay nhỏ giữa các batch
    )
    
    if product_ids:
        output_file = "tiki_product_ids.csv"
        df_new = pd.DataFrame({"id": product_ids})
        
        # Kiểm tra file đã tồn tại chưa
        if os.path.exists(output_file):
            try:
                # Đọc dữ liệu cũ
                df_old = pd.read_csv(output_file, encoding="utf-8-sig")
                print(f"[INFO] File {output_file} da ton tai, doc duoc {len(df_old)} product ID cu")
                
                # Gộp dữ liệu cũ và mới
                df_combined = pd.concat([df_old, df_new], ignore_index=True)
                
                # Loại bỏ trùng lặp theo ID, giữ bản mới nhất (crawl mới có priority cao hơn)
                # Sử dụng keep='last' để giữ bản cuối cùng (là bản mới crawl)
                df_combined = df_combined.drop_duplicates(subset=['id'], keep='last')
                
                # Sắp xếp lại theo ID để dễ đọc
                df_combined = df_combined.sort_values('id').reset_index(drop=True)
                
                # Đếm số ID mới được thêm vào
                old_ids = set(df_old['id'].tolist())
                new_ids = set(df_new['id'].tolist())
                new_count = len(new_ids - old_ids)
                updated_count = len(new_ids & old_ids)  # ID được cập nhật (nếu có)
                
                df = df_combined
                print(f"[INFO] Ghi tiep: {new_count} ID moi, {updated_count} ID da ton tai (duoc cap nhat)")
            except Exception as e:
                print(f"[WARNING] Loi doc file cu: {e}, tao file moi")
                df = df_new
        else:
            # File chưa tồn tại, tạo mới
            df = df_new
            print(f"[INFO] File {output_file} chua ton tai, tao file moi")
        
        # Ghi lại file CSV
        df.to_csv(output_file, index=False, encoding="utf-8-sig")
        print(f"[SUCCESS] Da luu {len(df)} product ID vao {output_file} (trong do {len(product_ids)} ID vua crawl)")
        
    else:
        print("[WARNING] Khong co product ID nao de luu")
