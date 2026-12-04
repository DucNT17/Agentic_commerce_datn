"""
Commerce API Router - User Shopping Profile, Watchlist, and Price History.
"""
import uuid
from decimal import Decimal
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.models.base import get_db
from app.models.commerce import (
    PriceHistory,
    UserPreference,
    WatchlistItem,
    summarize_price_trend,
)
from app.models.product import Product
from app.models.user import User

router = APIRouter()


class UserPreferenceUpdate(BaseModel):
    preferred_ecosystem: Optional[str] = Field(None, max_length=50)
    preferred_brands: Optional[List[str]] = None
    default_budget_min: Optional[int] = Field(None, ge=0)
    default_budget_max: Optional[int] = Field(None, ge=0)
    default_scoring_profile: Optional[str] = Field(None, max_length=50)
    custom_weights: Optional[Dict[str, float]] = None
    notes: Optional[str] = None


class WatchlistCreate(BaseModel):
    product_id: Optional[int] = None
    product_name: str = Field(..., min_length=1, max_length=255)
    product_url: str = Field(..., min_length=1)
    image_url: Optional[str] = None
    source: str = Field(default="tiki", max_length=50)
    current_price: Optional[float] = Field(None, ge=0)
    target_price: Optional[float] = Field(None, ge=0)
    notes: Optional[str] = None


def _assert_watchlist_owner(item: WatchlistItem, current_user: User) -> None:
    if item.user_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Bạn không có quyền thao tác mục theo dõi này.",
        )


# ---------------------------------------------------------------------------
# User Shopping Profile
# ---------------------------------------------------------------------------


@router.get("/profile")
async def get_profile(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> Dict[str, Any]:
    pref = (
        db.query(UserPreference)
        .filter(UserPreference.user_id == current_user.id)
        .first()
    )
    if not pref:
        return {
            "user_id": str(current_user.id),
            "preferred_ecosystem": None,
            "preferred_brands": [],
            "default_budget_min": None,
            "default_budget_max": None,
            "default_scoring_profile": "balanced",
            "custom_weights": None,
            "notes": None,
            "updated_at": None,
        }
    return pref.to_dict()


@router.put("/profile")
async def update_profile(
    body: UserPreferenceUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> Dict[str, Any]:
    if (
        body.default_budget_min is not None
        and body.default_budget_max is not None
        and body.default_budget_min > body.default_budget_max
    ):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Ngân sách tối thiểu không được lớn hơn ngân sách tối đa.",
        )

    pref = (
        db.query(UserPreference)
        .filter(UserPreference.user_id == current_user.id)
        .first()
    )
    if not pref:
        pref = UserPreference(id=uuid.uuid4(), user_id=current_user.id)
        db.add(pref)

    for field, value in body.model_dump(exclude_unset=True).items():
        setattr(pref, field, value)

    db.commit()
    db.refresh(pref)
    return pref.to_dict()


# ---------------------------------------------------------------------------
# Watchlist & Price Alerts
# ---------------------------------------------------------------------------


@router.get("/watchlist")
async def list_watchlist(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> List[Dict[str, Any]]:
    items = (
        db.query(WatchlistItem)
        .filter(WatchlistItem.user_id == current_user.id)
        .order_by(WatchlistItem.created_at.desc())
        .all()
    )
    return [item.to_dict() for item in items]


@router.post("/watchlist", status_code=status.HTTP_201_CREATED)
async def add_watchlist_item(
    body: WatchlistCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> Dict[str, Any]:
    existing = (
        db.query(WatchlistItem)
        .filter(
            WatchlistItem.user_id == current_user.id,
            WatchlistItem.product_url == body.product_url,
        )
        .first()
    )
    if existing:
        if body.current_price is not None:
            existing.current_price = Decimal(str(body.current_price))
        if body.target_price is not None:
            existing.target_price = Decimal(str(body.target_price))
        if body.notes is not None:
            existing.notes = body.notes
        db.commit()
        db.refresh(existing)
        return existing.to_dict()

    item = WatchlistItem(
        id=uuid.uuid4(),
        user_id=current_user.id,
        product_id=body.product_id,
        product_name=body.product_name,
        product_url=body.product_url,
        image_url=body.image_url,
        source=body.source,
        current_price=Decimal(str(body.current_price)) if body.current_price is not None else None,
        target_price=Decimal(str(body.target_price)) if body.target_price is not None else None,
        notes=body.notes,
    )
    db.add(item)
    db.commit()
    db.refresh(item)
    return item.to_dict()


@router.delete("/watchlist/{item_id}")
async def delete_watchlist_item(
    item_id: uuid.UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> Dict[str, Any]:
    item = db.query(WatchlistItem).filter(WatchlistItem.id == item_id).first()
    if not item:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Không tìm thấy sản phẩm trong danh sách theo dõi.",
        )
    _assert_watchlist_owner(item, current_user)
    db.delete(item)
    db.commit()
    return {"deleted": True, "id": str(item_id)}


# ---------------------------------------------------------------------------
# Price History
# ---------------------------------------------------------------------------


@router.get("/products/{product_id}/price-history")
async def get_price_history(
    product_id: int,
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    product = db.query(Product).filter(Product.id == product_id).first()
    if not product:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Không tìm thấy sản phẩm.",
        )

    rows = (
        db.query(PriceHistory)
        .filter(PriceHistory.product_id == product_id)
        .order_by(PriceHistory.recorded_at.asc())
        .all()
    )
    points = [
        {
            "date": r.recorded_at.isoformat() if r.recorded_at else None,
            "price": float(r.price),
            "source": r.source,
        }
        for r in rows
    ]
    if not points and product.price is not None:
        points.append(
            {
                "date": product.updated_at.isoformat() if product.updated_at else None,
                "price": float(product.price),
                "source": product.source,
            }
        )

    summary = summarize_price_trend([p["price"] for p in points])
    return {
        "product_id": product.id,
        "product_name": product.name,
        "currency": "VND",
        "data_points": points,
        "summary": summary,
    }
