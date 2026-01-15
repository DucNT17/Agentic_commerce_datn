"""
Chat API Router - Main chat endpoints with SSE streaming
"""
import json
import uuid
from decimal import Decimal
from typing import Optional, AsyncGenerator, Any

from fastapi import APIRouter, Depends, HTTPException, status, Query
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session
from langchain_core.messages import HumanMessage, AIMessage

from app.models.base import get_db
from app.models.user import User
from app.models.chat import Chat
from app.models.message import Message
from app.models.document import Document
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


async def stream_langgraph_response(
    chat: Chat,
    user_message: str,
    existing_messages: list,
    db: Session
) -> AsyncGenerator[str, None]:
    """
    Stream LangGraph response as SSE events.
    """
    # Build state from existing messages
    messages = []
    
    # Variables để khôi phục state từ session trước
    restored_product_list = None
    restored_final_report = None
    
    for msg in existing_messages:
        if msg.role == "user":
            messages.append(HumanMessage(content=msg.content))
        elif msg.role == "assistant":
            messages.append(AIMessage(content=msg.content))
            
            # Khôi phục product_list và final_report từ message parts (nếu có)
            if msg.parts:
                try:
                    parts_data = msg.parts if isinstance(msg.parts, dict) else json.loads(msg.parts)
                    if parts_data.get("product_list"):
                        restored_product_list = parts_data["product_list"]
                    if parts_data.get("final_report"):
                        restored_final_report = parts_data["final_report"]
                except (json.JSONDecodeError, TypeError):
                    pass
    
    # Add current message
    messages.append(HumanMessage(content=user_message))
    
    # Xác định report_generated dựa trên việc có khôi phục được data không
    has_previous_report = restored_product_list is not None and len(restored_product_list) > 0
    
    print(f"[CHAT] Restored state: has_previous_report={has_previous_report}, product_count={len(restored_product_list) if restored_product_list else 0}")
    
    # Initial state - KHÔI PHỤC product_list và final_report từ session trước
    state = {
        "messages": messages,
        "user_request": user_message,
        "plan": None,
        "product_list": restored_product_list,  # ✅ Khôi phục từ message trước
        "final_report": restored_final_report,  # ✅ Khôi phục từ message trước
        "report_generated": has_previous_report,  # ✅ True chỉ khi có data thực sự
        "critique": None,
        "next_agent_to_call": None,
        "next_agent": None,
        "previous_agent": None
    }
    
    # Stream events
    full_response = ""
    artifact_id = None
    message_id = str(uuid.uuid4())
    
    # Variables để lưu state mới sau khi invoke
    new_product_list = None
    new_final_report = None
    
    try:
        # Run synchronously for now (LangGraph async support varies)
        final_state = shopping_graph.invoke(state)
        
        # Get the response
        if final_state.get("messages"):
            last_msg = final_state["messages"][-1]
            if hasattr(last_msg, 'content'):
                full_response = last_msg.content
        
        # Lưu product_list và final_report mới (nếu có)
        if final_state.get("product_list"):
            new_product_list = [
                p.model_dump() if hasattr(p, 'model_dump') else p 
                for p in final_state["product_list"]
            ]
        if final_state.get("final_report"):
            new_final_report = final_state["final_report"]
        
        # Send text-start event
        yield f"data: {json.dumps({'type': 'text-start', 'id': message_id})}\n\n"
        
        # Stream the response in chunks using new format
        chunk_size = 50
        for i in range(0, len(full_response), chunk_size):
            chunk = full_response[i:i+chunk_size]
            yield f"data: {json.dumps({'type': 'text-delta', 'id': message_id, 'delta': chunk})}\n\n"
        
        # Send text-end event
        yield f"data: {json.dumps({'type': 'text-end', 'id': message_id})}\n\n"
        
        # Check if we should create an artifact (product report)
        if final_state.get("final_report") and final_state.get("product_list"):
            # Create artifact
            artifact = Document(
                id=uuid.uuid4(),
                user_id=chat.user_id,
                title=f"Báo cáo: {user_message[:30]}...",
                content=final_state["final_report"],
                kind="product_report",
                artifact_metadata={
                    "query": user_message,
                    "product_count": len(final_state.get("product_list", [])),
                    "plan": final_state.get("plan")
                }
            )
            db.add(artifact)
            db.commit()
            artifact_id = artifact.id
            
            # Send artifact event
            yield f"data: {json.dumps({'type': 'artifact', 'kind': 'product_report', 'id': str(artifact.id), 'title': artifact.title})}\n\n"
        
        # Chuẩn bị parts để lưu state (product_list + final_report)
        message_parts = None
        # Ưu tiên lưu state mới, nếu không có thì giữ state cũ
        product_list_to_save = new_product_list or restored_product_list
        final_report_to_save = new_final_report or restored_final_report
        
        if product_list_to_save or final_report_to_save:
            # Serialize để xử lý Decimal và các loại không JSON-serializable
            message_parts = serialize_for_json({
                "product_list": product_list_to_save,
                "final_report": final_report_to_save
            })
        
        # Save assistant message với parts chứa state
        assistant_msg = Message(
            id=uuid.uuid4(),
            chat_id=chat.id,
            role="assistant",
            content=full_response,
            parts=message_parts,  # ✅ Lưu product_list + final_report
            artifact_id=artifact_id
        )
        db.add(assistant_msg)
        db.commit()
        
        # Finish event with usage info
        yield f"data: {json.dumps({'type': 'finish', 'finishReason': 'stop', 'usage': {'inputTokens': {'total': 0}, 'outputTokens': {'total': len(full_response)}}})}\n\n"
        
    except Exception as e:
        import traceback
        error_detail = traceback.format_exc()
        print(f"[CHAT ERROR] {error_detail}")
        error_msg = f"Lỗi xử lý: {str(e)}"
        yield f"data: {json.dumps({'type': 'error', 'error': error_msg})}\n\n"
        yield f"data: {json.dumps({'type': 'finish', 'finishReason': 'error'})}\n\n"


# =============================================================================
# Chat Endpoints
# =============================================================================

@router.post("/chat")
async def chat_endpoint(
    request: ChatRequest,
    db: Session = Depends(get_db),
    current_user: Optional[User] = Depends(get_current_user_optional)
):
    """
    Main chat endpoint with SSE streaming.
    Works for both authenticated users and guests.
    """
    # Get or create chat
    chat = None
    
    if request.id:
        # Try to find existing chat
        chat = db.query(Chat).filter(Chat.id == request.id).first()
        if not chat:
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
                    id=request.id,
                    user_id=current_user.id,
                    title=generate_chat_title(request.messages[0].content) if request.messages else "New Chat"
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
                    id=request.id,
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
                title=generate_chat_title(request.messages[0].content) if request.messages else "New Chat"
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
    if not request.messages:
        raise HTTPException(status_code=400, detail="No messages provided")
    
    last_message = request.messages[-1]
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
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Chat-ID": str(chat.id)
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
    from models.vote import Vote
    
    # Verify message exists
    message = db.query(Message).filter(Message.id == vote_data.message_id).first()
    if not message:
        raise HTTPException(status_code=404, detail="Message not found")
    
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
