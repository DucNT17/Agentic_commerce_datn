"""
Chat Schemas for ChatSDK Integration
"""
from typing import Optional, List, Any
from uuid import UUID
from datetime import datetime
from pydantic import BaseModel, Field


# =============================================================================
# Message Schemas
# =============================================================================

class MessagePart(BaseModel):
    """Structured message part (ChatSDK compatible)"""
    type: str  # text, artifact, image, etc.
    text: Optional[str] = None
    artifact_id: Optional[str] = None
    data: Optional[Any] = None


class MessageCreate(BaseModel):
    """Message trong request"""
    role: str = Field(..., pattern="^(user|assistant|system)$")
    content: str


class MessageResponse(BaseModel):
    """Message trong response"""
    id: UUID
    role: str
    content: str
    parts: Optional[Any] = None  # Can be dict or list depending on storage format
    artifact_id: Optional[UUID] = None
    created_at: datetime
    
    class Config:
        from_attributes = True


# =============================================================================
# Chat Schemas
# =============================================================================

class ChatCreate(BaseModel):
    """Tạo chat mới (optional)"""
    title: Optional[str] = "New Chat"


class ChatRequest(BaseModel):
    """Main chat request - gửi tin nhắn"""
    id: Optional[UUID] = None  # Chat ID, None = new chat
    messages: List[MessageCreate]
    selected_chat_model: Optional[str] = "gpt-4o-mini"


class ChatResponse(BaseModel):
    """Chat info response"""
    id: UUID
    title: str
    visibility: str
    created_at: datetime
    updated_at: Optional[datetime] = None
    message_count: int = 0
    user_id: Optional[UUID] = None
    
    class Config:
        from_attributes = True


class ChatWithMessages(ChatResponse):
    """Chat with full message history"""
    messages: List[MessageResponse] = []


class ChatListResponse(BaseModel):
    """Paginated chat list"""
    chats: List[ChatResponse]
    total: int
    page: int
    page_size: int
    has_more: bool


# =============================================================================
# Vote Schemas
# =============================================================================

class VoteCreate(BaseModel):
    """Create vote on a message"""
    chat_id: UUID
    message_id: UUID
    is_upvoted: bool


class VoteResponse(BaseModel):
    """Vote response"""
    id: UUID
    chat_id: UUID
    message_id: UUID
    is_upvoted: bool
    created_at: datetime
    
    class Config:
        from_attributes = True
