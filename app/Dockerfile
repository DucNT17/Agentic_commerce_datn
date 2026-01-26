# Dockerfile for FastAPI Backend (Optimized with uv)
# Multi-stage build using uv package manager

FROM python:3.11-slim

# Install uv from official image
COPY --from=ghcr.io/astral-sh/uv:latest /uv /uvx /bin/

# Set working directory
WORKDIR /code

# Install runtime dependencies
RUN apt-get update && apt-get install -y --no-install-recommends \
    libpq5 \
    curl \
    && rm -rf /var/lib/apt/lists/*

# Enable bytecode compilation for faster startup
ENV UV_COMPILE_BYTECODE=1

# Disable dev dependencies
ENV UV_NO_DEV=1

# Use copy mode for link (required in Docker)
ENV UV_LINK_MODE=copy

# Set PYTHONPATH for module resolution
ENV PYTHONPATH=/code

# Install dependencies first (for better layer caching)
# Only copy lockfile and pyproject.toml initially
RUN --mount=type=cache,target=/root/.cache/uv \
    --mount=type=bind,source=uv.lock,target=uv.lock \
    --mount=type=bind,source=pyproject.toml,target=pyproject.toml \
    uv sync --locked --no-install-project

# Copy application code
COPY . ./app

# Sync the project (install the project itself)
RUN --mount=type=cache,target=/root/.cache/uv \
    cd /code/app && uv sync --locked

# Expose port
EXPOSE 8000

# Health check
HEALTHCHECK --interval=30s --timeout=10s --start-period=5s --retries=3 \
    CMD curl -f http://localhost:8000/health || exit 1

# Run the application using uv
CMD ["uv", "run", "--directory", "/code/app", "uvicorn", "app.api.main:app", "--host", "0.0.0.0", "--port", "8000"]
