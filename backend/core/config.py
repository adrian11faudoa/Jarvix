"""
JARVIX Core Configuration — AWS Edition
Supports local dev (SQLite/MinIO) and AWS (RDS/S3/ElastiCache/Cognito)
"""

from pydantic_settings import BaseSettings
from pathlib import Path
from typing import Optional
import os


BASE_DIR = Path(__file__).parent.parent.parent
ENVIRONMENT = os.getenv("ENVIRONMENT", "development")
IS_AWS = os.getenv("AWS_EXECUTION_ENV") is not None or os.getenv("ECS_CONTAINER_METADATA_URI") is not None


class Settings(BaseSettings):
    # ── App ──────────────────────────────────────
    APP_NAME: str = "JARVIX"
    VERSION: str = "1.0.0"
    DEBUG: bool = False
    HOST: str = "0.0.0.0"
    PORT: int = 8765
    ENVIRONMENT: str = "development"
    WORKERS: int = 2

    # ── Paths ─────────────────────────────────────
    DATA_DIR: Path = BASE_DIR / "data"
    MEMORY_DIR: Path = BASE_DIR / "data" / "memory"
    DOCUMENTS_DIR: Path = BASE_DIR / "data" / "documents"
    PLUGINS_DIR: Path = BASE_DIR / "plugins"
    AGENTS_DIR: Path = BASE_DIR / "agents"
    MODELS_DIR: Path = BASE_DIR / "data" / "models"
    LOGS_DIR: Path = BASE_DIR / "data" / "logs"

    # ── Database ─────────────────────────────────
    DATABASE_URL: Optional[str] = None
    MEMORY_DB_PATH: str = str(BASE_DIR / "data" / "jarvix.db")

    @property
    def effective_database_url(self) -> str:
        if self.DATABASE_URL:
            return self.DATABASE_URL
        return f"sqlite+aiosqlite:///{self.MEMORY_DB_PATH}"

    # ── AWS ──────────────────────────────────────
    AWS_REGION: str = "us-east-1"
    AWS_ACCESS_KEY_ID: Optional[str] = None
    AWS_SECRET_ACCESS_KEY: Optional[str] = None
    S3_ENDPOINT_URL: Optional[str] = None
    S3_BUCKET_DOCUMENTS: str = "jarvix-documents"
    S3_BUCKET_SCREENSHOTS: str = "jarvix-screenshots"
    S3_BUCKET_MODELS: str = "jarvix-models"
    USE_S3: bool = False
    CLOUDFRONT_DOMAIN: Optional[str] = None
    REDIS_URL: Optional[str] = None
    COGNITO_USER_POOL_ID: Optional[str] = None
    COGNITO_CLIENT_ID: Optional[str] = None
    COGNITO_REGION: str = "us-east-1"
    AUTH_ENABLED: bool = False
    USE_SECRETS_MANAGER: bool = False
    SECRETS_MANAGER_PREFIX: str = "jarvix"

    # ── ChromaDB ─────────────────────────────────
    CHROMA_HOST: Optional[str] = None
    CHROMA_PORT: int = 8000
    CHROMA_PERSIST_DIR: str = str(BASE_DIR / "data" / "memory" / "chroma")
    CHROMA_AUTH_TOKEN: Optional[str] = None

    # ── Ollama ───────────────────────────────────
    OLLAMA_BASE_URL: str = "http://localhost:11434"
    OLLAMA_DEFAULT_MODEL: str = "llama3"
    OLLAMA_TIMEOUT: int = 120
    OLLAMA_GPU_LAYERS: int = -1

    # ── AI Parameters ────────────────────────────
    DEFAULT_TEMPERATURE: float = 0.7
    DEFAULT_TOP_P: float = 0.9
    DEFAULT_TOP_K: int = 40
    DEFAULT_MAX_TOKENS: int = 4096
    DEFAULT_REPEAT_PENALTY: float = 1.1
    DEFAULT_CONTEXT_LENGTH: int = 8192

    # ── Voice ─────────────────────────────────────
    WHISPER_MODEL: str = "base"
    WHISPER_DEVICE: str = "auto"
    WHISPER_LANGUAGE: str = "en"
    VOICE_SAMPLE_RATE: int = 16000
    VOICE_CHUNK_SIZE: int = 1024
    VAD_AGGRESSIVENESS: int = 2
    WAKE_WORD: str = "jarvix"
    WAKE_WORD_SENSITIVITY: float = 0.5
    WAKE_WORD_ENABLED: bool = True
    TTS_ENGINE: str = "piper"
    TTS_VOICE: str = "en_US-lessac-medium"
    TTS_SPEED: float = 1.0
    TTS_PITCH: float = 1.0

    # ── Memory ────────────────────────────────────
    EMBEDDING_MODEL: str = "all-MiniLM-L6-v2"
    MEMORY_MAX_RESULTS: int = 10
    MEMORY_SIMILARITY_THRESHOLD: float = 0.7

    # ── Vision / OCR ─────────────────────────────
    OCR_ENGINE: str = "tesseract"
    SCREENSHOT_DIR: str = str(BASE_DIR / "data" / "screenshots")

    # ── Security ──────────────────────────────────
    SECRET_KEY: str = "CHANGE_IN_PRODUCTION"
    ENCRYPT_KEYS: bool = True
    CORS_ORIGINS: str = "*"
    ALLOWED_HOSTS: str = "*"

    # ── Optional External APIs ───────────────────
    OPENAI_API_KEY: Optional[str] = None
    ANTHROPIC_API_KEY: Optional[str] = None
    GOOGLE_API_KEY: Optional[str] = None
    OPENROUTER_API_KEY: Optional[str] = None

    # ── Automation ────────────────────────────────
    AUTOMATION_ENABLED: bool = True
    SCREENSHOT_ON_ACTION: bool = True
    AUTOMATION_DELAY: float = 0.5

    # ── Assistant ─────────────────────────────────
    ASSISTANT_NAME: str = "Jarvix"
    ASSISTANT_PERSONALITY: str = "professional"
    SYSTEM_PROMPT_OVERRIDE: Optional[str] = None

    # ── Monitoring ───────────────────────────────
    ENABLE_METRICS: bool = True
    SENTRY_DSN: Optional[str] = None

    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"
        case_sensitive = False

    def ensure_dirs(self):
        dirs = [self.DATA_DIR, self.MEMORY_DIR, self.LOGS_DIR,
                Path(self.SCREENSHOT_DIR), Path(self.CHROMA_PERSIST_DIR)]
        if not self.USE_S3:
            dirs += [self.DOCUMENTS_DIR, self.MODELS_DIR]
        for d in dirs:
            d.mkdir(parents=True, exist_ok=True)

    @property
    def cors_origins_list(self):
        if self.CORS_ORIGINS == "*":
            return ["*"]
        return [o.strip() for o in self.CORS_ORIGINS.split(",") if o.strip()]

    @property
    def is_production(self) -> bool:
        return self.ENVIRONMENT == "production"


settings = Settings()
settings.ensure_dirs()
