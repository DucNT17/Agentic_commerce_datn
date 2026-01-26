"""
Authentication Schemas for ChatSDK Integration
"""
from typing import Optional
from uuid import UUID
from pydantic import BaseModel, EmailStr, Field


# =============================================================================
# Request Schemas
# =============================================================================

class UserCreate(BaseModel):
    """Schema cho đăng ký user mới"""
    email: EmailStr
    password: str = Field(..., min_length=6, description="Mật khẩu tối thiểu 6 ký tự")
    full_name: Optional[str] = None


class UserLogin(BaseModel):
    """Schema cho đăng nhập"""
    email: EmailStr
    password: str


# =============================================================================
# Response Schemas
# =============================================================================

class Token(BaseModel):
    """JWT Token response"""
    access_token: str
    token_type: str = "bearer"
    user_id: str  # UUID as string for frontend compatibility
    full_name: Optional[str] = None  # User's full name for display
    expires_in: int = 86400  # 24 hours in seconds


class TokenData(BaseModel):
    """Data extracted from JWT token"""
    user_id: UUID
    is_guest: bool = False


class UserResponse(BaseModel):
    """User info response"""
    id: UUID
    email: Optional[str] = None
    full_name: Optional[str] = None
    is_guest: bool = False
    chats_remaining: int = -1  # -1 = unlimited (for registered users)
    
    class Config:
        from_attributes = True


class GuestSessionResponse(BaseModel):
    """Guest session creation response"""
    access_token: str
    token_type: str = "bearer"
    user_id: str  # UUID as string for frontend compatibility
    is_guest: bool = True
    chats_remaining: int = 3
    message: str = "Guest session created. You have 3 free chats."


class AuthError(BaseModel):
    """Auth error response"""
    detail: str
    error_code: Optional[str] = None
