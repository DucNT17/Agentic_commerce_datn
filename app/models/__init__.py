"""
SQLAlchemy Models cho Agentic Commerce + ChatSDK Integration
"""
# Import Base từ file riêng để tránh circular import
from .base import Base, SessionLocal, get_db, engine

# Import tất cả models ở đây để Alembic có thể detect
from .user import User
from .chat import Chat
from .message import Message
from .document import Document
from .vote import Vote
from .product import Product
from .commerce import PriceHistory, UserPreference, WatchlistItem

__all__ = [
    "Base", 
    "SessionLocal", 
    "get_db",
    "engine",
    "User",
    "Chat",
    "Message", 
    "Document",
    "Vote",
    "Product",
    "PriceHistory",
    "UserPreference",
    "WatchlistItem",
]
