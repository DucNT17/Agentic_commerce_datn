"""
Authentication API Router
"""
import uuid
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, status, Response, Request
from sqlalchemy.orm import Session

from app.config import settings
from app.models.base import get_db
from app.models.user import User
from app.services.rate_limit import check_rate_limit
from app.schemas.auth import (
    UserCreate, 
    UserLogin, 
    Token, 
    UserResponse, 
    GuestSessionResponse
)
from app.api.deps import (
    get_password_hash, 
    verify_password, 
    create_access_token,
    get_current_user,
    get_guest_from_cookie
)

router = APIRouter()


# =============================================================================
# Register
# =============================================================================

@router.post("/register", response_model=UserResponse, status_code=status.HTTP_201_CREATED)
async def register(
    user_data: UserCreate,
    request: Request,
    db: Session = Depends(get_db)
):
    """
    Đăng ký tài khoản mới.
    """
    check_rate_limit(
        f"register:{request.client.host}",
        settings.rate_limit_auth_per_minute,
        window_seconds=60,
    )
    
    # DEBUG: Log the received password (remove in production!)
    # logger.info(f"[DEBUG] Register - Email: {user_data.email}")
    # logger.info(f"[DEBUG] Register - Password length: {len(user_data.password)}")
    # logger.info(f"[DEBUG] Register - Password starts with: {user_data.password[:3]}***")
    
    # Check if email exists
    existing_user = db.query(User).filter(User.email == user_data.email).first()
    if existing_user:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Email đã được sử dụng"
        )
    
    # Create new user
    new_user = User(
        id=uuid.uuid4(),
        email=user_data.email,
        password_hash=get_password_hash(user_data.password),
        full_name=user_data.full_name,
        is_guest=False,
        guest_chat_count=0
    )
    
    db.add(new_user)
    db.commit()
    db.refresh(new_user)
    
    return UserResponse(
        id=new_user.id,
        email=new_user.email,
        full_name=new_user.full_name,
        is_guest=False,
        chats_remaining=-1
    )


# =============================================================================
# Login
# =============================================================================

@router.post("/login", response_model=Token)
async def login(
    credentials: UserLogin,
    request: Request,
    db: Session = Depends(get_db)
):
    """
    Đăng nhập và nhận JWT token.
    """
    from loguru import logger

    check_rate_limit(
        f"login:{request.client.host}",
        settings.rate_limit_auth_per_minute,
        window_seconds=60,
    )

    logger.info(f"Login attempt for email: {credentials.email}")
    
    user = db.query(User).filter(User.email == credentials.email).first()
    
    if not user:
        logger.warning(f"User not found: {credentials.email}")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Email hoặc mật khẩu không đúng"
        )
    
    if not user.password_hash:
        logger.warning(f"User has no password hash: {credentials.email}")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Email hoặc mật khẩu không đúng"
        )
    
    password_valid = verify_password(credentials.password, user.password_hash)
    
    if not password_valid:
        logger.warning(f"Password mismatch for user: {credentials.email}")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Email hoặc mật khẩu không đúng"
        )
    
    access_token = create_access_token(user_id=user.id, is_guest=False)
    logger.info(f"Login successful for: {credentials.email}")
    
    return Token(access_token=access_token, token_type="bearer", user_id=str(user.id), full_name=user.full_name)


# =============================================================================
# Logout
# =============================================================================

@router.post("/logout")
async def logout(response: Response):
    """
    Đăng xuất - clear cookies.
    Note: JWT tokens are stateless, client should discard the token.
    """
    response.delete_cookie("guest_id")
    return {"message": "Đăng xuất thành công"}


# =============================================================================
# Get Current User
# =============================================================================

@router.get("/me", response_model=UserResponse)
async def get_me(current_user: User = Depends(get_current_user)):
    """
    Lấy thông tin user hiện tại.
    """
    return UserResponse(
        id=current_user.id,
        email=current_user.email,
        full_name=current_user.full_name,
        is_guest=current_user.is_guest,
        chats_remaining=current_user.chats_remaining
    )


# =============================================================================
# Guest Session - DISABLED
# =============================================================================
# Guest feature has been removed. Users must register/login to use the app.
# The endpoint is kept but returns 410 Gone to inform clients.

@router.post("/guest")
async def create_guest_session():
    """
    Guest session feature has been disabled.
    Users must register or login to use the application.
    """
    raise HTTPException(
        status_code=status.HTTP_410_GONE,
        detail="Tính năng khách đã bị vô hiệu hóa. Vui lòng đăng ký hoặc đăng nhập để sử dụng."
    )
