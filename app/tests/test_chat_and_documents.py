"""Unit tests for Phase 1 chat security, UTF-8 status labels, documents auth, and eBay concurrency."""

import asyncio
import uuid
from datetime import datetime, timedelta
from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from app.api.chat import NEXT_STAGE_LABELS, NODE_STATUS_LABELS, assert_chat_write_access
from app.api.documents import _assert_document_owner
from app.config import extract_text_content, settings
from app.services import ebay_service as ebay_module
from app.services.ebay_service import EbayService, clear_shared_ebay_token


def test_extract_text_content_handles_str_and_gemini_blocks():
    assert extract_text_content("hello") == "hello"
    assert (
        extract_text_content(
            [
                {"type": "text", "text": "Xin chào "},
                {"type": "thinking", "thinking": "ignored"},
                {"type": "text", "text": "bạn!"},
            ]
        )
        == "Xin chào bạn!"
    )
    assert extract_text_content([]) == ""
    assert extract_text_content(None) == ""


def test_status_labels_are_clean_vietnamese_utf8():
    for label in list(NODE_STATUS_LABELS.values()) + list(NEXT_STAGE_LABELS.values()):
        assert "?" not in label
        assert len(label.strip()) > 5


def test_assert_chat_write_access_blocks_other_users_and_anonymous():
    owner_id = uuid.uuid4()
    other_id = uuid.uuid4()
    chat = SimpleNamespace(user_id=owner_id)

    # Owner allowed
    assert_chat_write_access(chat, SimpleNamespace(id=owner_id))

    # Another user forbidden (IDOR guard)
    with pytest.raises(HTTPException) as exc:
        assert_chat_write_access(chat, SimpleNamespace(id=other_id))
    assert exc.value.status_code == 403

    # Unauthenticated forbidden for owned chat
    with pytest.raises(HTTPException) as exc_anon:
        assert_chat_write_access(chat, None)
    assert exc_anon.value.status_code == 403

    # Anonymous chat allowed
    assert_chat_write_access(SimpleNamespace(user_id=None), None)


def test_assert_document_owner_enforces_ownership():
    owner_id = uuid.uuid4()
    other_id = uuid.uuid4()
    doc = SimpleNamespace(user_id=owner_id)

    _assert_document_owner(doc, SimpleNamespace(id=owner_id))

    with pytest.raises(HTTPException) as exc:
        _assert_document_owner(doc, SimpleNamespace(id=other_id))
    assert exc.value.status_code == 403


def test_ebay_service_uses_settings_fx_rate_and_parallel_details(monkeypatch):
    clear_shared_ebay_token()
    service = EbayService()
    assert service.config.usd_to_vnd_rate == settings.usd_to_vnd_rate

    async def fake_search_products(**kwargs):
        return {
            "products": [
                {"item_id": "1", "title": "Phone 1"},
                {"item_id": "2", "title": "Phone 2"},
                {"item_id": "3", "title": "Phone 3"},
            ],
            "total": 3,
        }

    in_flight = 0
    max_in_flight = 0

    async def fake_get_item_details(item_id: str, marketplace: str = "EBAY_US"):
        nonlocal in_flight, max_in_flight
        in_flight += 1
        max_in_flight = max(max_in_flight, in_flight)
        await asyncio.sleep(0.02)
        in_flight -= 1
        if item_id == "2":
            return {"error": "not found"}
        return {"item_id": item_id, "title": f"Detailed {item_id}", "specifications": {"ram": "8GB"}}

    monkeypatch.setattr(service, "search_products", fake_search_products)
    monkeypatch.setattr(service, "get_item_details", fake_get_item_details)

    result = asyncio.run(service.search_products_with_details(keywords="iphone", limit=3))
    assert result["total"] == 3
    assert max_in_flight >= 2
    assert result["products"][0]["specifications"] == {"ram": "8GB"}
    # Item 2 failed detail lookup -> falls back to summary with empty specifications
    assert result["products"][1]["item_id"] == "2"
    assert result["products"][1]["specifications"] == {}


def test_ebay_service_reuses_shared_oauth_token():
    clear_shared_ebay_token()
    ebay_module._SHARED_ACCESS_TOKEN = "cached-token-123"
    ebay_module._SHARED_TOKEN_EXPIRES_AT = datetime.now() + timedelta(hours=1)

    service = EbayService()
    service.config.access_token = ""
    ok = asyncio.run(service._ensure_valid_token())
    assert ok is True
    assert service.config.access_token == "cached-token-123"
    clear_shared_ebay_token()
