"""
Generate Training Dataset from Database.

This script creates a training dataset for APO by:
1. Querying products from the actual database
2. Creating diverse user queries
3. Grouping products by category and relevance
4. Saving to JSON format compatible with APO training

Usage:
    python -m app.apo.generate_dataset_from_db
"""

import json
import random
from pathlib import Path
from typing import List, Dict, Any, Optional
from decimal import Decimal
import sys

# Add parent directory to path
sys.path.insert(0, str(Path(__file__).parent.parent.parent))


def decimal_to_float(obj):
    """Convert Decimal to float for JSON serialization."""
    if isinstance(obj, Decimal):
        return float(obj)
    raise TypeError(f"Object of type {type(obj)} is not JSON serializable")


def load_products_from_csv(csv_path: str) -> List[Dict[str, Any]]:
    """
    Load products from CSV file (fallback if no database connection).
    
    Args:
        csv_path: Path to tiki_products_detail.csv
        
    Returns:
        List of product dicts
    """
    import csv
    
    products = []
    
    with open(csv_path, 'r', encoding='utf-8') as f:
        reader = csv.DictReader(f)
        for row in reader:
            try:
                # Parse specifications JSON
                specs = {}
                if row.get('specifications'):
                    try:
                        specs = json.loads(row['specifications'])
                    except json.JSONDecodeError:
                        specs = {}
                
                # Create product dict matching ProductRuntime schema
                product = {
                    "source": row.get('source', 'Tiki').lower(),
                    "source_id": row.get('id', ''),
                    "name": row.get('name', ''),
                    "url": row.get('url', ''),
                    "category": row.get('category', ''),
                    "price_vnd": float(row.get('price', 0) or 0),
                    "brand": row.get('brand', ''),
                    "description": row.get('description', '')[:500] if row.get('description') else '',
                    "image_url": row.get('image_url', ''),
                    "is_available": row.get('is_available', 'True') == 'True',
                    "specifications": specs,
                    "rating_score": float(row.get('rating_score', 0) or 0),
                    "review_count": int(row.get('review_count', 0) or 0),
                }
                
                # Extract common specs to top level for easier access
                product["ram"] = specs.get("ram", "")
                product["cpu"] = specs.get("cpu", specs.get("chip_set", ""))
                product["storage"] = specs.get("rom", specs.get("dung_luong_dientu", ""))
                product["screen"] = specs.get("screen_size", specs.get("display_type", ""))
                product["battery"] = specs.get("battery_capacity", specs.get("loai_pin", ""))
                product["gpu"] = specs.get("chip_do_hoa", specs.get("card_mang_hinh", ""))
                
                products.append(product)
                
            except Exception as e:
                print(f"Error parsing row: {e}")
                continue
    
    return products


def generate_training_examples(products: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """
    Generate diverse training examples from products.
    
    Creates examples for:
    - Category searches
    - Brand searches
    - Price range searches
    - Product comparisons
    - Feature-based searches
    """
    examples = []
    
    # Group products by category
    by_category = {}
    for p in products:
        cat = p.get('category', 'Other')
        if cat not in by_category:
            by_category[cat] = []
        by_category[cat].append(p)
    
    # Group products by brand
    by_brand = {}
    for p in products:
        brand = p.get('brand', '')
        if brand and brand not in by_brand:
            by_brand[brand] = []
        if brand:
            by_brand[brand].append(p)
    
    # ========================================
    # 1. Category search examples
    # ========================================
    category_templates = [
        "Tìm {category} tốt nhất",
        "Gợi ý {category} cho tôi",
        "Tôi cần mua {category}",
        "{category} nào đáng mua nhất?",
    ]
    
    for category, cat_products in by_category.items():
        if len(cat_products) >= 2:
            sample = random.sample(cat_products, min(4, len(cat_products)))
            template = random.choice(category_templates)
            
            examples.append({
                "user_request": template.format(category=category),
                "product_list": sample,
                "expected_sections": ["KHUYẾN NGHỊ", "BẢNG SO SÁNH", "ƯU/NHƯỢC ĐIỂM"]
            })
    
    # ========================================
    # 2. Price range search examples
    # ========================================
    price_ranges = [
        (0, 5000000, "dưới 5 triệu"),
        (5000000, 10000000, "từ 5 đến 10 triệu"),
        (10000000, 20000000, "tầm 10-20 triệu"),
        (20000000, 50000000, "trên 20 triệu"),
    ]
    
    for min_price, max_price, price_text in price_ranges:
        for category, cat_products in by_category.items():
            # Filter products in price range
            in_range = [p for p in cat_products 
                       if min_price <= p.get('price_vnd', 0) <= max_price]
            
            if len(in_range) >= 2:
                sample = random.sample(in_range, min(4, len(in_range)))
                
                examples.append({
                    "user_request": f"Tìm {category} {price_text}",
                    "product_list": sample,
                    "expected_sections": ["KHUYẾN NGHỊ", "BẢNG SO SÁNH", "ƯU/NHƯỢC ĐIỂM", "HƯỚNG DẪN"]
                })
    
    # ========================================
    # 3. Brand search examples  
    # ========================================
    brand_templates = [
        "Tìm {category} của {brand}",
        "{brand} có {category} nào tốt?",
        "Gợi ý {category} {brand}",
    ]
    
    for brand, brand_products in by_brand.items():
        if len(brand_products) >= 2:
            sample = random.sample(brand_products, min(4, len(brand_products)))
            category = sample[0].get('category', 'sản phẩm')
            template = random.choice(brand_templates)
            
            examples.append({
                "user_request": template.format(brand=brand, category=category),
                "product_list": sample,
                "expected_sections": ["KHUYẾN NGHỊ", "BẢNG SO SÁNH", "ƯU/NHƯỢC ĐIỂM"]
            })
    
    # ========================================
    # 4. Comparison examples
    # ========================================
    # Find products with similar prices for comparisons
    for category, cat_products in by_category.items():
        sorted_products = sorted(cat_products, key=lambda x: x.get('price_vnd', 0))
        
        for i in range(0, len(sorted_products) - 1, 2):
            p1 = sorted_products[i]
            p2 = sorted_products[i + 1] if i + 1 < len(sorted_products) else None
            
            if p1 and p2:
                # Get short names
                name1 = p1.get('name', '')[:30].strip()
                name2 = p2.get('name', '')[:30].strip()
                
                examples.append({
                    "user_request": f"So sánh {name1} và {name2}",
                    "product_list": [p1, p2],
                    "expected_sections": ["BẢNG SO SÁNH SONG SONG", "TỔNG KẾT ĐIỂM", "KHUYẾN NGHỊ"]
                })
    
    # ========================================
    # 5. Feature-based search examples
    # ========================================
    feature_queries = [
        ("pin trâu", ["battery_capacity", "loai_pin"], ["Điện thoại Smartphone"]),
        ("màn hình lớn", ["screen_size"], ["Điện thoại Smartphone", "Máy tính bảng"]),
        ("chơi game", ["chip_set", "ram"], ["Điện thoại Smartphone", "Laptop Gaming"]),
        ("văn phòng", [], ["Laptop Truyền Thống"]),
        ("mỏng nhẹ", ["product_weight"], ["Laptop Truyền Thống", "Macbook"]),
    ]
    
    for feature_text, spec_keys, relevant_categories in feature_queries:
        for category in relevant_categories:
            cat_products = by_category.get(category, [])
            if len(cat_products) >= 2:
                sample = random.sample(cat_products, min(4, len(cat_products)))
                
                examples.append({
                    "user_request": f"Tìm {category} {feature_text}",
                    "product_list": sample,
                    "expected_sections": ["KHUYẾN NGHỊ", "BẢNG SO SÁNH", "ƯU/NHƯỢC ĐIỂM"]
                })
    
    return examples


def generate_dataset_from_csv(
    csv_path: str = "data/csv/tiki_products_detail.csv",
    output_path: str = "data/training_dataset.json",
    max_examples: int = 50
) -> str:
    """
    Main function to generate training dataset from CSV.
    
    Args:
        csv_path: Path to product CSV
        output_path: Output JSON path
        max_examples: Maximum examples to generate
        
    Returns:
        Path to generated dataset
    """
    print("=" * 60)
    print("🚀 Generating APO Training Dataset from Database")
    print("=" * 60)
    
    # Resolve paths
    base_dir = Path(__file__).parent.parent
    csv_full_path = base_dir / csv_path
    output_full_path = base_dir / output_path
    
    print(f"\n📂 Loading products from: {csv_full_path}")
    
    if not csv_full_path.exists():
        print(f"❌ CSV file not found: {csv_full_path}")
        return ""
    
    # Load products
    products = load_products_from_csv(str(csv_full_path))
    print(f"✅ Loaded {len(products)} products")
    
    # Count by category
    categories = {}
    for p in products:
        cat = p.get('category', 'Other')
        categories[cat] = categories.get(cat, 0) + 1
    
    print("\n📊 Products by category:")
    for cat, count in sorted(categories.items(), key=lambda x: -x[1])[:10]:
        print(f"   - {cat}: {count}")
    
    # Generate examples
    print(f"\n🔄 Generating training examples...")
    examples = generate_training_examples(products)
    
    # Shuffle and limit
    random.shuffle(examples)
    examples = examples[:max_examples]
    
    print(f"✅ Generated {len(examples)} training examples")
    
    # Save to JSON
    output_full_path.parent.mkdir(parents=True, exist_ok=True)
    
    with open(output_full_path, 'w', encoding='utf-8') as f:
        json.dump(examples, f, ensure_ascii=False, indent=2, default=decimal_to_float)
    
    print(f"\n💾 Saved to: {output_full_path}")
    
    # Print sample
    print("\n📋 Sample examples:")
    for i, ex in enumerate(examples[:3]):
        print(f"\n  {i+1}. \"{ex['user_request']}\"")
        print(f"     Products: {len(ex['product_list'])}")
        print(f"     Expected sections: {ex['expected_sections']}")
    
    print("\n" + "=" * 60)
    print("✨ Dataset generation complete!")
    print("=" * 60)
    
    return str(output_full_path)


def main():
    """CLI entry point."""
    import argparse
    
    parser = argparse.ArgumentParser(description="Generate APO training dataset from database")
    parser.add_argument("--csv", type=str, default="data/csv/tiki_products_detail.csv",
                       help="Path to product CSV file")
    parser.add_argument("--output", type=str, default="data/training_dataset.json",
                       help="Output JSON path")
    parser.add_argument("--max", type=int, default=50,
                       help="Maximum examples to generate")
    
    args = parser.parse_args()
    
    generate_dataset_from_csv(
        csv_path=args.csv,
        output_path=args.output,
        max_examples=args.max
    )


if __name__ == "__main__":
    main()
