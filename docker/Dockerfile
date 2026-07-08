# ══════════════════════════════════════════════
# JARVIX — Production Docker Image
# Multi-stage build for AWS deployment
# ══════════════════════════════════════════════

# ── Stage 1: Build dependencies ───────────────
FROM python:3.11-slim AS builder

WORKDIR /build

# System deps for compilation
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    gcc \
    g++ \
    libffi-dev \
    libssl-dev \
    curl \
    git \
    && rm -rf /var/lib/apt/lists/*

# Install Python dependencies into a prefix
COPY requirements-aws.txt .
RUN pip install --upgrade pip && \
    pip install --prefix=/install --no-cache-dir -r requirements-aws.txt

# ── Stage 2: Runtime ──────────────────────────
FROM python:3.11-slim AS runtime

WORKDIR /app

# Runtime system deps
RUN apt-get update && apt-get install -y --no-install-recommends \
    # OCR
    tesseract-ocr \
    tesseract-ocr-eng \
    # Audio (for TTS/STT in server mode)
    ffmpeg \
    libsndfile1 \
    # Utilities
    curl \
    wget \
    ca-certificates \
    && rm -rf /var/lib/apt/lists/*

# Copy installed packages from builder
COPY --from=builder /install /usr/local

# Copy application code
COPY . .

# Create runtime directories
RUN mkdir -p \
    data/memory/chroma \
    data/documents \
    data/screenshots \
    data/logs \
    data/models/whisper \
    data/models/piper \
    plugins \
    agents/examples \
    config

# Non-root user for security
RUN groupadd -r jarvix && useradd -r -g jarvix -s /sbin/nologin jarvix && \
    chown -R jarvix:jarvix /app

USER jarvix

# Health check
HEALTHCHECK --interval=30s --timeout=10s --start-period=60s --retries=3 \
    CMD curl -f http://localhost:8765/health || exit 1

EXPOSE 8765

# Environment defaults (overridden by ECS task definition / .env)
ENV HOST=0.0.0.0 \
    PORT=8765 \
    DEBUG=false \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1

CMD ["python", "-m", "uvicorn", "main_aws:app", "--host", "0.0.0.0", "--port", "8765", \
     "--workers", "2", "--loop", "uvloop", "--http", "h11"]
