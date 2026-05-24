"""
JARVIX - AI Assistant Backend
Main FastAPI application entry point
"""

import asyncio
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import JSONResponse

from backend.api import (
    chat_router,
    voice_router,
    agents_router,
    automation_router,
    memory_router,
    vision_router,
    documents_router,
    plugins_router,
    models_router,
    settings_router,
    websocket_router,
)
from backend.core.config import settings
from backend.core.database import init_db
from backend.core.ollama_manager import OllamaManager
from backend.memory.memory_store import MemoryStore
from backend.voice.voice_engine import VoiceEngine
from backend.plugins.plugin_manager import PluginManager
from loguru import logger

# Configure logging
logging.basicConfig(level=logging.INFO)
logger.add("data/jarvix.log", rotation="10 MB", retention="7 days", level="DEBUG")


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifecycle manager"""
    logger.info("🚀 JARVIX starting up...")
    
    # Initialize database
    await init_db()
    logger.info("✅ Database initialized")
    
    # Initialize Ollama manager
    app.state.ollama = OllamaManager()
    await app.state.ollama.initialize()
    logger.info("✅ Ollama manager ready")
    
    # Initialize memory store
    app.state.memory = MemoryStore()
    await app.state.memory.initialize()
    logger.info("✅ Memory store ready")
    
    # Initialize voice engine
    app.state.voice = VoiceEngine()
    logger.info("✅ Voice engine ready")
    
    # Initialize plugin manager
    app.state.plugins = PluginManager()
    await app.state.plugins.load_all_plugins()
    logger.info(f"✅ Loaded {len(app.state.plugins.plugins)} plugins")
    
    logger.info("🟢 JARVIX is online and ready")
    
    yield
    
    # Cleanup
    logger.info("🔴 JARVIX shutting down...")
    if hasattr(app.state, 'voice'):
        await app.state.voice.shutdown()
    logger.info("👋 JARVIX offline")


def create_app() -> FastAPI:
    app = FastAPI(
        title="JARVIX API",
        description="Local AI Assistant Backend",
        version="1.0.0",
        lifespan=lifespan,
    )

    # CORS
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # API Routers
    app.include_router(chat_router, prefix="/api/v1/chat", tags=["Chat"])
    app.include_router(voice_router, prefix="/api/v1/voice", tags=["Voice"])
    app.include_router(agents_router, prefix="/api/v1/agents", tags=["Agents"])
    app.include_router(automation_router, prefix="/api/v1/automation", tags=["Automation"])
    app.include_router(memory_router, prefix="/api/v1/memory", tags=["Memory"])
    app.include_router(vision_router, prefix="/api/v1/vision", tags=["Vision"])
    app.include_router(documents_router, prefix="/api/v1/documents", tags=["Documents"])
    app.include_router(plugins_router, prefix="/api/v1/plugins", tags=["Plugins"])
    app.include_router(models_router, prefix="/api/v1/models", tags=["Models"])
    app.include_router(settings_router, prefix="/api/v1/settings", tags=["Settings"])
    app.include_router(websocket_router, prefix="/ws", tags=["WebSocket"])

    # Static files (frontend build)
    try:
        app.mount("/", StaticFiles(directory="frontend/dist", html=True), name="static")
    except Exception:
        pass  # Frontend not built yet

    @app.get("/health")
    async def health_check():
        return {"status": "online", "version": "1.0.0", "name": "JARVIX"}

    return app


app = create_app()


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(
        "main:app",
        host=settings.HOST,
        port=settings.PORT,
        reload=settings.DEBUG,
        log_level="info",
    )
