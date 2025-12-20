"""
Base Artifact Generator - Abstract class for all artifact generators
"""
from abc import ABC, abstractmethod
from typing import Dict, Any, Optional
from uuid import UUID
import uuid

from sqlalchemy.orm import Session
from app.models.document import Document


class ArtifactGenerator(ABC):
    """Base class for artifact generators"""
    
    kind: str = "base"  # Override in subclasses
    
    @abstractmethod
    def generate_content(self, data: Dict[str, Any]) -> str:
        """Generate markdown content for the artifact"""
        pass
    
    @abstractmethod
    def generate_metadata(self, data: Dict[str, Any]) -> Dict[str, Any]:
        """Generate metadata for the artifact"""
        pass
    
    def create_artifact(
        self,
        title: str,
        data: Dict[str, Any],
        db: Session,
        user_id: Optional[UUID] = None
    ) -> Document:
        """
        Create and save an artifact to the database.
        
        Args:
            title: Artifact title
            data: Data to generate content and metadata from
            db: Database session
            user_id: Optional user ID
            
        Returns:
            Created Document object
        """
        content = self.generate_content(data)
        metadata = self.generate_metadata(data)
        
        artifact = Document(
            id=uuid.uuid4(),
            user_id=user_id,
            title=title,
            content=content,
            kind=self.kind,
            artifact_metadata=metadata
        )
        
        db.add(artifact)
        db.commit()
        db.refresh(artifact)
        
        return artifact
    
    def format_price(self, price: float) -> str:
        """Format price in VND"""
        return f"{price:,.0f}đ"
    
    def format_rating(self, rating: Optional[float]) -> str:
        """Format rating with stars"""
        if rating is None:
            return "N/A"
        stars = "⭐" * int(rating)
        return f"{rating:.1f} {stars}"
