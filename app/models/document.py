"""
Document Model - Artifacts storage (product reports, comparisons, etc.)
"""
import uuid
from sqlalchemy import Column, String, DateTime, ForeignKey, Text
from sqlalchemy.dialects.postgresql import UUID, JSONB
from sqlalchemy.sql import func
from sqlalchemy.orm import relationship
from .base import Base


class Document(Base):
    """
    Model cho bảng documents - lưu trữ artifacts
    
    Artifact types:
    - product_report: Báo cáo sản phẩm chi tiết
    - product_comparison: So sánh 2-4 sản phẩm
    - price_chart: Biểu đồ lịch sử giá (JSON data)
    - shopping_list: Danh sách mua sắm
    """
    __tablename__ = "documents"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    
    # Document content
    title = Column(String(255), nullable=False)
    content = Column(Text, nullable=False)  # Markdown or JSON content
    kind = Column(String(50), nullable=False, index=True)  # Artifact type
    
    # Flexible metadata storage (renamed from 'metadata' - reserved by SQLAlchemy)
    # For product_report: {"query": "...", "products": [...], "total_count": N}
    # For product_comparison: {"products": [...], "comparison_fields": [...], "winner": "..."}
    # For price_chart: {"product_name": "...", "data_points": [...], "chart_type": "line"}
    # For shopping_list: {"items": [...], "total_price": N}
    artifact_metadata = Column(JSONB, nullable=True)
    
    # Timestamps
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)
    
    # Relationships
    user = relationship("User", back_populates="documents")
    
    def __repr__(self):
        return f"<Document(id={self.id}, kind={self.kind}, title={self.title[:30]}...)>"
    
    def to_dict(self):
        """Convert to dict for API response"""
        return {
            "id": str(self.id),
            "title": self.title,
            "content": self.content,
            "kind": self.kind,
            "metadata": self.artifact_metadata,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None
        }
