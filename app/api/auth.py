"""
Authentication API Router
"""
import uuid
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, status, Response, Request
from sqlalchemy.orm import Session

from app.models.base import get_db
from app.models.user import User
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
    db: Session = Depends(get_db)
):
    """
    Đăng ký tài khoản mới.
    """
    from loguru import logger
    
    # DEBUG: Log the received password (remove in production!)
    logger.info(f"[DEBUG] Register - Email: {user_data.email}")
    logger.info(f"[DEBUG] Register - Password length: {len(user_data.password)}")
    logger.info(f"[DEBUG] Register - Password starts with: {user_data.password[:3]}***")
    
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
    db: Session = Depends(get_db)
):
    """
    Đăng nhập và nhận JWT token.
    """
    from loguru import logger
    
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
    
    logger.info(f"User found, password_hash length: {len(user.password_hash)}")
    logger.info(f"Password hash starts with: {user.password_hash[:10]}...")
    
    password_valid = verify_password(credentials.password, user.password_hash)
    logger.info(f"Password verification result: {password_valid}")
    
    if not password_valid:
        logger.warning(f"Password mismatch for user: {credentials.email}")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Email hoặc mật khẩu không đúng"
        )
    
    access_token = create_access_token(user_id=user.id, is_guest=False)
    logger.info(f"Login successful for: {credentials.email}")
    
    return Token(access_token=access_token, token_type="bearer", user_id=str(user.id))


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
# Guest Session
# =============================================================================

@router.post("/guest", response_model=GuestSessionResponse)
async def create_guest_session(
    request: Request,
    response: Response,
    db: Session = Depends(get_db)
):
    """
    Tạo guest session với giới hạn 3 cuộc hội thoại.
    """
    # Check for existing guest from cookie
    existing_guest = await get_guest_from_cookie(request, db)
    
    if existing_guest:
        # Return existing guest
        if existing_guest.guest_chat_count >= 3:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Bạn đã sử dụng hết 3 lượt chat miễn phí. Vui lòng đăng ký tài khoản để tiếp tục."
            )
        
        access_token = create_access_token(user_id=existing_guest.id, is_guest=True)
        
        return GuestSessionResponse(
            access_token=access_token,
            token_type="bearer",
            user_id=str(existing_guest.id),
            is_guest=True,
            chats_remaining=existing_guest.chats_remaining,
            message=f"Welcome back! You have {existing_guest.chats_remaining} free chats remaining."
        )
    
    # Create new guest user
    guest_id = uuid.uuid4()
    new_guest = User(
        id=guest_id,
        email=None,
        password_hash=None,
        full_name=None,
        is_guest=True,
        guest_chat_count=0
    )
    
    db.add(new_guest)
    db.commit()
    db.refresh(new_guest)
    
    # Create token
    access_token = create_access_token(user_id=guest_id, is_guest=True)
    
    # Set cookie for guest tracking
    response.set_cookie(
        key="guest_id",
        value=str(guest_id),
        httponly=True,
        max_age=86400 * 7,  # 7 days
        samesite="lax"
    )
    
    return GuestSessionResponse(
        access_token=access_token,
        token_type="bearer",
        user_id=str(guest_id),
        is_guest=True,
        chats_remaining=3,
        message="Guest session created. You have 3 free chats."
    )
