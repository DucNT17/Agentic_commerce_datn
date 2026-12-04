"""
Chat API Router - Main chat endpoints with SSE streaming
"""
import asyncio
import json
import time
import uuid
from decimal import Decimal
from typing import Optional, AsyncGenerator, Any

from fastapi import APIRouter, Depends, HTTPException, status, Query, Request
from fastapi.responses import StreamingResponse
from loguru import logger
from sqlalchemy.orm import Session
from langchain_core.messages import HumanMessage, AIMessage

from app.config import settings
from app.config.config import extract_text_content
from app.models.base import get_db
from app.models.user import User
from app.models.chat import Chat
from app.models.commerce import UserPreference
from app.models.message import Message
from app.models.document import Document
from app.services.rate_limit import check_rate_limit

from app.schemas.chat import (
    ChatRequest,
    ChatResponse,
    ChatWithMessages,
    ChatListResponse,
    MessageResponse,
    VoteCreate,
    VoteResponse
)
from app.api.deps import get_current_user, get_current_user_optional

# Import LangGraph workflow
from app.graph.workflow import shopping_graph

router = APIRouter()


# =============================================================================
# Helper Functions
# =============================================================================

def serialize_for_json(obj: Any) -> Any:
    """
    Chuyển đổi đối tượng thành dạng có thể serialize JSON.
    Xử lý Decimal, datetime, date và các loại đặc biệt khác.
    """
    from datetime import datetime, date
    
    if isinstance(obj, Decimal):
        return float(obj)
    elif isinstance(obj, datetime):
        return obj.isoformat()
    elif isinstance(obj, date):
        return obj.isoformat()
    elif isinstance(obj, dict):
        return {k: serialize_for_json(v) for k, v in obj.items()}
    elif isinstance(obj, list):
        return [serialize_for_json(item) for item in obj]
    else:
        return obj

def generate_chat_title(first_message: str) -> str:
    """Generate a title from first message"""
    # Truncate to 50 chars
    title = first_message[:50]
    if len(first_message) > 50:
        title += "..."
    return title


NODE_STATUS_LABELS = {
    "manager": "Đang phân tích yêu cầu",
    "planner": "Đang lập kế hoạch tìm kiếm",
    "data_agent": "Đang tìm kiếm sản phẩm trên Tiki & eBay",
    "buyer": "Đang chấm điểm, phân tích và so sánh",
}

NEXT_STAGE_LABELS = {
    "manager": "Đang phân tích yêu cầu",
    "planner": "Đang lập kế hoạch tìm kiếm",
    "data_agent": "Đang tìm kiếm sản phẩm trên Tiki & eBay",
    "buyer": "Đang chấm điểm, phân tích và so sánh",
}

SSE_HEADERS = {
    "Cache-Control": "no-cache",
    "Connection": "keep-alive",
    "X-Accel-Buffering": "no",
}


def _sse(payload: dict) -> str:
    return f"data: {json.dumps(payload, ensure_ascii=False)}\n\n"


def assert_chat_write_access(chat: Chat, current_user: Optional[User]) -> None:
    """Prevent IDOR: owned chats can only be modified by their owner."""
    if chat.user_id is None:
        return
    if current_user is None or chat.user_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Bạn không có quyền truy cập cuộc trò chuyện này.",
        )


def _restore_chat_state(chat: Chat, existing_messages: list) -> tuple:
    """Read the saved agent state from chats.state, falling back to legacy message.parts."""
    product_list = None
    final_report = None
    scored_products = None

    saved = getattr(chat, "state", None)
    if isinstance(saved, dict):
        product_list = saved.get("product_list")
        final_report = saved.get("final_report")
        scored_products = saved.get("scored_products")

    if product_list is None:
        for msg in existing_messages:
            if msg.role != "assistant" or not msg.parts:
                continue
            try:
                parts_data = msg.parts if isinstance(msg.parts, dict) else json.loads(msg.parts)
                if parts_data.get("product_list"):
                    product_list = parts_data["product_list"]
                if parts_data.get("final_report"):
                    final_report = parts_data["final_report"]
            except (json.JSONDecodeError, TypeError):
                continue

    return product_list, final_report, scored_products


def build_commerce_ui_payload(final_state: dict) -> Optional[dict]:
    """Build structured product cards + criteria breakdown payload for Rich Commerce UI."""
    raw_products = final_state.get("product_list") or []
    if not raw_products:
        return None

    products_dicts = [
        p.model_dump() if hasattr(p, "model_dump") else dict(p)
        for p in raw_products
    ]
    scored_list = final_state.get("scored_products") or []
    score_by_index = {
        int(s["product_index"]): s
        for s in scored_list
        if isinstance(s, dict) and "product_index" in s
    }

    cards = []
    if scored_list:
        ordered_indices = [
            int(s["product_index"])
            for s in scored_list
            if isinstance(s, dict) and "product_index" in s and 0 <= int(s["product_index"]) < len(products_dicts)
        ]
    else:
        ordered_indices = list(range(len(products_dicts)))

    for rank, idx in enumerate(ordered_indices[:8], start=1):
        prod = products_dicts[idx]
        score_obj = score_by_index.get(idx, {})
        criteria = {
            k.replace("_score", ""): float(v)
            for k, v in score_obj.items()
            if k.endswith("_score") and isinstance(v, (int, float))
        }
        cards.append(
            {
                "rank": rank,
                "name": prod.get("name") or "",
                "brand": prod.get("brand"),
                "category": prod.get("category"),
                "source": prod.get("source") or "tiki",
                "priceVnd": float(prod.get("price_vnd") or 0),
                "url": prod.get("url") or "",
                "imageUrl": prod.get("image_url"),
                "ratingScore": prod.get("rating_score"),
                "weightedTotal": score_obj.get("weighted_total"),
                "criteriaScores": criteria,
            }
        )

    if not cards:
        return None

    grounding = final_state.get("grounding_report") or {}
    return serialize_for_json(
        {
            "profileLabel": final_state.get("scoring_profile_label") or "Cân bằng",
            "groundingScore": grounding.get("grounding_score"),
            "relaxationNotes": final_state.get("relaxation_notes") or [],
            "products": cards,
        }
    )


def _load_user_preferences(chat: Chat, db: Session) -> Optional[dict]:
    if chat.user_id is None:
        return None
    try:
        pref = (
            db.query(UserPreference)
            .filter(UserPreference.user_id == chat.user_id)
            .first()
        )
        return pref.to_dict() if pref else None
    except Exception as exc:  # noqa: BLE001 - optional personalization table
        logger.debug("UserPreference lookup skipped: {}", exc)
        return None


async def stream_langgraph_response(
    chat: Chat,
    user_message: str,
    existing_messages: list,
    db: Session
) -> AsyncGenerator[str, None]:
    """Stream a LangGraph run as SSE without blocking the event loop.

    Graph updates are consumed with ``astream`` so the connection receives
    progress events while the (sync) agents run in LangGraph's executor, and an
    overall timeout bounds runaway requests.
    """
    messages = []
    for msg in existing_messages:
        if msg.role == "user":
            messages.append(HumanMessage(content=msg.content))
        elif msg.role == "assistant":
            messages.append(AIMessage(content=msg.content))
    messages.append(HumanMessage(content=user_message))

    restored_product_list, restored_final_report, restored_scored_products = _restore_chat_state(chat, existing_messages)
    user_preferences = _load_user_preferences(chat, db)
    has_previous_report = bool(restored_product_list) and restored_final_report is not None
    logger.info(
        "Chat stream start: chat={} restored={} products={} personalized={}",
        chat.id,
        has_previous_report,
        len(restored_product_list or []),
        bool(user_preferences),
    )

    state = {
        "messages": messages,
        "user_request": user_message,
        "plan": None,
        "product_list": restored_product_list,
        "final_report": restored_final_report,
        "report_generated": has_previous_report,
        "critique": None,
        "next_agent_to_call": None,
        "next_agent": None,
        "previous_agent": None,
        "intent_level": None,
        "relaxation_notes": [],
        "scored_products": restored_scored_products,
        "scoring_weights": None,
        "scoring_profile_label": None,
        "grounding_report": None,
        "user_preferences": user_preferences,
    }

    message_id = str(uuid.uuid4())
    started_at = time.perf_counter()
    final_state = dict(state)
    final_state["messages"] = list(messages)
    text_started = False
    streamed_chunks: list[str] = []

    yield _sse({"type": "data-status", "data": {"node": "manager", "label": "Đang phân tích yêu cầu"}})

    try:
        async with asyncio.timeout(settings.request_timeout_seconds):
            async for mode, payload in shopping_graph.astream(
                state,
                stream_mode=["updates", "messages", "custom"],
            ):
                if mode == "custom" and isinstance(payload, dict):
                    yield _sse({"type": "data-activity", "data": payload})
                    if payload.get("label"):
                        yield _sse(
                            {
                                "type": "data-status",
                                "data": {
                                    "node": payload.get("id"),
                                    "label": payload["label"],
                                },
                            }
                        )
                elif mode == "messages":
                    msg_chunk, metadata = payload
                    tags = metadata.get("tags") or [] if isinstance(metadata, dict) else []
                    if "buyer_response" not in tags:
                        continue
                    token = extract_text_content(getattr(msg_chunk, "content", ""))
                    if not token:
                        continue
                    if not text_started:
                        yield _sse({"type": "text-start", "id": message_id})
                        text_started = True
                    streamed_chunks.append(token)
                    yield _sse(
                        {
                            "type": "text-delta",
                            "id": message_id,
                            "delta": token,
                        }
                    )
                elif mode == "updates" and isinstance(payload, dict):
                    for node, delta in payload.items():
                        if node.startswith("__") or not isinstance(delta, dict):
                            continue
                        logger.debug("Chat node update: {}", node)
                        for key, value in delta.items():
                            if key == "messages" and value:
                                final_state["messages"].extend(value)
                            else:
                                final_state[key] = value

                        # Emit progress label for the upcoming stage
                        next_node = None
                        if node == "manager":
                            next_node = delta.get("next_agent_to_call")
                        elif node == "planner":
                            next_node = "data_agent"
                        elif node == "data_agent":
                            next_node = "buyer"
                        elif node == "buyer" and delta.get("next_agent") == "manager":
                            next_node = "manager"

                        if next_node and next_node in NEXT_STAGE_LABELS:
                            yield _sse(
                                {
                                    "type": "data-status",
                                    "data": {
                                        "node": next_node,
                                        "label": NEXT_STAGE_LABELS[next_node],
                                    },
                                }
                            )
    except TimeoutError:
        logger.error(
            "Chat stream timed out after {}s (chat={})",
            settings.request_timeout_seconds,
            chat.id,
        )
        timeout_msg = "Xin lỗi, yêu cầu xử lý quá lâu do máy chủ AI phản hồi chậm. Vui lòng thử lại sau giây lát."
        if not text_started:
            yield _sse({"type": "text-start", "id": message_id})
            yield _sse({"type": "text-delta", "id": message_id, "delta": timeout_msg})
        yield _sse({"type": "text-end", "id": message_id})
        yield _sse({"type": "error", "errorText": timeout_msg})
        yield _sse({"type": "finish", "finishReason": "error"})
        return
    except Exception as exc:  # noqa: BLE001 - stream must terminate cleanly
        logger.exception("Chat stream failed (chat={}): {}", chat.id, exc)
        error_msg = "Xin lỗi, hệ thống AI đang gặp gián đoạn tạm thời. Vui lòng thử lại sau giây lát."
        if not text_started:
            yield _sse({"type": "text-start", "id": message_id})
            yield _sse({"type": "text-delta", "id": message_id, "delta": error_msg})
        yield _sse({"type": "text-end", "id": message_id})
        yield _sse({"type": "error", "errorText": error_msg})
        yield _sse({"type": "finish", "finishReason": "error"})
        return

    full_response = ""
    if final_state.get("messages"):
        last_msg = final_state["messages"][-1]
        full_response = extract_text_content(getattr(last_msg, "content", ""))
    if not full_response and streamed_chunks:
        full_response = "".join(streamed_chunks)

    # Fallback for static responses (greeting, out-of-scope, no products)
    if not text_started:
        yield _sse({"type": "text-start", "id": message_id})
        text_started = True
        chunk_size = 40
        for offset in range(0, len(full_response), chunk_size):
            yield _sse(
                {
                    "type": "text-delta",
                    "id": message_id,
                    "delta": full_response[offset : offset + chunk_size],
                }
            )
            await asyncio.sleep(0)
    yield _sse({"type": "text-end", "id": message_id})

    # Emit structured Commerce UI payload (interactive product cards + score breakdown)
    commerce_payload = build_commerce_ui_payload(final_state)
    if commerce_payload:
        yield _sse({"type": "data-products", "data": commerce_payload})

    artifact_id = None
    if chat.user_id is not None and final_state.get("final_report") and final_state.get("product_list"):
        is_comparison = final_state.get("intent_level") == 2
        artifact_kind = "product_comparison" if is_comparison else "product_report"
        title_prefix = "So sánh" if is_comparison else "Báo cáo"
        trimmed_query = user_message[:40] + ("..." if len(user_message) > 40 else "")
        artifact = Document(
            id=uuid.uuid4(),
            user_id=chat.user_id,
            title=f"{title_prefix}: {trimmed_query}",
            content=final_state["final_report"],
            kind=artifact_kind,
            artifact_metadata={
                "query": user_message,
                "product_count": len(final_state.get("product_list", [])),
                "plan": final_state.get("plan"),
                "scoring_profile": final_state.get("scoring_profile_label"),
                "scoring_weights": final_state.get("scoring_weights"),
                "scored_products": final_state.get("scored_products"),
                "grounding_report": final_state.get("grounding_report"),
            },
        )
        db.add(artifact)
        db.commit()
        artifact_id = artifact.id
        yield _sse(
            {
                "type": "artifact",
                "kind": artifact_kind,
                "id": str(artifact.id),
                "title": artifact.title,
            }
        )
        yield _sse(
            {
                "type": "data-artifact",
                "data": {
                    "id": str(artifact.id),
                    "title": artifact.title,
                    "kind": artifact_kind,
                },
            }
        )

    if chat.user_id is not None:
        product_list_to_save = final_state.get("product_list") or restored_product_list
        final_report_to_save = final_state.get("final_report") or restored_final_report
        scored_products_to_save = final_state.get("scored_products") or restored_scored_products
        if product_list_to_save is not None or final_report_to_save is not None:
            if product_list_to_save:
                product_list_to_save = [
                    product.model_dump() if hasattr(product, "model_dump") else product
                    for product in product_list_to_save
                ]
            chat.state = serialize_for_json(
                {
                    "product_list": product_list_to_save,
                    "final_report": final_report_to_save,
                    "scored_products": scored_products_to_save,
                }
            )
            db.add(chat)

        assistant_msg = Message(
            id=uuid.uuid4(),
            chat_id=chat.id,
            role="assistant",
            content=full_response,
            parts=None,
            artifact_id=artifact_id,
        )
        db.add(assistant_msg)
        db.commit()

    elapsed_ms = int((time.perf_counter() - started_at) * 1000)
    logger.info(
        "Chat stream done: chat={} chars={} streamed_tokens={} elapsed_ms={}",
        chat.id,
        len(full_response),
        len(streamed_chunks),
        elapsed_ms,
    )
    yield _sse(
        {
            "type": "finish",
            "finishReason": "stop",
            "usage": {
                "inputTokens": {"total": 0},
                "outputTokens": {"total": len(full_response)},
            },
        }
    )


# =============================================================================
# Chat Endpoints
# =============================================================================

@router.post("/chat")
async def chat_endpoint(
    request_body: ChatRequest,
    request: Request,
    db: Session = Depends(get_db),
    current_user: Optional[User] = Depends(get_current_user_optional)
):
    """
    Main chat endpoint with SSE streaming.
    Works for both authenticated users and guests.
    """
    principal = f"user:{current_user.id}" if current_user else f"ip:{request.client.host}"
    check_rate_limit(
        f"chat:{principal}",
        settings.rate_limit_chat_per_minute,
        window_seconds=60,
    )

    # Get or create chat
    chat = None
    
    if request_body.id:
        # Try to find existing chat
        chat = db.query(Chat).filter(Chat.id == request_body.id).first()
        if chat:
            assert_chat_write_access(chat, current_user)
        else:
            # Chat not found - create new chat with provided ID
            # This handles the case when ChatSDK generates a UUID on frontend
            if current_user:
                # Check guest limit
                if current_user.is_guest and current_user.guest_chat_count >= 3:
                    raise HTTPException(
                        status_code=403,
                        detail="Bạn đã sử dụng hết 3 lượt chat miễn phí. Vui lòng đăng ký để tiếp tục."
                    )
                
                # Create new chat with the provided ID
                chat = Chat(
                    id=request_body.id,
                    user_id=current_user.id,
                    title=generate_chat_title(request_body.messages[0].content) if request_body.messages else "New Chat"
                )
                db.add(chat)
                
                # Increment guest counter
                if current_user.is_guest:
                    current_user.guest_chat_count += 1
                
                db.commit()
                db.refresh(chat)
            else:
                # Anonymous chat (not saved)
                chat = Chat(
                    id=request_body.id,
                    user_id=None,
                    title="Guest Chat"
                )
    else:
        # New chat
        if current_user:
            # Check guest limit
            if current_user.is_guest and current_user.guest_chat_count >= 3:
                raise HTTPException(
                    status_code=403,
                    detail="Bạn đã sử dụng hết 3 lượt chat miễn phí. Vui lòng đăng ký để tiếp tục."
                )
            
            # Create new chat
            chat = Chat(
                id=uuid.uuid4(),
                user_id=current_user.id,
                title=generate_chat_title(request_body.messages[0].content) if request_body.messages else "New Chat"
            )
            db.add(chat)
            
            # Increment guest counter
            if current_user.is_guest:
                current_user.guest_chat_count += 1
            
            db.commit()
            db.refresh(chat)
        else:
            # Anonymous chat (not saved)
            chat = Chat(
                id=uuid.uuid4(),
                user_id=None,
                title="Guest Chat"
            )
    
    # Get last user message
    if not request_body.messages:
        raise HTTPException(status_code=400, detail="No messages provided")
    
    last_message = request_body.messages[-1]
    if last_message.role != "user":
        raise HTTPException(status_code=400, detail="Last message must be from user")
    
    # Save user message (if chat is persisted)
    if chat.user_id:
        user_msg = Message(
            id=uuid.uuid4(),
            chat_id=chat.id,
            role="user",
            content=last_message.content
        )
        db.add(user_msg)
        db.commit()
    
    # Get existing messages for context
    existing_messages = []
    if chat.user_id:
        existing_messages = db.query(Message).filter(
            Message.chat_id == chat.id
        ).order_by(Message.created_at).all()
    
    # Return streaming response
    return StreamingResponse(
        stream_langgraph_response(chat, last_message.content, existing_messages[:-1], db),
        media_type="text/event-stream",
        headers={
            **SSE_HEADERS,
            "X-Chat-ID": str(chat.id),
        }
    )


@router.get("/chat/{chat_id}", response_model=ChatWithMessages)
async def get_chat(
    chat_id: uuid.UUID,
    db: Session = Depends(get_db),
    current_user: Optional[User] = Depends(get_current_user_optional)
):
    """
    Get chat with all messages.
    Public chats can be viewed by anyone.
    Private chats can only be viewed by the owner.
    """
    # First, try to find the chat
    chat = db.query(Chat).filter(Chat.id == chat_id).first()
    
    if not chat:
        raise HTTPException(status_code=404, detail="Chat not found")
    
    # Check access permissions
    is_owner = current_user and chat.user_id == current_user.id
    is_public = chat.visibility == "public"
    
    if not is_owner and not is_public:
        raise HTTPException(status_code=403, detail="Access denied - this chat is private")
    
    messages = db.query(Message).filter(
        Message.chat_id == chat_id
    ).order_by(Message.created_at).all()
    
    return ChatWithMessages(
        id=chat.id,
        title=chat.title,
        visibility=chat.visibility,
        created_at=chat.created_at,
        updated_at=chat.updated_at,
        message_count=len(messages),
        user_id=chat.user_id,
        messages=[
            MessageResponse(
                id=m.id,
                role=m.role,
                content=m.content,
                parts=m.parts,
                artifact_id=m.artifact_id,
                created_at=m.created_at
            ) for m in messages
        ]
    )


@router.delete("/chat/{chat_id}")
async def delete_chat(
    chat_id: uuid.UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """
    Delete a chat and all its messages.
    """
    chat = db.query(Chat).filter(
        Chat.id == chat_id,
        Chat.user_id == current_user.id
    ).first()
    
    if not chat:
        raise HTTPException(status_code=404, detail="Chat not found")
    
    db.delete(chat)
    db.commit()
    
    return {"message": "Chat deleted successfully"}


@router.patch("/chat/{chat_id}/visibility")
async def update_chat_visibility(
    chat_id: uuid.UUID,
    visibility_data: dict,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """
    Update chat visibility (public/private).
    """
    chat = db.query(Chat).filter(
        Chat.id == chat_id,
        Chat.user_id == current_user.id
    ).first()
    
    if not chat:
        raise HTTPException(status_code=404, detail="Chat not found")
    
    visibility = visibility_data.get("visibility", "private")
    chat.visibility = visibility
    db.commit()
    
    return {"message": "Visibility updated", "visibility": visibility}

@router.get("/history", response_model=ChatListResponse)
async def get_chat_history(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """
    Get paginated chat history for current user.
    """
    # Total count
    total = db.query(Chat).filter(Chat.user_id == current_user.id).count()
    
    # Paginated results
    chats = db.query(Chat).filter(
        Chat.user_id == current_user.id
    ).order_by(Chat.created_at.desc()).offset(
        (page - 1) * page_size
    ).limit(page_size).all()
    
    return ChatListResponse(
        chats=[
            ChatResponse(
                id=c.id,
                title=c.title,
                visibility=c.visibility,
                created_at=c.created_at,
                updated_at=c.updated_at,
                message_count=c.message_count
            ) for c in chats
        ],
        total=total,
        page=page,
        page_size=page_size,
        has_more=(page * page_size) < total
    )


# =============================================================================
# Vote Endpoint
# =============================================================================

@router.post("/vote", response_model=VoteResponse)
async def create_vote(
    vote_data: VoteCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """
    Create or update vote on a message.
    """
    from app.models.vote import Vote
    
    # Verify message exists and belongs to a chat owned by current_user
    message = db.query(Message).filter(Message.id == vote_data.message_id).first()
    if not message:
        raise HTTPException(status_code=404, detail="Message not found")

    if message.chat_id != vote_data.chat_id:
        raise HTTPException(status_code=400, detail="Message does not belong to chat")

    chat = db.query(Chat).filter(Chat.id == message.chat_id).first()
    if not chat:
        raise HTTPException(status_code=404, detail="Chat not found")
    assert_chat_write_access(chat, current_user)
    
    # Check if vote exists
    existing_vote = db.query(Vote).filter(
        Vote.message_id == vote_data.message_id
    ).first()
    
    if existing_vote:
        existing_vote.is_upvoted = vote_data.is_upvoted
        db.commit()
        db.refresh(existing_vote)
        return VoteResponse(
            id=existing_vote.id,
            chat_id=existing_vote.chat_id,
            message_id=existing_vote.message_id,
            is_upvoted=existing_vote.is_upvoted,
            created_at=existing_vote.created_at
        )
    
    # Create new vote
    new_vote = Vote(
        id=uuid.uuid4(),
        chat_id=vote_data.chat_id,
        message_id=vote_data.message_id,
        is_upvoted=vote_data.is_upvoted
    )
    
    db.add(new_vote)
    db.commit()
    db.refresh(new_vote)
    
    return VoteResponse(
        id=new_vote.id,
        chat_id=new_vote.chat_id,
        message_id=new_vote.message_id,
        is_upvoted=new_vote.is_upvoted,
        created_at=new_vote.created_at
    )
