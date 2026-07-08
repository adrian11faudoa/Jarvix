"""
JARVIX — Pytest fixtures
Shared test configuration: test DB, test client, env overrides
"""

import os
import asyncio
import pytest
import pytest_asyncio

# Force a clean, isolated test environment before any app modules import settings
os.environ.setdefault("ENVIRONMENT", "test")
os.environ.setdefault("DATABASE_URL", "sqlite+aiosqlite:///./test_jarvix.db")
os.environ.setdefault("USE_S3", "false")
os.environ.setdefault("AUTH_ENABLED", "false")
os.environ.setdefault("USE_SECRETS_MANAGER", "false")
os.environ.setdefault("REDIS_URL", "")
os.environ.setdefault("SECRET_KEY", "test-secret-key")
os.environ.setdefault("OLLAMA_BASE_URL", "http://localhost:11434")


@pytest.fixture(scope="session")
def event_loop():
    """Single event loop for the whole test session (required for async fixtures)."""
    loop = asyncio.new_event_loop()
    yield loop
    loop.close()


@pytest_asyncio.fixture
async def db_session():
    """Fresh database session per test, tables created and dropped around it."""
    from backend.core.database import Base, engine, AsyncSessionLocal

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    async with AsyncSessionLocal() as session:
        yield session

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)


@pytest_asyncio.fixture
async def test_app():
    """FastAPI app instance for testing, with lifespan startup skipped."""
    from main_aws import create_app
    app = create_app()
    yield app


@pytest_asyncio.fixture
async def client(test_app):
    """Async HTTP client bound to the test app (no real network)."""
    from httpx import AsyncClient, ASGITransport

    transport = ASGITransport(app=test_app)
    async with AsyncClient(transport=transport, base_url="http://testserver") as ac:
        yield ac


@pytest.fixture(autouse=True, scope="session")
def cleanup_test_db():
    """Remove the SQLite test DB file after the whole session finishes."""
    yield
    for f in ("test_jarvix.db", "test.db"):
        if os.path.exists(f):
            os.remove(f)
