"""
Main FastAPI application - ChatSDK Backend
"""
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from loguru import logger

from app.config import settings

# Import routers
from app.api.auth import router as auth_router
from app.api.chat import router as chat_router

# Create FastAPI app
app = FastAPI(
    title=settings.app_name,
    version=settings.app_version,
    description="Hệ thống AI Agent thông minh cho thương mại điện tử - ChatSDK Backend",
    docs_url="/docs",
    redoc_url="/redoc",
)

# Configure CORS for ChatSDK frontend
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=settings.cors_allow_credentials,
    allow_methods=settings.cors_allow_methods,
    allow_headers=settings.cors_allow_headers,
)

# Include routers
app.include_router(auth_router, prefix="/api/auth", tags=["Authentication"])
app.include_router(chat_router, prefix="/api", tags=["Chat"])


@app.on_event("startup")
async def startup_event():
    """Application startup"""
    logger.info(f"🚀 Starting {settings.app_name} v{settings.app_version}")
    logger.info(f"📍 Environment: {settings.app_env}")
    logger.info(f"🐛 Debug mode: {settings.debug}")
    logger.info(f"🌐 CORS origins: {settings.cors_origins}")


@app.on_event("shutdown")
async def shutdown_event():
    """Application shutdown"""
    logger.info("Shutting down application")


@app.get("/")
async def root():
    """Root endpoint"""
    return {
        "message": "Welcome to E-Commerce Agentic AI API",
        "version": settings.app_version,
        "docs": "/docs",
        "status": "healthy",
        "endpoints": {
            "auth": "/api/auth",
            "chat": "/api/chat",
            "history": "/api/history"
        }
    }


@app.get("/health")
async def health_check():
    """Health check endpoint"""
    return JSONResponse(
        status_code=200,
        content={
            "status": "healthy",
            "version": settings.app_version,
            "environment": settings.app_env
        }
    )
