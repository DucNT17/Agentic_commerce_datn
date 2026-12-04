"""Backfill pgvector embeddings for products in PostgreSQL.

Usage (from repository root):
    uv run --project app python -m app.scripts.backfill_embeddings --batch-size 32
"""

import argparse
from typing import List

from loguru import logger

from app.config import llm_settings
from app.models.base import SessionLocal
from app.models.product import Product
from app.services.embedding_service import build_product_embedding_text


def backfill_embeddings(batch_size: int = 32, force: bool = False) -> int:
    provider = (llm_settings.llm_provider or "openai").strip().lower()
    if provider == "google":
        if not llm_settings.google_api_key:
            raise RuntimeError("GOOGLE_API_KEY is required when LLM_PROVIDER=google.")
        from langchain_google_genai import GoogleGenerativeAIEmbeddings

        embedder = GoogleGenerativeAIEmbeddings(
            model=llm_settings.google_embedding_model,
            google_api_key=llm_settings.google_api_key,
        )
        embed_batch = lambda texts: embedder.embed_documents(texts, output_dimensionality=1536)
    else:
        if not llm_settings.openai_api_key:
            raise RuntimeError("OPENAI_API_KEY is required to generate embeddings.")
        from langchain_openai import OpenAIEmbeddings

        embedder = OpenAIEmbeddings(
            model=llm_settings.openai_embedding_model,
            api_key=llm_settings.openai_api_key,
        )
        embed_batch = embedder.embed_documents

    db = SessionLocal()
    updated = 0
    try:
        query = db.query(Product)
        if not force:
            query = query.filter(Product.embedding.is_(None))
        products: List[Product] = query.order_by(Product.id).all()
        logger.info("Found {} products to embed (provider={}, force={})", len(products), provider, force)

        for start in range(0, len(products), batch_size):
            batch = products[start : start + batch_size]
            texts = [build_product_embedding_text(p) for p in batch]
            vectors = embed_batch(texts)
            for product, vec in zip(batch, vectors):
                product.embedding = vec
            db.commit()
            updated += len(batch)
            logger.info("Embedded {}/{} products", updated, len(products))
    finally:
        db.close()

    return updated


def main() -> None:
    parser = argparse.ArgumentParser(description="Backfill pgvector product embeddings")
    parser.add_argument("--batch-size", type=int, default=32)
    parser.add_argument("--force", action="store_true", help="Re-embed all products")
    args = parser.parse_args()
    count = backfill_embeddings(batch_size=args.batch_size, force=args.force)
    logger.info("Backfill complete: {} products updated", count)


if __name__ == "__main__":
    main()
