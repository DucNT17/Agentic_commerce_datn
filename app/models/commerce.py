"""Phase 3 Commerce Models: PriceHistory, UserPreference, WatchlistItem."""

import uuid
from typing import Any, Dict, List, Sequence

from sqlalchemy import Column, DateTime, ForeignKey, Index, Integer, Numeric, String, Text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func

from .base import Base


class PriceHistory(Base):
    """Historical price snapshots for tracking price trends & deals."""

    __tablename__ = "price_history"

    id = Column(Integer, primary_key=True, index=True)
    product_id = Column(
        Integer,
        ForeignKey("products.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    source = Column(String(50), nullable=False)
    price = Column(Numeric(15, 2), nullable=False)
    recorded_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False, index=True)

    __table_args__ = (
        Index("ix_price_history_product_recorded", "product_id", "recorded_at"),
    )


class UserPreference(Base):
    """Persistent long-term shopping profile for personalized recommendations."""

    __tablename__ = "user_preferences"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id = Column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
        index=True,
    )
    preferred_ecosystem = Column(String(50), nullable=True)  # apple, android, windows, mixed
    preferred_brands = Column(JSONB, nullable=True, default=list)
    default_budget_min = Column(Integer, nullable=True)
    default_budget_max = Column(Integer, nullable=True)
    default_scoring_profile = Column(String(50), nullable=True)
    custom_weights = Column(JSONB, nullable=True)
    notes = Column(Text, nullable=True)

    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)

    user = relationship("User")

    def to_dict(self) -> Dict[str, Any]:
        return {
            "user_id": str(self.user_id),
            "preferred_ecosystem": self.preferred_ecosystem,
            "preferred_brands": self.preferred_brands or [],
            "default_budget_min": self.default_budget_min,
            "default_budget_max": self.default_budget_max,
            "default_scoring_profile": self.default_scoring_profile,
            "custom_weights": self.custom_weights,
            "notes": self.notes,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
        }


class WatchlistItem(Base):
    """User saved products and price-drop target alerts."""

    __tablename__ = "watchlist_items"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id = Column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    product_id = Column(Integer, ForeignKey("products.id", ondelete="SET NULL"), nullable=True)
    product_name = Column(String(255), nullable=False)
    product_url = Column(Text, nullable=False)
    image_url = Column(Text, nullable=True)
    source = Column(String(50), nullable=False, default="tiki")
    current_price = Column(Numeric(15, 2), nullable=True)
    target_price = Column(Numeric(15, 2), nullable=True)
    notes = Column(Text, nullable=True)

    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    user = relationship("User")

    def to_dict(self) -> Dict[str, Any]:
        curr = float(self.current_price) if self.current_price is not None else None
        target = float(self.target_price) if self.target_price is not None else None
        return {
            "id": str(self.id),
            "product_id": self.product_id,
            "product_name": self.product_name,
            "product_url": self.product_url,
            "image_url": self.image_url,
            "source": self.source,
            "current_price": curr,
            "target_price": target,
            "target_reached": bool(curr is not None and target is not None and curr <= target),
            "notes": self.notes,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }


def summarize_price_trend(prices: Sequence[float]) -> Dict[str, Any]:
    """Compute min/max/avg and a Vietnamese deal verdict from chronological prices."""
    cleaned = [float(p) for p in prices if p is not None and float(p) > 0]
    if not cleaned:
        return {
            "count": 0,
            "current_price": None,
            "min_price": None,
            "max_price": None,
            "avg_price": None,
            "pct_vs_avg": 0.0,
            "verdict": "Chưa có dữ liệu lịch sử giá",
        }

    current = cleaned[-1]
    min_p = min(cleaned)
    max_p = max(cleaned)
    avg_p = sum(cleaned) / len(cleaned)
    pct_vs_avg = round(((current - avg_p) / avg_p) * 100.0, 2) if avg_p > 0 else 0.0

    if current <= min_p and len(cleaned) >= 2 and min_p < max_p:
        verdict = f"Đáy lịch sử — thấp hơn trung bình {abs(pct_vs_avg):.1f}%"
    elif pct_vs_avg <= -5.0:
        verdict = f"Giá tốt — thấp hơn trung bình {abs(pct_vs_avg):.1f}%"
    elif pct_vs_avg >= 5.0:
        verdict = f"Giá đang cao hơn trung bình {pct_vs_avg:.1f}%"
    else:
        verdict = "Giá ổn định quanh mức trung bình"

    return {
        "count": len(cleaned),
        "current_price": round(current, 2),
        "min_price": round(min_p, 2),
        "max_price": round(max_p, 2),
        "avg_price": round(avg_p, 2),
        "pct_vs_avg": pct_vs_avg,
        "verdict": verdict,
    }
