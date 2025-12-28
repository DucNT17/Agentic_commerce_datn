"""
Authentication Dependencies - JWT handling and user extraction
"""
import os
from datetime import datetime, timedelta
from typing import Optional
from uuid import UUID

import bcrypt
from fastapi import Depends, HTTPException, status, Request
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from jose import JWTError, jwt
from sqlalchemy.orm import Session

from app.models.base import get_db
from app.models.user import User
from app.schemas.auth import TokenData

# =============================================================================
# Configuration
# =============================================================================

SECRET_KEY = os.getenv("JWT_SECRET_KEY", "your-super-secret-key-change-in-production")
ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_HOURS = 24

# Bearer token extractor
bearer_scheme = HTTPBearer(auto_error=False)


# =============================================================================
# Password Utilities
# =============================================================================

def verify_password(plain_password: str, hashed_password: str) -> bool:
    """Verify password against hash"""
    return bcrypt.checkpw(
        plain_password.encode('utf-8'), 
        hashed_password.encode('utf-8')
    )


def get_password_hash(password: str) -> str:
    """Hash password"""
    salt = bcrypt.gensalt()
    hashed = bcrypt.hashpw(password.encode('utf-8'), salt)
    return hashed.decode('utf-8')


# =============================================================================
# JWT Utilities
# =============================================================================

def create_access_token(user_id: UUID, is_guest: bool = False, expires_delta: Optional[timedelta] = None) -> str:
    """Create JWT access token"""
    if expires_delta:
        expire = datetime.utcnow() + expires_delta
    else:
        expire = datetime.utcnow() + timedelta(hours=ACCESS_TOKEN_EXPIRE_HOURS)
    
    to_encode = {
        "sub": str(user_id),
        "is_guest": is_guest,
        "exp": expire
    }
    
    return jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)


def decode_token(token: str) -> Optional[TokenData]:
    """Decode and validate JWT token"""
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        user_id = payload.get("sub")
        is_guest = payload.get("is_guest", False)
        
        if user_id is None:
            return None
            
        return TokenData(user_id=UUID(user_id), is_guest=is_guest)
    except JWTError:
        return None


# =============================================================================
# Dependency Injection
# =============================================================================

async def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(bearer_scheme),
    db: Session = Depends(get_db)
) -> User:
    """
    Get current authenticated user.
    Raises 401 if not authenticated.
    """
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )
    
    if not credentials:
        raise credentials_exception
    
    token_data = decode_token(credentials.credentials)
    if token_data is None:
        raise credentials_exception
    
    user = db.query(User).filter(User.id == token_data.user_id).first()
    if user is None:
        raise credentials_exception
    
    return user


async def get_current_user_optional(
    credentials: HTTPAuthorizationCredentials = Depends(bearer_scheme),
    db: Session = Depends(get_db)
) -> Optional[User]:
    """
    Get current user if authenticated, None otherwise.
    For endpoints that work with both auth and guest.
    """
    if not credentials:
        return None
    
    token_data = decode_token(credentials.credentials)
    if token_data is None:
        return None
    
    return db.query(User).filter(User.id == token_data.user_id).first()


async def get_guest_from_cookie(request: Request, db: Session = Depends(get_db)) -> Optional[User]:
    """
    Get guest user from cookie if exists.
    """
    guest_id = request.cookies.get("guest_id")
    if not guest_id:
        return None
    
    try:
        user = db.query(User).filter(
            User.id == UUID(guest_id),
            User.is_guest == True
        ).first()
        return user
    except (ValueError, Exception):
        return None
