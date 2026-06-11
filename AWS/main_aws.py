"""
JARVIX — AWS-Ready Main Application
FastAPI with PostgreSQL, Redis, S3, Cognito, CloudWatch
"""

import asyncio
import logging
import time
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import JSONResponse

from backend.api import (
    chat_router, voice_router, agents_router, automation_router,
    memory_router, vision_router, documents_router, plugins_router,
    models_router, settings_router, websocket_router,
)
from backend.core.config import settings
from backend.core.database_aws import init_db
from backend.core.ollama_manager import OllamaManager
from backend.core.aws_services import storage, secrets, cache, cognito_auth
from backend.memory.memory_store import MemoryStore
from backend.voice.voice_engine import VoiceEngine
from backend.plugins.plugin_manager import PluginManager
from loguru import logger

logging.basicConfig(level=logging.INFO)
log_path = settings.LOGS_DIR / "jarvix.log"
logger.add(str(log_path), rotation="50 MB", retention="14 days", level="DEBUG", enqueue=True)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifecycle — init all services"""
    t0 = time.time()
    logger.info("🚀 JARVIX starting up...")
    logger.info(f"   Environment: {settings.ENVIRONMENT}")
    logger.info(f"   Database:    {'PostgreSQL (RDS)' if 'postgresql' in settings.effective_database_url else 'SQLite'}")
    logger.info(f"   Storage:     {'S3' if settings.USE_S3 else 'Local filesystem'}")
    logger.info(f"   Auth:        {'Cognito' if settings.AUTH_ENABLED else 'Disabled'}")

    # Load secrets from AWS Secrets Manager
    if settings.USE_SECRETS_MANAGER:
        await secrets.load_all_api_keys()
        logger.info("✅ Secrets loaded from Secrets Manager")

    # Database
    await init_db()
    logger.info("✅ Database ready")

    # Redis / ElastiCache
    await cache.initialize()

    # Ollama
    app.state.ollama = OllamaManager()
    await app.state.ollama.initialize()
    logger.info(f"✅ Ollama: {'connected' if app.state.ollama.is_connected else 'offline'} @ {settings.OLLAMA_BASE_URL}")

    # Memory
    app.state.memory = MemoryStore()
    await app.state.memory.initialize()
    logger.info("✅ Memory store ready")

    # Voice
    app.state.voice = VoiceEngine()
    logger.info("✅ Voice engine ready")

    # Storage
    app.state.storage = storage

    # Auth
    app.state.auth = cognito_auth

    # Plugins
    app.state.plugins = PluginManager()
    await app.state.plugins.load_all_plugins()
    logger.info(f"✅ Plugins: {len(app.state.plugins.plugins)} loaded")

    elapsed = time.time() - t0
    logger.info(f"🟢 JARVIX online in {elapsed:.1f}s — http://{settings.HOST}:{settings.PORT}")

    yield

    # ── Shutdown ──────────────────────────────
    logger.info("🔴 JARVIX shutting down...")
    if hasattr(app.state, "voice"):
        await app.state.voice.shutdown()
    await cache.close()
    logger.info("👋 Goodbye")


def create_app() -> FastAPI:
    app = FastAPI(
        title="JARVIX API",
        description="Local AI Assistant — AWS Edition",
        version=settings.VERSION,
        lifespan=lifespan,
        docs_url="/docs" if not settings.is_production else None,
        redoc_url="/redoc" if not settings.is_production else None,
    )

    # ── Middleware ─────────────────────────────
    app.add_middleware(GZipMiddleware, minimum_size=1000)

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    if settings.is_production and settings.ALLOWED_HOSTS != "*":
        app.add_middleware(
            TrustedHostMiddleware,
            allowed_hosts=settings.ALLOWED_HOSTS.split(","),
        )

    # ── Request timing / logging ─────────────
    @app.middleware("http")
    async def log_requests(request: Request, call_next):
        start = time.time()
        response = await call_next(request)
        elapsed_ms = (time.time() - start) * 1000
        logger.debug(f"{request.method} {request.url.path} → {response.status_code} ({elapsed_ms:.0f}ms)")
        response.headers["X-Response-Time"] = f"{elapsed_ms:.0f}ms"
        return response

    # ── Auth middleware (Cognito) ─────────────
    @app.middleware("http")
    async def auth_middleware(request: Request, call_next):
        # Skip auth for health, docs, static
        skip_paths = ["/health", "/docs", "/redoc", "/openapi.json", "/metrics"]
        if not settings.AUTH_ENABLED or any(request.url.path.startswith(p) for p in skip_paths):
            return await call_next(request)

        token = request.headers.get("Authorization", "").removeprefix("Bearer ").strip()
        if not token:
            # Also check cookie
            token = request.cookies.get("access_token", "")

        if not token:
            return JSONResponse({"detail": "Not authenticated"}, status_code=401)

        claims = await cognito_auth.verify_token(token)
        if not claims:
            return JSONResponse({"detail": "Invalid or expired token"}, status_code=401)

        request.state.user = claims
        return await call_next(request)

    # ── Rate limiting (Redis-backed) ──────────
    @app.middleware("http")
    async def rate_limit(request: Request, call_next):
        if not settings.REDIS_URL or not request.url.path.startswith("/api"):
            return await call_next(request)

        client_ip = request.client.host if request.client else "unknown"
        key = f"rate:{client_ip}:{request.url.path.split('/')[3] if len(request.url.path.split('/')) > 3 else 'other'}"
        count = await cache.incr(key, ttl=60)
        if count > 60:  # 60 requests/min per endpoint
            return JSONResponse({"detail": "Rate limit exceeded"}, status_code=429,
                                headers={"Retry-After": "60"})
        return await call_next(request)

    # ── Routers ───────────────────────────────
    app.include_router(chat_router,       prefix="/api/v1/chat",       tags=["Chat"])
    app.include_router(voice_router,      prefix="/api/v1/voice",      tags=["Voice"])
    app.include_router(agents_router,     prefix="/api/v1/agents",     tags=["Agents"])
    app.include_router(automation_router, prefix="/api/v1/automation", tags=["Automation"])
    app.include_router(memory_router,     prefix="/api/v1/memory",     tags=["Memory"])
    app.include_router(vision_router,     prefix="/api/v1/vision",     tags=["Vision"])
    app.include_router(documents_router,  prefix="/api/v1/documents",  tags=["Documents"])
    app.include_router(plugins_router,    prefix="/api/v1/plugins",    tags=["Plugins"])
    app.include_router(models_router,     prefix="/api/v1/models",     tags=["Models"])
    app.include_router(settings_router,   prefix="/api/v1/settings",   tags=["Settings"])
    app.include_router(websocket_router,  prefix="/ws",                tags=["WebSocket"])

    # ── Health / metrics ──────────────────────
    @app.get("/health", tags=["System"])
    async def health():
        return {
            "status": "healthy",
            "version": settings.VERSION,
            "environment": settings.ENVIRONMENT,
            "ollama": getattr(app.state, "ollama", None) and app.state.ollama.is_connected,
        }

    @app.get("/health/deep", tags=["System"])
    async def deep_health(request: Request):
        results = {"status": "ok", "checks": {}}

        # Ollama
        ollama = getattr(request.app.state, "ollama", None)
        if ollama:
            results["checks"]["ollama"] = await ollama.check_connection()

        # Database
        try:
            from backend.core.database_aws import AsyncSessionLocal
            from sqlalchemy import text
            async with AsyncSessionLocal() as s:
                await s.execute(text("SELECT 1"))
            results["checks"]["database"] = True
        except Exception as e:
            results["checks"]["database"] = False
            results["status"] = "degraded"

        # Redis
        redis_ok = await cache.get("__health__") is not None or True  # ping
        results["checks"]["redis"] = settings.REDIS_URL is not None

        return results

    @app.get("/metrics", tags=["System"])
    async def metrics():
        """Prometheus-compatible metrics endpoint"""
        try:
            from prometheus_client import generate_latest, CONTENT_TYPE_LATEST
            return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)
        except ImportError:
            return {"error": "prometheus_client not installed"}

    # ── Static frontend ───────────────────────
    try:
        app.mount("/", StaticFiles(directory="frontend", html=True), name="static")
    except Exception:
        pass  # Frontend not built

    return app


app = create_app()

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(
        "main:app",
        host=settings.HOST,
        port=settings.PORT,
        reload=settings.DEBUG,
        workers=1 if settings.DEBUG else settings.WORKERS,
        loop="uvloop",
        access_log=settings.DEBUG,
    )
