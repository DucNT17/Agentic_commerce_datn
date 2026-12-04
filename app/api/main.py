"""
Main FastAPI application - ChatSDK Backend
"""
import time
import uuid
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from loguru import logger

from app.config import configure_logging, settings

# Import routers
from app.api.auth import router as auth_router
from app.api.chat import router as chat_router
from app.api.documents import router as documents_router
from app.api.commerce import router as commerce_router


@asynccontextmanager
async def lifespan(_: FastAPI):
    configure_logging(level="DEBUG" if settings.debug else "INFO")
    logger.info("Starting {} v{}", settings.app_name, settings.app_version)
    logger.info("Environment: {}", settings.app_env)
    logger.info("CORS origins: {}", settings.cors_origins)
    yield
    logger.info("Shutting down application")


# Create FastAPI app
app = FastAPI(
    title=settings.app_name,
    version=settings.app_version,
    description="Hệ thống AI Agent thông minh cho thương mại điện tử - ChatSDK Backend",
    docs_url="/docs",
    redoc_url="/redoc",
    lifespan=lifespan,
)

# Configure CORS for ChatSDK frontend
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=settings.cors_allow_credentials,
    allow_methods=settings.cors_allow_methods,
    allow_headers=settings.cors_allow_headers,
)


@app.middleware("http")
async def request_logging(request: Request, call_next):
    """Attach a request id and log latency for every request."""
    request_id = request.headers.get("X-Request-ID") or uuid.uuid4().hex[:12]
    started = time.perf_counter()
    try:
        response = await call_next(request)
    except Exception:
        logger.exception(
            "Unhandled error {} {} [rid={}]",
            request.method,
            request.url.path,
            request_id,
        )
        raise
    elapsed_ms = int((time.perf_counter() - started) * 1000)
    response.headers["X-Request-ID"] = request_id
    logger.info(
        "{} {} -> {} ({} ms) [rid={}]",
        request.method,
        request.url.path,
        response.status_code,
        elapsed_ms,
        request_id,
    )
    return response


# Include routers
app.include_router(auth_router, prefix="/api/auth", tags=["Authentication"])
app.include_router(chat_router, prefix="/api", tags=["Chat"])
app.include_router(documents_router, prefix="/api/documents", tags=["Documents"])
app.include_router(commerce_router, prefix="/api", tags=["Commerce"])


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
            "history": "/api/history",
            "documents": "/api/documents",
            "profile": "/api/profile",
            "watchlist": "/api/watchlist",
        },
    }


@app.get("/health")
async def health_check():
    """Health check endpoint"""
    return JSONResponse(
        status_code=200,
        content={
            "status": "healthy",
            "version": settings.app_version,
            "environment": settings.app_env,
        },
    )
