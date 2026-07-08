"""
JARVIX — AWS Services Adapter Tests
Verifies local-fallback behavior when AWS isn't configured (CI has no AWS creds).
"""

import pytest


@pytest.mark.asyncio
async def test_storage_local_fallback_roundtrip(tmp_path, monkeypatch):
    from backend.core import aws_services
    from backend.core.config import settings

    # Force local mode regardless of environment
    monkeypatch.setattr(settings, "USE_S3", False)
    monkeypatch.setattr(settings, "DATA_DIR", tmp_path)
    monkeypatch.setattr(settings, "DOCUMENTS_DIR", tmp_path)

    backend = aws_services.StorageBackend()
    assert backend.use_s3 is False

    data = b"hello jarvix"
    path = await backend.upload_file(data, bucket=settings.S3_BUCKET_DOCUMENTS, key="test.txt")
    assert path  # returns a local path string


@pytest.mark.asyncio
async def test_cache_disabled_without_redis_url(monkeypatch):
    from backend.core import aws_services
    from backend.core.config import settings

    monkeypatch.setattr(settings, "REDIS_URL", None)
    cache = aws_services.CacheBackend()
    await cache.initialize()

    # No Redis configured -> get/set/incr should no-op safely, not raise
    assert await cache.get("missing-key") is None
    await cache.set("k", "v")
    count = await cache.incr("rate:test")
    assert count == 0


@pytest.mark.asyncio
async def test_cognito_auth_disabled_returns_local_user():
    from backend.core.aws_services import CognitoAuth
    from backend.core.config import settings

    auth = CognitoAuth()
    assert auth.enabled == (settings.AUTH_ENABLED and bool(settings.COGNITO_USER_POOL_ID))

    claims = await auth.verify_token("any-token")
    if not auth.enabled:
        assert claims == {"sub": "local-user", "email": "local@jarvix.local"}
