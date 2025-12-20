"""
Vote Model - User feedback on messages (upvote/downvote)
"""
import uuid
from sqlalchemy import Column, Boolean, DateTime, ForeignKey
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.sql import func
from sqlalchemy.orm import relationship
from .base import Base


class Vote(Base):
    """Model cho bảng votes - feedback người dùng về tin nhắn"""
    __tablename__ = "votes"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    chat_id = Column(UUID(as_uuid=True), ForeignKey("chats.id", ondelete="CASCADE"), nullable=False)
    message_id = Column(UUID(as_uuid=True), ForeignKey("messages.id", ondelete="CASCADE"), nullable=False)
    
    # Vote value
    is_upvoted = Column(Boolean, nullable=False)  # True = upvote, False = downvote
    
    # Timestamps
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    
    # Relationships
    chat = relationship("Chat", back_populates="votes")
    message = relationship("Message")
    
    def __repr__(self):
        vote_type = "upvote" if self.is_upvoted else "downvote"
        return f"<Vote(id={self.id}, message={self.message_id}, type={vote_type})>"
