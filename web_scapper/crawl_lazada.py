"""
Lazada Web Scraper - Full Mode
Crawl dữ liệu sản phẩm Điện thoại và Laptop từ Lazada.vn
Sử dụng undetected-chromedriver để bypass anti-bot protection
"""

import undetected_chromedriver as uc
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.common.exceptions import TimeoutException, NoSuchElementException
import pandas as pd
import time
import random
import json
import re
import os
from datetime import datetime
from tqdm import tqdm

# ======================
# Configuration
# ======================        
CATEGORIES = {
    "Điện thoại Smartphone": "https://www.lazada.vn/dien-thoai-di-dong/",
    "Laptop Truyền Thống": "https://www.lazada.vn/laptop/"
}

MAX_PAGES_PER_CATEGORY = 30 # Số trang tối đa crawl mỗi category
MAX_PRODUCTS_PER_CATEGORY = 2400 # Số sản phẩm tối đa mỗi category
OUTPUT_FILE = "lazada_products.csv"

# ============ SPEED OPTIONS ============
QUICK_MODE = False  # True = chỉ crawl listing (NHANH), False = crawl cả detail (CHẬM)
HEADLESS = False   # True = không hiện browser (nhanh hơn, nhưng dễ bị block)

# Delay settings (giây) - GIẢM để tăng tốc
PAGE_LOAD_DELAY = (1, 2)      # Delay sau khi load trang
SCROLL_DELAY = (0.3, 0.5)     # Delay khi cuộn
DETAIL_PAGE_DELAY = (1, 2)    # Delay khi crawl detail (chỉ dùng nếu QUICK_MODE=False)


# ======================
# Driver Setup
# ======================
def setup_driver():
    """Khởi tạo undetected Chrome driver với options phù hợp"""
    options = uc.ChromeOptions()
    options.add_argument("--disable-blink-features=AutomationControlled")
    options.add_argument("--disable-extensions")
    options.add_argument("--disable-popup-blocking")
    options.add_argument("--start-maximized")
    options.add_argument("--lang=vi-VN")
    
    if HEADLESS:
        options.add_argument("--headless=new")
        options.add_argument("--window-size=1920,1080")
    
    # Tắt notifications và images để tăng tốc
    prefs = {
        "profile.default_content_setting_values.notifications": 2,
        "profile.default_content_setting_values.geolocation": 2,
        "profile.managed_default_content_settings.images": 2 if HEADLESS else 1,  # Tắt ảnh khi headless
    }
    options.add_experimental_option("prefs", prefs)
    
    driver = uc.Chrome(options=options)
    driver.implicitly_wait(5)  # Giảm implicit wait
    return driver

# ======================
# Helper Functions
# ======================
def random_delay(delay_range):
    """Delay ngẫu nhiên trong khoảng cho trước"""
    time.sleep(random.uniform(*delay_range))

def scroll_page(driver, scroll_pause=1):
    """Cuộn trang từ từ để trigger lazy loading"""
    last_height = driver.execute_script("return document.body.scrollHeight")
    
    # Cuộn từng phần
    current_position = 0
    scroll_step = 500
    
    while current_position < last_height:
        current_position += scroll_step
        driver.execute_script(f"window.scrollTo(0, {current_position});")
        random_delay(SCROLL_DELAY)
        
        # Cập nhật chiều cao trang (có thể thay đổi do lazy loading)
        new_height = driver.execute_script("return document.body.scrollHeight")
        if new_height > last_height:
            last_height = new_height

def extract_product_id(url):
    """Trích xuất product ID từ URL Lazada"""
    # Pattern: -i[product_id]-s[sku].html hoặc tương tự
    match = re.search(r'-i(\d+)-s(\d+)', url)
    if match:
        return match.group(1)
    
    # Pattern khác: products/[name]-i[id].html
    match = re.search(r'-i(\d+)\.html', url)
    if match:
        return match.group(1)
    
    # Fallback: dùng hash của URL
    return str(hash(url) % 10**10)

def extract_sku(url):
    """Trích xuất SKU từ URL Lazada"""
    match = re.search(r'-i\d+-s(\d+)', url)
    if match:
        return match.group(1)
    return ""

def parse_price(price_text):
    """Chuyển đổi giá từ text sang số"""
    if not price_text:
        return 0.0
    # Loại bỏ ký tự không phải số
    price_str = re.sub(r'[^\d]', '', price_text)
    try:
        return float(price_str)
    except:
        return 0.0

def safe_get_text(element, selector, default=""):
    """Lấy text từ element một cách an toàn"""
    try:
        el = element.find_element(By.CSS_SELECTOR, selector)
        return el.text.strip()
    except:
        return default

def safe_get_attribute(element, selector, attr, default=""):
    """Lấy attribute từ element một cách an toàn"""
    try:
        el = element.find_element(By.CSS_SELECTOR, selector)
        return el.get_attribute(attr) or default
    except:
        return default

# ======================
# Listing Page Crawler
# ======================
def get_products_from_listing(driver, category):
    """Lấy danh sách sản phẩm từ trang listing"""
    products = []
    
    # Danh sách selectors để thử (Lazada thay đổi class thường xuyên)
    PRODUCT_SELECTORS = [
        'div[data-qa-locator="product-item"]',
        '.Bm3ON',  # Alternative selector
        '[data-tracking="product-card"]',
        '.qmXQo',  # Grid item
        'div[data-item-id]',
    ]
    
    print(f"[DEBUG] Đang đợi products load...")
    
    # Thử từng selector
    product_selector = None
    for selector in PRODUCT_SELECTORS:
        try:
            WebDriverWait(driver, 10).until(
                EC.presence_of_element_located((By.CSS_SELECTOR, selector))
            )
            product_selector = selector
            print(f"[DEBUG] Tìm thấy products với selector: {selector}")
            break
        except TimeoutException:
            continue
    
    if not product_selector:
        print(f"[WARNING] Không tìm thấy sản phẩm với bất kỳ selector nào")
        # Chụp screenshot để debug
        try:
            screenshot_path = f"debug_screenshot_{int(time.time())}.png"
            driver.save_screenshot(screenshot_path)
            print(f"[DEBUG] Đã lưu screenshot: {screenshot_path}")
            
            # Kiểm tra xem có captcha không
            page_source = driver.page_source.lower()
            if 'captcha' in page_source or 'verify' in page_source or 'robot' in page_source:
                print("[WARNING] Phát hiện captcha! Vui lòng giải captcha trong browser rồi nhấn Enter...")
                input("Nhấn Enter sau khi đã giải captcha...")
                # Thử lại sau khi giải captcha
                return get_products_from_listing(driver, category)
        except Exception as e:
            print(f"[ERROR] Không thể chụp screenshot: {e}")
        return products
    
    # Cuộn trang để load toàn bộ sản phẩm
    scroll_page(driver)
    random_delay(PAGE_LOAD_DELAY)
    
    # Lấy tất cả product cards
    product_cards = driver.find_elements(By.CSS_SELECTOR, product_selector)
    
    for card in tqdm(product_cards, desc="Parsing listing", unit="sp", leave=False):
        try:
            # Lấy thông tin cơ bản - thử nhiều cách
            name = ""
            for name_sel in ['a[title]', '.RfADt a', 'a[href*="/products/"]', '.title', 'a']:
                name = safe_get_text(card, name_sel, "") or safe_get_attribute(card, name_sel, 'title', "")
                if name:
                    break
            
            # Giá - thử nhiều cách
            price_text = ""
            for price_sel in ['.ooOxS', '.aBrP0', 'span[class*="price"]', '.price']:
                price_text = safe_get_text(card, price_sel, "")
                if price_text and '₫' in price_text:
                    break
            price = parse_price(price_text)
            
            # URL sản phẩm
            product_url = safe_get_attribute(card, 'a', 'href', "")
            if product_url and not product_url.startswith('http'):
                product_url = "https:" + product_url if product_url.startswith('//') else "https://www.lazada.vn" + product_url
            
            # Image URL
            image_url = safe_get_attribute(card, 'img', 'src', "")
            if not image_url:
                image_url = safe_get_attribute(card, 'img', 'data-src', "")
            
            # Rating và review
            rating_text = safe_get_text(card, '.qz_6W', "0")
            try:
                rating_score = float(rating_text) if rating_text else 0.0
            except:
                rating_score = 0.0
            
            review_text = safe_get_text(card, '._1cEkb', "0")
            review_count = int(re.sub(r'[^\d]', '', review_text) or 0)
            
            if name and product_url:
                products.append({
                    "id": extract_product_id(product_url),
                    "name": name,
                    "price": price,
                    "sku": extract_sku(product_url),
                    "url": product_url,
                    "image_url": image_url,
                    "source": "Lazada",
                    "category": category,
                    "rating_score": rating_score,
                    "review_count": review_count
                })
        except Exception as e:
            continue
    
    return products


def go_to_next_page(driver):
    """Chuyển sang trang tiếp theo, return False nếu không có trang tiếp"""
    try:
        next_button = driver.find_element(By.CSS_SELECTOR, '.ant-pagination-next:not(.ant-pagination-disabled)')
        next_button.click()
        random_delay(PAGE_LOAD_DELAY)
        return True
    except:
        return False

# ======================
# Detail Page Crawler
# ======================
def get_product_details(driver, product):
    """Crawl chi tiết sản phẩm từ trang product detail"""
    try:
        driver.get(product["url"])
        random_delay(DETAIL_PAGE_DELAY)
        
        # Đợi trang load
        WebDriverWait(driver, 15).until(
            EC.presence_of_element_located((By.CSS_SELECTOR, 'body'))
        )
        
        # Cuộn xuống để load specifications
        driver.execute_script("window.scrollTo(0, 500);")
        random_delay(SCROLL_DELAY)
        
        # Description
        description = ""
        try:
            desc_el = driver.find_element(By.CSS_SELECTOR, '.pdp-product-desc')
            description = desc_el.text[:500] if desc_el.text else ""  # Giới hạn 500 ký tự
        except:
            pass
        
        # Brand
        brand = ""
        try:
            brand_el = driver.find_element(By.CSS_SELECTOR, 'a[data-tracking="product_brand_link"]')
            brand = brand_el.text.strip()
        except:
            # Thử tìm trong specifications
            try:
                specs_els = driver.find_elements(By.CSS_SELECTOR, '.pdp-product-detail li')
                for el in specs_els:
                    if 'Thương hiệu' in el.text or 'Brand' in el.text:
                        brand = el.text.split(':')[-1].strip() if ':' in el.text else el.text
                        break
            except:
                pass
        
        # Specifications
        specifications = {}
        try:
            # Tìm bảng specifications
            spec_rows = driver.find_elements(By.CSS_SELECTOR, '.pdp-product-detail-content li, .specification-keys li')
            for row in spec_rows:
                try:
                    text = row.text
                    if ':' in text:
                        key, value = text.split(':', 1)
                        specifications[key.strip()] = value.strip()
                except:
                    continue
        except:
            pass
        
        # Thêm brand vào specifications
        if brand:
            specifications['brand'] = brand
        
        return {
            "description": description,
            "brand": brand,
            "is_available": True,
            "specifications": json.dumps(specifications, ensure_ascii=False) if specifications else "{}"
        }
        
    except Exception as e:
        print(f"[ERROR] Lỗi crawl detail page: {e}")
        return {
            "description": "",
            "brand": "",
            "is_available": True,
            "specifications": "{}"
        }

# ======================
# Main Crawler
# ======================
def crawl_category(driver, category_name, category_url, max_pages=MAX_PAGES_PER_CATEGORY, max_products=MAX_PRODUCTS_PER_CATEGORY):
    """Crawl tất cả sản phẩm từ 1 category"""
    print(f"\n[INFO] Bắt đầu crawl category: {category_name}")
    print(f"[INFO] URL: {category_url}")
    
    all_products = []
    total_saved = 0
    
    # Truy cập trang category
    driver.get(category_url)
    random_delay(PAGE_LOAD_DELAY)
    
    # Crawl từng trang
    for page in range(1, max_pages + 1):
        print(f"[INFO] Đang crawl trang {page}/{max_pages}...")
        
        products = get_products_from_listing(driver, category_name)
        
        if products:
            print(f"[INFO] Trang {page}: {len(products)} sản phẩm")
            
            # FULL_MODE: crawl details ngay cho trang này
            if not QUICK_MODE:
                for p in tqdm(products, desc=f"Trang {page} - Chi tiết", unit="sp"):
                    details = get_product_details(driver, p)
                    p.update(details)
                    random_delay(DETAIL_PAGE_DELAY)
                    
                # Quay lại trang listing để tiếp tục
                driver.get(category_url + f"?page={page + 1}" if page < max_pages else category_url)
                random_delay(PAGE_LOAD_DELAY)
            else:
                # QUICK_MODE: thêm default values
                for p in products:
                    p["description"] = ""
                    p["brand"] = ""
                    p["is_available"] = True
                    p["specifications"] = "{}"
            
            # Lưu ngay vào CSV sau mỗi trang (CẢ 2 MODE)
            append_to_csv(products)
            all_products.extend(products)
            print(f"[INFO] Tổng đã lưu: {len(all_products)} sản phẩm")
        
        # Kiểm tra đã đủ số lượng chưa
        if len(all_products) >= max_products:
            print(f"[INFO] Đã đạt giới hạn {max_products} sản phẩm")
            break
        
        # Chuyển trang tiếp (chỉ cho QUICK_MODE, FULL_MODE đã navigate ở trên)
        if page < max_pages and QUICK_MODE:
            if not go_to_next_page(driver):
                print(f"[INFO] Không còn trang tiếp theo")
                break
    
    print(f"[INFO] Tổng cộng {len(all_products)} sản phẩm từ category {category_name}")
    return all_products

def crawl_product_details(driver, products):
    """Crawl chi tiết cho danh sách sản phẩm và lưu ngay vào CSV"""
    print(f"\n[INFO] Bắt đầu crawl chi tiết {len(products)} sản phẩm...")
    
    batch_size = 5  # Lưu mỗi 5 sản phẩm
    batch = []
    
    for i, product in enumerate(tqdm(products, desc="Crawling details")):
        details = get_product_details(driver, product)
        product.update(details)
        batch.append(product)
        
        # Lưu mỗi batch_size sản phẩm
        if len(batch) >= batch_size:
            append_to_csv(batch)
            batch = []
        
        random_delay(DETAIL_PAGE_DELAY)
    
    # Lưu phần còn lại
    if batch:
        append_to_csv(batch)
    
    return products

# Columns order cho CSV
COLUMNS_ORDER = [
    "id", "name", "description", "price", "sku", "url", "image_url",
    "source", "category", "brand", "is_available", "specifications",
    "rating_score", "review_count"
]

def init_csv(filename=OUTPUT_FILE):
    """Khởi tạo file CSV với header nếu chưa tồn tại"""
    if not os.path.exists(filename):
        df = pd.DataFrame(columns=COLUMNS_ORDER)
        df.to_csv(filename, index=False, encoding="utf-8-sig")
        print(f"[INFO] Đã tạo file CSV mới: {filename}")

def append_to_csv(products, filename=OUTPUT_FILE):
    """Ghi thêm sản phẩm vào CSV (incremental save)"""
    if not products:
        print(" append_to_csv: No products to save")
        return
    
    # Copy products để tránh reference issues
    products_copy = [dict(p) for p in products]
    df_new = pd.DataFrame(products_copy)
    
    # Đảm bảo có tất cả columns
    for col in COLUMNS_ORDER:
        if col not in df_new.columns:
            df_new[col] = ""
    
    df_new = df_new[COLUMNS_ORDER]
    
    # Kiểm tra file có tồn tại và có data không
    file_exists = os.path.exists(filename)
    file_has_data = file_exists and os.path.getsize(filename) > 100  # > 100 bytes (not just header)
    
    if file_has_data:
        try:
            df_old = pd.read_csv(filename, encoding="utf-8-sig")
            old_urls = set(df_old['url'].tolist()) if 'url' in df_old.columns else set()
            
            # Tách sản phẩm mới và sản phẩm cần update
            new_products = df_new[~df_new['url'].isin(old_urls)]
            update_products = df_new[df_new['url'].isin(old_urls)]
            
            # Nếu có sản phẩm cần update (đã có description mới)
            if len(update_products) > 0:
                # Xóa các row cũ có cùng URL
                df_old = df_old[~df_old['url'].isin(update_products['url'])]
                # Thêm cả old, updated, và new
                df_combined = pd.concat([df_old, update_products, new_products], ignore_index=True)
                df_combined.to_csv(filename, index=False, encoding="utf-8-sig")
                print(f"[SAVED] Updated {len(update_products)}, Added {len(new_products)} -> {filename}")
                return
            
            # Chỉ có sản phẩm mới
            if len(new_products) > 0:
                new_products.to_csv(filename, mode='a', header=False, index=False, encoding="utf-8-sig")
                print(f"[SAVED] +{len(new_products)} sản phẩm -> {filename}")
        except Exception as e:
            print(f"[ERROR] append_to_csv error: {e}")
            # Fallback: append tất cả
            df_new.to_csv(filename, mode='a', header=False, index=False, encoding="utf-8-sig")
            print(f"[SAVED] +{len(df_new)} sản phẩm (fallback) -> {filename}")
    else:
        # File chưa có hoặc rỗng - ghi mới
        df_new.to_csv(filename, mode='a', header=not file_exists, index=False, encoding="utf-8-sig")
        print(f"[SAVED] +{len(df_new)} sản phẩm -> {filename}")

def save_to_csv(products, filename=OUTPUT_FILE):
    """Lưu dữ liệu vào file CSV (dùng cuối cùng để dedupe)"""
    if not products:
        print("[WARNING] Không có sản phẩm để lưu")
        return
    
    # Đọc file hiện tại và dedupe
    try:
        if os.path.exists(filename):
            df = pd.read_csv(filename, encoding="utf-8-sig")
            df = df.drop_duplicates(subset=['url'], keep='last')
            df.to_csv(filename, index=False, encoding="utf-8-sig")
            print(f"[SUCCESS] Đã dedupe, tổng: {len(df)} sản phẩm trong {filename}")
    except Exception as e:
        print(f"[WARNING] Lỗi dedupe: {e}")

def main():
    """Main entry point"""
    mode_name = "QUICK MODE (listing only)" if QUICK_MODE else "FULL MODE (listing + detail)"
    print("=" * 60)
    print(f"LAZADA WEB SCRAPER - {mode_name}")
    print("=" * 60)
    print(f"Categories: {list(CATEGORIES.keys())}")
    print(f"Max pages per category: {MAX_PAGES_PER_CATEGORY}")
    print(f"Max products per category: {MAX_PRODUCTS_PER_CATEGORY}")
    print(f"Headless: {HEADLESS}")
    print(f"Output file: {OUTPUT_FILE}")
    print(f"Incremental save: ENABLED")
    print("=" * 60)
    
    driver = None
    all_products = []
    
    try:
        # Khởi tạo file CSV
        init_csv()
        
        # Khởi tạo driver
        print("\n[INFO] Khởi tạo Chrome driver...")
        driver = setup_driver()
        
        # Crawl từng category
        for category_name, category_url in CATEGORIES.items():
            products = crawl_category(driver, category_name, category_url)
            all_products.extend(products)
        
        print(f"\n[INFO] Tổng cộng: {len(all_products)} sản phẩm từ tất cả categories")
        
        # Dữ liệu đã được lưu incremental, chỉ cần dedupe cuối cùng

        # Dedupe cuối cùng
        save_to_csv(all_products)
        
    except Exception as e:
        print(f"[ERROR] Lỗi trong quá trình crawl: {e}")
        import traceback
        traceback.print_exc()
        
    finally:
        if driver:
            print("\n[INFO] Đóng browser...")
            driver.quit()
    
    print("\n[DONE] Hoàn tất!")

if __name__ == "__main__":
    main()
