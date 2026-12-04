"""Ingest Lazada scraped CSV into PostgreSQL products + price_history.

Cleans data-URI placeholder images, infers brand names, normalizes
specifications into canonical keys, and avoids duplicate SKU insertion.

Usage (from repository root):
    uv run --project app python -m app.scripts.ingest_lazada --csv web_scapper/lazada_products.csv
"""

import argparse
import csv
import json
from decimal import Decimal
from pathlib import Path
from typing import Dict, Any

from loguru import logger

from app.models.base import SessionLocal
from app.models.commerce import PriceHistory
from app.models.product import Product
from app.services.spec_normalizer import (
    infer_brand_from_name,
    normalize_specifications,
    sanitize_image_url,
)


def parse_lazada_row(row: Dict[str, str]) -> Dict[str, Any]:
    """Normalize a single Lazada CSV row into Product fields."""
    name = (row.get("name") or "").strip()
    raw_specs_str = (row.get("specifications") or "{}").strip()
    try:
        raw_specs = json.loads(raw_specs_str) if raw_specs_str else {}
    except json.JSONDecodeError:
        raw_specs = {}

    sku = (row.get("sku") or "").strip() or f"lazada-{row.get('id', '').strip()}"
    price = Decimal(str(row.get("price") or "0"))
    brand = (row.get("brand") or "").strip() or infer_brand_from_name(name)
    image_url = sanitize_image_url(row.get("image_url"))
    specs = normalize_specifications(raw_specs, product_name=name)

    return {
        "name": name[:255],
        "description": (row.get("description") or "").strip() or None,
        "price": price,
        "sku": sku[:100],
        "url": (row.get("url") or "").strip(),
        "image_url": image_url,
        "source": "lazada",
        "category": (row.get("category") or "Điện thoại Smartphone").strip(),
        "brand": brand,
        "is_available": str(row.get("is_available", "True")).lower() != "false",
        "specifications": specs,
        "rating_score": float(row["rating_score"]) if row.get("rating_score") else None,
        "review_count": int(float(row["review_count"])) if row.get("review_count") else None,
    }


def ingest_lazada_csv(csv_path: Path) -> Dict[str, int]:
    """Upsert Lazada products and append PriceHistory snapshots."""
    if not csv_path.exists():
        raise FileNotFoundError(f"CSV not found: {csv_path}")

    inserted = 0
    updated = 0
    skipped = 0

    db = SessionLocal()
    try:
        with csv_path.open("r", encoding="utf-8-sig", newline="") as handle:
            reader = csv.DictReader(handle)
            for row in reader:
                data = parse_lazada_row(row)
                if not data["name"] or not data["url"] or data["price"] <= 0:
                    skipped += 1
                    continue

                existing = db.query(Product).filter(Product.sku == data["sku"]).first()
                if existing:
                    existing.price = data["price"]
                    existing.specifications = data["specifications"]
                    existing.brand = data["brand"] or existing.brand
                    existing.image_url = data["image_url"] or existing.image_url
                    product = existing
                    updated += 1
                else:
                    product = Product(**data)
                    db.add(product)
                    db.flush()
                    inserted += 1

                db.add(
                    PriceHistory(
                        product_id=product.id,
                        source="lazada",
                        price=data["price"],
                    )
                )
        db.commit()
    finally:
        db.close()

    logger.info("Lazada ingest complete: inserted={} updated={} skipped={}", inserted, updated, skipped)
    return {"inserted": inserted, "updated": updated, "skipped": skipped}


def main() -> None:
    parser = argparse.ArgumentParser(description="Ingest Lazada products CSV into PostgreSQL")
    parser.add_argument(
        "--csv",
        type=Path,
        default=Path(__file__).parent.parent.parent / "web_scapper" / "lazada_products.csv",
    )
    args = parser.parse_args()
    ingest_lazada_csv(args.csv)


if __name__ == "__main__":
    main()
