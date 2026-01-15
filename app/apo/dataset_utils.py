"""
Dataset Utilities for APO Training.

This module provides utilities for:
- Loading training datasets from JSON files
- Creating sample datasets for testing
- Generating datasets from the database
- Validating dataset format
"""

import json
import random
from typing import List, Dict, Any, Optional
from pathlib import Path
from dataclasses import dataclass, asdict


@dataclass
class TrainingExample:
    """A single training example for APO."""
    user_request: str
    product_list: List[Dict[str, Any]]
    expected_sections: Optional[List[str]] = None
    quality_label: Optional[str] = None  # "poor", "fair", "good", "excellent"
    
    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


def load_training_dataset(file_path: str) -> List[Dict[str, Any]]:
    """
    Load training dataset từ JSON file.
    
    Args:
        file_path: Path đến file JSON chứa dataset
        
    Returns:
        List các training examples
    """
    with open(file_path, 'r', encoding='utf-8') as f:
        return json.load(f)


def save_training_dataset(dataset: List[Dict[str, Any]], file_path: str) -> None:
    """
    Save training dataset ra JSON file.
    
    Args:
        dataset: List các training examples
        file_path: Path để lưu file JSON
    """
    output_path = Path(file_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    
    with open(output_path, 'w', encoding='utf-8') as f:
        json.dump(dataset, f, ensure_ascii=False, indent=2)
    
    print(f"✅ Saved {len(dataset)} examples to {file_path}")


def validate_dataset(dataset: List[Dict[str, Any]]) -> tuple[bool, List[str]]:
    """
    Validate dataset format.
    
    Args:
        dataset: List các training examples
        
    Returns:
        Tuple (is_valid, list_of_errors)
    """
    required_fields = ["user_request", "product_list"]
    errors = []
    
    for idx, item in enumerate(dataset):
        for field in required_fields:
            if field not in item:
                errors.append(f"Example {idx}: Missing required field '{field}'")
        
        if "product_list" in item:
            if not isinstance(item["product_list"], list):
                errors.append(f"Example {idx}: 'product_list' must be a list")
            elif len(item["product_list"]) == 0:
                errors.append(f"Example {idx}: 'product_list' should not be empty")
    
    return len(errors) == 0, errors


def create_sample_dataset() -> List[Dict[str, Any]]:
    """
    Tạo sample dataset cho testing APO.
    
    Gồm các ví dụ đa dạng về:
    - Tìm laptop gaming
    - Tìm điện thoại
    - So sánh sản phẩm
    - Tìm theo giá
    """
    return [
        # Laptop Gaming
        {
            "user_request": "Tìm laptop gaming dưới 25 triệu",
            "product_list": [
                {
                    "name": "Laptop Gaming Acer Nitro 5 AN515-58",
                    "price": 22990000,
                    "brand": "Acer",
                    "category": "Laptop Gaming",
                    "ram": "16GB DDR5",
                    "storage": "512GB SSD",
                    "gpu": "NVIDIA RTX 4050 6GB",
                    "cpu": "Intel Core i5-12500H",
                    "screen": "15.6 inch FHD 144Hz",
                    "battery": "4 Cell 57.5Wh",
                    "weight": "2.5kg",
                    "source": "local"
                },
                {
                    "name": "Laptop Gaming ASUS TUF Gaming F15",
                    "price": 24990000,
                    "brand": "ASUS",
                    "category": "Laptop Gaming",
                    "ram": "16GB DDR5",
                    "storage": "512GB SSD NVMe",
                    "gpu": "NVIDIA RTX 4060 8GB",
                    "cpu": "Intel Core i7-12700H",
                    "screen": "15.6 inch FHD 144Hz",
                    "battery": "90Wh",
                    "weight": "2.2kg",
                    "source": "local"
                },
                {
                    "name": "Laptop Gaming Lenovo Legion 5",
                    "price": 23500000,
                    "brand": "Lenovo",
                    "category": "Laptop Gaming",
                    "ram": "16GB DDR5",
                    "storage": "512GB SSD",
                    "gpu": "NVIDIA RTX 4050 6GB",
                    "cpu": "AMD Ryzen 7 7735HS",
                    "screen": "15.6 inch FHD 165Hz",
                    "battery": "80Wh",
                    "weight": "2.4kg",
                    "source": "local"
                }
            ],
            "expected_sections": ["KHUYẾN NGHỊ", "BẢNG SO SÁNH", "ƯU/NHƯỢC ĐIỂM", "HƯỚNG DẪN"]
        },
        
        # Điện thoại iPhone
        {
            "user_request": "Tìm iPhone 15 Pro Max",
            "product_list": [
                {
                    "name": "iPhone 15 Pro Max 256GB",
                    "price": 34990000,
                    "brand": "Apple",
                    "category": "Điện thoại Smartphone",
                    "ram": "8GB",
                    "storage": "256GB",
                    "chip": "Apple A17 Pro",
                    "screen": "6.7 inch Super Retina XDR OLED",
                    "camera": "48MP + 12MP + 12MP",
                    "battery": "4441mAh",
                    "os": "iOS 17",
                    "source": "local"
                },
                {
                    "name": "iPhone 15 Pro Max 512GB",
                    "price": 42990000,
                    "brand": "Apple",
                    "category": "Điện thoại Smartphone",
                    "ram": "8GB",
                    "storage": "512GB",
                    "chip": "Apple A17 Pro",
                    "screen": "6.7 inch Super Retina XDR OLED",
                    "camera": "48MP + 12MP + 12MP",
                    "battery": "4441mAh",
                    "os": "iOS 17",
                    "source": "local"
                }
            ],
            "expected_sections": ["KHUYẾN NGHỊ", "BẢNG SO SÁNH", "ƯU/NHƯỢC ĐIỂM"]
        },
        
        # So sánh iPhone vs Samsung
        {
            "user_request": "So sánh iPhone 15 và Samsung Galaxy S24",
            "product_list": [
                {
                    "name": "iPhone 15 128GB",
                    "price": 22990000,
                    "brand": "Apple",
                    "category": "Điện thoại Smartphone",
                    "ram": "6GB",
                    "storage": "128GB",
                    "chip": "Apple A16 Bionic",
                    "screen": "6.1 inch Super Retina XDR OLED",
                    "camera": "48MP + 12MP",
                    "battery": "3349mAh",
                    "os": "iOS 17",
                    "source": "local"
                },
                {
                    "name": "Samsung Galaxy S24 128GB",
                    "price": 22990000,
                    "brand": "Samsung",
                    "category": "Điện thoại Smartphone",
                    "ram": "8GB",
                    "storage": "128GB",
                    "chip": "Exynos 2400",
                    "screen": "6.2 inch Dynamic AMOLED 2X",
                    "camera": "50MP + 12MP + 10MP",
                    "battery": "4000mAh",
                    "os": "Android 14",
                    "source": "local"
                }
            ],
            "expected_sections": ["BẢNG SO SÁNH SONG SONG", "TỔNG KẾT ĐIỂM", "KHUYẾN NGHỊ"]
        },
        
        # Laptop văn phòng
        {
            "user_request": "Laptop văn phòng nhẹ tầm 15 triệu",
            "product_list": [
                {
                    "name": "Laptop ASUS Vivobook 15 OLED",
                    "price": 14990000,
                    "brand": "ASUS",
                    "category": "Laptop Truyền Thống",
                    "ram": "8GB DDR4",
                    "storage": "512GB SSD",
                    "gpu": "Intel Iris Xe Graphics",
                    "cpu": "Intel Core i5-1235U",
                    "screen": "15.6 inch OLED FHD",
                    "battery": "50Wh",
                    "weight": "1.7kg",
                    "source": "local"
                },
                {
                    "name": "Laptop Acer Aspire 5",
                    "price": 13990000,
                    "brand": "Acer",
                    "category": "Laptop Truyền Thống",
                    "ram": "8GB DDR4",
                    "storage": "256GB SSD",
                    "gpu": "Intel UHD Graphics",
                    "cpu": "Intel Core i5-1235U",
                    "screen": "15.6 inch IPS FHD",
                    "battery": "48Wh",
                    "weight": "1.8kg",
                    "source": "local"
                },
                {
                    "name": "Laptop HP Pavilion 15",
                    "price": 15990000,
                    "brand": "HP",
                    "category": "Laptop Truyền Thống",
                    "ram": "16GB DDR4",
                    "storage": "512GB SSD",
                    "gpu": "Intel Iris Xe Graphics",
                    "cpu": "Intel Core i5-1335U",
                    "screen": "15.6 inch IPS FHD",
                    "battery": "41Wh",
                    "weight": "1.75kg",
                    "source": "local"
                }
            ],
            "expected_sections": ["KHUYẾN NGHỊ", "BẢNG SO SÁNH", "ƯU/NHƯỢC ĐIỂM", "HƯỚNG DẪN"]
        },
        
        # Điện thoại giá rẻ
        {
            "user_request": "Điện thoại Samsung dưới 10 triệu",
            "product_list": [
                {
                    "name": "Samsung Galaxy A34 5G",
                    "price": 7990000,
                    "brand": "Samsung",
                    "category": "Điện thoại Smartphone",
                    "ram": "8GB",
                    "storage": "128GB",
                    "chip": "MediaTek Dimensity 1080",
                    "screen": "6.6 inch Super AMOLED",
                    "camera": "48MP + 8MP + 5MP",
                    "battery": "5000mAh",
                    "os": "Android 13",
                    "source": "local"
                },
                {
                    "name": "Samsung Galaxy A54 5G",
                    "price": 9990000,
                    "brand": "Samsung",
                    "category": "Điện thoại Smartphone",
                    "ram": "8GB",
                    "storage": "128GB",
                    "chip": "Exynos 1380",
                    "screen": "6.4 inch Super AMOLED 120Hz",
                    "camera": "50MP + 12MP + 5MP",
                    "battery": "5000mAh",
                    "os": "Android 13",
                    "source": "local"
                }
            ],
            "expected_sections": ["KHUYẾN NGHỊ", "BẢNG SO SÁNH", "ƯU/NHƯỢC ĐIỂM"]
        },
        
        # MacBook
        {
            "user_request": "Tìm MacBook Pro M3",
            "product_list": [
                {
                    "name": "MacBook Pro 14 inch M3",
                    "price": 39990000,
                    "brand": "Apple",
                    "category": "Macbook",
                    "ram": "8GB Unified Memory",
                    "storage": "512GB SSD",
                    "chip": "Apple M3 8-core CPU, 10-core GPU",
                    "screen": "14.2 inch Liquid Retina XDR",
                    "battery": "70Wh",
                    "weight": "1.55kg",
                    "source": "local"
                },
                {
                    "name": "MacBook Pro 14 inch M3 Pro",
                    "price": 49990000,
                    "brand": "Apple",
                    "category": "Macbook",
                    "ram": "18GB Unified Memory",
                    "storage": "512GB SSD",
                    "chip": "Apple M3 Pro 11-core CPU, 14-core GPU",
                    "screen": "14.2 inch Liquid Retina XDR",
                    "battery": "70Wh",
                    "weight": "1.61kg",
                    "source": "local"
                }
            ],
            "expected_sections": ["KHUYẾN NGHỊ", "BẢNG SO SÁNH", "ƯU/NHƯỢC ĐIỂM"]
        },
        
        # Tablet
        {
            "user_request": "Máy tính bảng cho học sinh",
            "product_list": [
                {
                    "name": "iPad 10.9 inch (Gen 10)",
                    "price": 12990000,
                    "brand": "Apple",
                    "category": "Máy tính bảng",
                    "ram": "4GB",
                    "storage": "64GB",
                    "chip": "Apple A14 Bionic",
                    "screen": "10.9 inch Liquid Retina",
                    "camera": "12MP",
                    "battery": "28.6Wh",
                    "os": "iPadOS 16",
                    "source": "local"
                },
                {
                    "name": "Samsung Galaxy Tab S9 FE",
                    "price": 11990000,
                    "brand": "Samsung",
                    "category": "Máy tính bảng",
                    "ram": "6GB",
                    "storage": "128GB",
                    "chip": "Exynos 1380",
                    "screen": "10.9 inch TFT LCD",
                    "camera": "8MP",
                    "battery": "8000mAh",
                    "os": "Android 13",
                    "source": "local"
                }
            ],
            "expected_sections": ["KHUYẾN NGHỊ", "BẢNG SO SÁNH", "ƯU/NHƯỢC ĐIỂM"]
        },
        
        # Gaming phone
        {
            "user_request": "Điện thoại chơi game Liên Quân",
            "product_list": [
                {
                    "name": "Redmi Note 13 Pro+ 5G",
                    "price": 9990000,
                    "brand": "Xiaomi",
                    "category": "Điện thoại Smartphone",
                    "ram": "8GB",
                    "storage": "256GB",
                    "chip": "MediaTek Dimensity 7200-Ultra",
                    "screen": "6.67 inch AMOLED 120Hz",
                    "camera": "200MP + 8MP + 2MP",
                    "battery": "5000mAh",
                    "os": "Android 13",
                    "source": "local"
                },
                {
                    "name": "POCO X6 Pro 5G",
                    "price": 8990000,
                    "brand": "Xiaomi",
                    "category": "Điện thoại Smartphone",
                    "ram": "8GB",
                    "storage": "256GB",
                    "chip": "MediaTek Dimensity 8300-Ultra",
                    "screen": "6.67 inch AMOLED 120Hz",
                    "camera": "64MP + 8MP + 2MP",
                    "battery": "5000mAh",
                    "os": "Android 14",
                    "source": "local"
                }
            ],
            "expected_sections": ["KHUYẾN NGHỊ", "BẢNG SO SÁNH", "ƯU/NHƯỢC ĐIỂM"]
        }
    ]


def generate_dataset_from_db(
    db_session,
    num_samples: int = 50,
    categories: Optional[List[str]] = None
) -> List[Dict[str, Any]]:
    """
    Generate training dataset từ database thực.
    
    Args:
        db_session: SQLAlchemy database session
        num_samples: Số lượng samples cần tạo
        categories: List categories để filter (optional)
        
    Returns:
        List các training examples
    """
    from app.models.product import Product
    
    # Query tất cả sản phẩm
    query = db_session.query(Product)
    
    if categories:
        query = query.filter(Product.category.in_(categories))
    
    products = query.all()
    
    if len(products) < 2:
        print("⚠️ Not enough products in database to generate dataset")
        return []
    
    dataset = []
    
    # Tạo các loại câu hỏi khác nhau
    request_templates = [
        "Tìm {category} dưới {max_price} triệu",
        "Tìm {category} của {brand}",
        "So sánh {product1} và {product2}",
        "{category} tốt nhất hiện nay",
        "{category} cho {use_case}",
        "Tìm {category} tầm {price_range} triệu",
    ]
    
    use_cases = ["học sinh", "dân văn phòng", "game thủ", "đồ họa", "lập trình"]
    
    for i in range(min(num_samples, len(products) // 2)):
        # Chọn random 2-4 sản phẩm cùng category
        sample_products = random.sample(products, min(4, len(products)))
        
        # Chọn random template
        template = random.choice(request_templates)
        
        # Format user request
        first_product = sample_products[0]
        user_request = template.format(
            category=first_product.category or "sản phẩm",
            brand=first_product.brand or "hãng",
            max_price=random.randint(10, 50),
            price_range=random.randint(10, 30),
            product1=sample_products[0].name[:30] if len(sample_products) > 0 else "",
            product2=sample_products[1].name[:30] if len(sample_products) > 1 else "",
            use_case=random.choice(use_cases)
        )
        
        # Convert products to dict
        product_dicts = []
        for p in sample_products:
            product_dicts.append({
                "name": p.name,
                "price": p.price,
                "brand": p.brand,
                "category": p.category,
                "ram": getattr(p, 'ram', None),
                "storage": getattr(p, 'storage', None),
                "gpu": getattr(p, 'gpu', None),
                "cpu": getattr(p, 'cpu', None),
                "screen": getattr(p, 'screen', None),
                "source": "local"
            })
        
        dataset.append({
            "user_request": user_request,
            "product_list": product_dicts,
            "expected_sections": ["KHUYẾN NGHỊ", "BẢNG SO SÁNH", "ƯU/NHƯỢC ĐIỂM"]
        })
    
    return dataset


def split_dataset(
    dataset: List[Dict[str, Any]], 
    train_ratio: float = 0.8
) -> tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    """
    Split dataset thành train và validation sets.
    
    Args:
        dataset: Full dataset
        train_ratio: Tỷ lệ training set (0.0 - 1.0)
        
    Returns:
        Tuple (train_dataset, val_dataset)
    """
    random.shuffle(dataset)
    split_idx = int(len(dataset) * train_ratio)
    
    train_dataset = dataset[:split_idx]
    val_dataset = dataset[split_idx:]
    
    print(f"📊 Dataset split: {len(train_dataset)} train, {len(val_dataset)} validation")
    
    return train_dataset, val_dataset
