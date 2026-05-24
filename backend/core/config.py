"""
JARVIX Core Configuration
All system settings with environment variable support
"""

from pydantic_settings import BaseSettings
from pydantic import Field
from pathlib import Path
from typing import Optional, List
import os


BASE_DIR = Path(__file__).parent.parent.parent


class Settings(BaseSettings):
    # App
    APP_NAME: str = "JARVIX"
    VERSION: str = "1.0.0"
    DEBUG: bool = False
    HOST: str = "127.0.0.1"
    PORT: int = 8765

    # Paths
    DATA_DIR: Path = BASE_DIR / "data"
    MEMORY_DIR: Path = BASE_DIR / "data" / "memory"
    DOCUMENTS_DIR: Path = BASE_DIR / "data" / "documents"
    PLUGINS_DIR: Path = BASE_DIR / "plugins"
    AGENTS_DIR: Path = BASE_DIR / "agents"
    MODELS_DIR: Path = BASE_DIR / "data" / "models"
    LOGS_DIR: Path = BASE_DIR / "data" / "logs"

    # Ollama
    OLLAMA_BASE_URL: str = "http://localhost:11434"
    OLLAMA_DEFAULT_MODEL: str = "llama3"
    OLLAMA_TIMEOUT: int = 120
    OLLAMA_GPU_LAYERS: int = -1  # -1 = all layers on GPU

    # AI Parameters
    DEFAULT_TEMPERATURE: float = 0.7
    DEFAULT_TOP_P: float = 0.9
    DEFAULT_TOP_K: int = 40
    DEFAULT_MAX_TOKENS: int = 4096
    DEFAULT_REPEAT_PENALTY: float = 1.1
    DEFAULT_CONTEXT_LENGTH: int = 8192

    # Voice - STT
    WHISPER_MODEL: str = "base"  # tiny, base, small, medium, large
    WHISPER_DEVICE: str = "auto"  # auto, cpu, cuda
    WHISPER_LANGUAGE: str = "en"
    VOICE_SAMPLE_RATE: int = 16000
    VOICE_CHUNK_SIZE: int = 1024
    VAD_AGGRESSIVENESS: int = 2  # 0-3, higher = more aggressive

    # Wake Word
    WAKE_WORD: str = "jarvix"
    WAKE_WORD_SENSITIVITY: float = 0.5
    WAKE_WORD_ENABLED: bool = True

    # Voice - TTS
    TTS_ENGINE: str = "piper"  # piper, coqui, system
    TTS_VOICE: str = "en_US-lessac-medium"
    TTS_SPEED: float = 1.0
    TTS_PITCH: float = 1.0

    # Memory
    MEMORY_DB_PATH: str = str(BASE_DIR / "data" / "jarvix.db")
    CHROMA_PERSIST_DIR: str = str(BASE_DIR / "data" / "memory" / "chroma")
    EMBEDDING_MODEL: str = "all-MiniLM-L6-v2"
    MEMORY_MAX_RESULTS: int = 10
    MEMORY_SIMILARITY_THRESHOLD: float = 0.7

    # Vision
    OCR_ENGINE: str = "tesseract"  # tesseract, easyocr
    SCREENSHOT_DIR: str = str(BASE_DIR / "data" / "screenshots")

    # Security
    SECRET_KEY: str = "CHANGE_THIS_IN_PRODUCTION_jarvix_secret_key"
    ENCRYPT_KEYS: bool = True

    # Optional APIs (not required for offline use)
    OPENAI_API_KEY: Optional[str] = None
    ANTHROPIC_API_KEY: Optional[str] = None
    GOOGLE_API_KEY: Optional[str] = None
    OPENROUTER_API_KEY: Optional[str] = None

    # Automation
    AUTOMATION_ENABLED: bool = True
    SCREENSHOT_ON_ACTION: bool = True
    AUTOMATION_DELAY: float = 0.5

    # Personality
    ASSISTANT_NAME: str = "Jarvix"
    ASSISTANT_PERSONALITY: str = "professional"  # professional, casual, technical
    SYSTEM_PROMPT_OVERRIDE: Optional[str] = None

    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"
        case_sensitive = False

    def ensure_dirs(self):
        """Create all required directories"""
        dirs = [
            self.DATA_DIR,
            self.MEMORY_DIR,
            self.DOCUMENTS_DIR,
            self.PLUGINS_DIR,
            self.AGENTS_DIR,
            self.MODELS_DIR,
            self.LOGS_DIR,
            Path(self.CHROMA_PERSIST_DIR),
            Path(self.SCREENSHOT_DIR),
        ]
        for d in dirs:
            d.mkdir(parents=True, exist_ok=True)


settings = Settings()
settings.ensure_dirs()
