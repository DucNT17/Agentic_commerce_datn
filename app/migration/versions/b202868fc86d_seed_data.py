"""seed data

Revision ID: b202868fc86d
Revises: 1d716eb17abe
Create Date: 2025-11-06 13:57:30.381483

"""
import csv
import json
from pathlib import Path
from decimal import Decimal
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB


# revision identifiers, used by Alembic.
revision: str = 'b202868fc86d'
down_revision: Union[str, Sequence[str], None] = '1d716eb17abe'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Seed data from CSV file."""
    # Lấy đường dẫn đến file CSV
    # Migration file ở: app/migration/versions/
    # CSV file ở: app/data/csv/
    migration_dir = Path(__file__).parent
    csv_path = migration_dir.parent.parent / "data" / "csv" / "tiki_products_detail.csv"
    
    if not csv_path.exists():
        print(f"⚠️  Warning: CSV file not found at {csv_path}")
        print("   Skipping seed data import.")
        return
    
    # Lấy connection từ Alembic
    connection = op.get_bind()
    
    # Định nghĩa bảng products
    products_table = sa.Table(
        'products',
        sa.MetaData(),
        sa.Column('id', sa.Integer, primary_key=True),
        sa.Column('name', sa.String(255), nullable=False),
        sa.Column('description', sa.Text, nullable=True),
        sa.Column('price', sa.Numeric(15, 2), nullable=False),
        sa.Column('sku', sa.String(100), nullable=True),
        sa.Column('url', sa.Text, nullable=False),
        sa.Column('image_url', sa.Text, nullable=True),
        sa.Column('source', sa.String(50), nullable=False),
        sa.Column('category', sa.String(100), nullable=False),
        sa.Column('brand', sa.String(100), nullable=True),
        sa.Column('is_available', sa.Boolean, nullable=True),
        sa.Column('specifications', JSONB, nullable=True),
        sa.Column('rating_score', sa.Float, nullable=True),
        sa.Column('review_count', sa.Integer, nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    )
    
    print(f"📂 Reading CSV file: {csv_path}")
    
    products_to_insert = []
    skipped_count = 0
    total_inserted = 0
    
    try:
        with open(csv_path, 'r', encoding='utf-8') as f:
            reader = csv.DictReader(f)
            
            for row_num, row in enumerate(reader, start=2):
                try:
                    # Parse và validate dữ liệu
                    name = row.get('name', '').strip()
                    url = row.get('url', '').strip()
                    category = row.get('category', '').strip()
                    source = row.get('source', 'Tiki').strip()
                    price_str = row.get('price', '').strip()
                    
                    # Validate các trường bắt buộc
                    if not name or not url or not category or not price_str:
                        skipped_count += 1
                        print(f"Row {row_num}: Missing required fields, skipping")
                        continue
                    
                    # Parse price
                    try:
                        price = Decimal(str(price_str))
                    except (ValueError, TypeError):
                        skipped_count += 1
                        print(f"Row {row_num}: Invalid price '{price_str}', skipping")
                        continue
                    
                    # Parse boolean
                    is_available_str = row.get('is_available', 'True').strip()
                    is_available = is_available_str.lower() in ('true', '1', 'yes', 't')
                    
                    # Parse specifications (JSON string)
                    specifications = None
                    specs_str = row.get('specifications', '').strip()
                    if specs_str:
                        try:
                            specifications = json.loads(specs_str)
                        except json.JSONDecodeError:
                            # Nếu không parse được JSON, bỏ qua nhưng vẫn insert sản phẩm
                            print(f"Row {row_num}: Invalid JSON in specifications, setting to NULL")
                    
                    # Parse rating_score và review_count
                    rating_score = None
                    rating_str = row.get('rating_score', '').strip()
                    if rating_str:
                        try:
                            rating_score = float(rating_str)
                        except (ValueError, TypeError):
                            pass
                    
                    review_count = None
                    review_str = row.get('review_count', '').strip()
                    if review_str:
                        try:
                            review_count = int(review_str)
                        except (ValueError, TypeError):
                            pass
                    
                    # Tạo dictionary cho insert
                    product_data = {
                        'name': name,
                        'description': row.get('description', '').strip() or None,
                        'price': price,
                        'sku': row.get('sku', '').strip() or None,
                        'url': url,
                        'image_url': row.get('image_url', '').strip() or None,
                        'source': source,
                        'category': category,
                        'brand': row.get('brand', '').strip() or None,
                        'is_available': is_available,
                        'specifications': specifications,
                        'rating_score': rating_score,
                        'review_count': review_count,
                    }
                    
                    products_to_insert.append(product_data)
                    
                    # Batch insert mỗi 100 records để tối ưu
                    if len(products_to_insert) >= 100:
                        connection.execute(products_table.insert(), products_to_insert)
                        total_inserted += len(products_to_insert)
                        print(f"Inserted {len(products_to_insert)} products... (Total: {total_inserted})")
                        products_to_insert = []
                
                except Exception as e:
                    skipped_count += 1
                    print(f"⚠️  Row {row_num}: Error - {str(e)}, skipping")
                    continue
            
            # Insert các products còn lại
            if products_to_insert:
                connection.execute(products_table.insert(), products_to_insert)
                total_inserted += len(products_to_insert)
                print(f"Inserted {len(products_to_insert)} products... (Total: {total_inserted})")
            
            print(f"\nSeed data completed!")
            print(f"Total products inserted: {total_inserted}")
            if skipped_count > 0:
                print(f"Skipped rows: {skipped_count}")
    
    except Exception as e:
        print(f"Error reading CSV file: {str(e)}")
        raise


def downgrade() -> None:
    """Remove seed data."""
    # Xóa tất cả dữ liệu từ bảng products
    connection = op.get_bind()
    
    # Chỉ xóa dữ liệu có source = 'Tiki' để tránh xóa nhầm dữ liệu khác
    connection.execute(
        sa.text("DELETE FROM products WHERE source = 'Tiki'")
    )
    print("✅ Removed seed data (Tiki products)")
