"""
User Model - Enhanced for ChatSDK integration
"""
import uuid
from datetime import datetime
from sqlalchemy import Column, String, Boolean, DateTime, Integer
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.sql import func
from sqlalchemy.orm import relationship
from .base import Base


class User(Base):
    """Model cho bảng users - hỗ trợ cả registered users và guest users"""
    __tablename__ = "users"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    email = Column(String(255), unique=True, index=True, nullable=True)  # Null for guests
    password_hash = Column(String(255), nullable=True)  # Null for guests
    full_name = Column(String(255), nullable=True)
    
    # Guest user support
    is_guest = Column(Boolean, default=False, nullable=False)
    guest_chat_count = Column(Integer, default=0, nullable=False)  # Track 3-chat limit
    
    # Timestamps
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)
    
    # Relationships
    chats = relationship("Chat", back_populates="user", cascade="all, delete-orphan")
    documents = relationship("Document", back_populates="user", cascade="all, delete-orphan")
    
    def __repr__(self):
        if self.is_guest:
            return f"<User(id={self.id}, guest=True, chats={self.guest_chat_count})>"
        return f"<User(id={self.id}, email={self.email})>"
    
    @property
    def can_create_chat(self) -> bool:
        """Check if user can create a new chat (guests limited to 3)"""
        if not self.is_guest:
            return True
        return self.guest_chat_count < 3
    
    @property
    def chats_remaining(self) -> int:
        """For guests, return remaining chat quota"""
        if not self.is_guest:
            return -1  # Unlimited
        return max(0, 3 - self.guest_chat_count)
