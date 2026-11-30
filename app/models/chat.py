"""
Chat Model - Conversation/session management
"""
import uuid
from sqlalchemy import Column, String, DateTime, ForeignKey, Text
from sqlalchemy.dialects.postgresql import UUID, JSONB
from sqlalchemy.sql import func
from sqlalchemy.orm import relationship
from .base import Base


class Chat(Base):
    """Model cho bảng chats - lưu trữ cuộc hội thoại"""
    __tablename__ = "chats"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=True)
    
    # Chat metadata
    title = Column(String(255), default="New Chat", nullable=False)
    visibility = Column(String(20), default="private", nullable=False)  # private, public

    # Agent state snapshot (product_list + final_report) so follow-ups do not
    # have to rehydrate the whole conversation from messages.parts.
    state = Column(JSONB, nullable=True)
    
    # Timestamps
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)
    
    # Relationships
    user = relationship("User", back_populates="chats")
    messages = relationship("Message", back_populates="chat", cascade="all, delete-orphan", order_by="Message.created_at")
    votes = relationship("Vote", back_populates="chat", cascade="all, delete-orphan")
    
    def __repr__(self):
        return f"<Chat(id={self.id}, title={self.title[:30]}...)>"
    
    @property
    def message_count(self) -> int:
        """Return number of messages in this chat"""
        return len(self.messages) if self.messages else 0
