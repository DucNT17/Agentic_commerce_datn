"""
Message Model - Individual messages within a chat
"""
import uuid
from sqlalchemy import Column, String, DateTime, ForeignKey, Text
from sqlalchemy.dialects.postgresql import UUID, JSONB
from sqlalchemy.sql import func
from sqlalchemy.orm import relationship
from .base import Base


class Message(Base):
    """Model cho bảng messages - lưu trữ từng tin nhắn"""
    __tablename__ = "messages"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    chat_id = Column(UUID(as_uuid=True), ForeignKey("chats.id", ondelete="CASCADE"), nullable=False)
    
    # Message content
    role = Column(String(20), nullable=False)  # user, assistant, system
    content = Column(Text, nullable=False)
    
    # Structured parts (for ChatSDK compatibility)
    # Example: [{"type": "text", "text": "..."}, {"type": "artifact", "id": "..."}]
    parts = Column(JSONB, nullable=True)
    
    # Artifact reference (if this message contains/generated an artifact)
    artifact_id = Column(UUID(as_uuid=True), ForeignKey("documents.id", ondelete="SET NULL"), nullable=True)
    
    # Timestamps
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    
    # Relationships
    chat = relationship("Chat", back_populates="messages")
    artifact = relationship("Document", foreign_keys=[artifact_id])
    
    def __repr__(self):
        content_preview = self.content[:50] if self.content else ""
        return f"<Message(id={self.id}, role={self.role}, content={content_preview}...)>"
    
    def to_dict(self):
        """Convert to dict for API response"""
        return {
            "id": str(self.id),
            "role": self.role,
            "content": self.content,
            "parts": self.parts,
            "artifact_id": str(self.artifact_id) if self.artifact_id else None,
            "created_at": self.created_at.isoformat() if self.created_at else None
        }
