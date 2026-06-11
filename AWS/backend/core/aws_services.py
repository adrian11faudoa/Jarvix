"""
JARVIX AWS Services Adapter
Abstracts S3, Secrets Manager, ElastiCache, Cognito
Falls back to local equivalents when AWS not configured
"""

import asyncio
import io
import json
import os
from pathlib import Path
from typing import Optional, BinaryIO, Dict, Any
from loguru import logger

from backend.core.config import settings


# ─────────────────────────────────────────────
# S3 Storage (documents, screenshots, models)
# ─────────────────────────────────────────────

class StorageBackend:
    """Unified storage: S3 in AWS, local filesystem in dev"""

    def __init__(self):
        self.use_s3 = settings.USE_S3
        self._s3_client = None
        if self.use_s3:
            self._init_s3()

    def _init_s3(self):
        try:
            import boto3
            kwargs = {"region_name": settings.AWS_REGION}
            if settings.S3_ENDPOINT_URL:
                kwargs["endpoint_url"] = settings.S3_ENDPOINT_URL
            if settings.AWS_ACCESS_KEY_ID:
                kwargs["aws_access_key_id"] = settings.AWS_ACCESS_KEY_ID
                kwargs["aws_secret_access_key"] = settings.AWS_SECRET_ACCESS_KEY
            self._s3_client = boto3.client("s3", **kwargs)
            logger.info(f"✅ S3 storage initialized (endpoint={settings.S3_ENDPOINT_URL or 'AWS'})")
        except Exception as e:
            logger.error(f"S3 init failed: {e}")
            self.use_s3 = False

    async def upload_file(
        self,
        data: bytes,
        bucket: str,
        key: str,
        content_type: str = "application/octet-stream",
    ) -> str:
        """Upload bytes → S3 or local. Returns URL/path."""
        if self.use_s3 and self._s3_client:
            loop = asyncio.get_event_loop()
            await loop.run_in_executor(
                None,
                lambda: self._s3_client.put_object(
                    Bucket=bucket,
                    Key=key,
                    Body=data,
                    ContentType=content_type,
                )
            )
            if settings.CLOUDFRONT_DOMAIN:
                return f"https://{settings.CLOUDFRONT_DOMAIN}/{key}"
            endpoint = settings.S3_ENDPOINT_URL or f"https://s3.{settings.AWS_REGION}.amazonaws.com"
            return f"{endpoint}/{bucket}/{key}"
        else:
            # Local fallback: map bucket → data dir
            bucket_dirs = {
                settings.S3_BUCKET_DOCUMENTS: settings.DOCUMENTS_DIR,
                settings.S3_BUCKET_SCREENSHOTS: settings.SCREENSHOT_DIR,
                settings.S3_BUCKET_MODELS: settings.MODELS_DIR,
            }
            local_dir = Path(bucket_dirs.get(bucket, settings.DATA_DIR))
            local_dir.mkdir(parents=True, exist_ok=True)
            filepath = local_dir / Path(key).name
            filepath.write_bytes(data)
            return str(filepath)

    async def download_file(self, bucket: str, key: str) -> Optional[bytes]:
        """Download bytes from S3 or local."""
        if self.use_s3 and self._s3_client:
            try:
                loop = asyncio.get_event_loop()
                resp = await loop.run_in_executor(
                    None,
                    lambda: self._s3_client.get_object(Bucket=bucket, Key=key)
                )
                return resp["Body"].read()
            except Exception as e:
                logger.error(f"S3 download error ({bucket}/{key}): {e}")
                return None
        else:
            # Local fallback
            local_path = Path(settings.DATA_DIR) / key
            if local_path.exists():
                return local_path.read_bytes()
            return None

    async def list_files(self, bucket: str, prefix: str = "") -> list:
        if self.use_s3 and self._s3_client:
            try:
                loop = asyncio.get_event_loop()
                resp = await loop.run_in_executor(
                    None,
                    lambda: self._s3_client.list_objects_v2(Bucket=bucket, Prefix=prefix)
                )
                return [obj["Key"] for obj in resp.get("Contents", [])]
            except Exception as e:
                logger.error(f"S3 list error: {e}")
                return []
        return []

    async def delete_file(self, bucket: str, key: str) -> bool:
        if self.use_s3 and self._s3_client:
            try:
                loop = asyncio.get_event_loop()
                await loop.run_in_executor(
                    None,
                    lambda: self._s3_client.delete_object(Bucket=bucket, Key=key)
                )
                return True
            except Exception:
                return False
        return False

    def get_presigned_url(self, bucket: str, key: str, expires: int = 3600) -> Optional[str]:
        """Generate a pre-signed URL for direct browser access"""
        if self.use_s3 and self._s3_client:
            try:
                return self._s3_client.generate_presigned_url(
                    "get_object",
                    Params={"Bucket": bucket, "Key": key},
                    ExpiresIn=expires,
                )
            except Exception:
                return None
        return None


# ─────────────────────────────────────────────
# AWS Secrets Manager
# ─────────────────────────────────────────────

class SecretsManager:
    """Load secrets from AWS Secrets Manager or environment"""

    def __init__(self):
        self._client = None
        self._cache: Dict[str, str] = {}
        if settings.USE_SECRETS_MANAGER:
            self._init_client()

    def _init_client(self):
        try:
            import boto3
            self._client = boto3.client("secretsmanager", region_name=settings.AWS_REGION)
            logger.info("✅ AWS Secrets Manager initialized")
        except Exception as e:
            logger.warning(f"Secrets Manager unavailable: {e}")

    async def get_secret(self, key: str) -> Optional[str]:
        """Get a secret value. Checks cache → Secrets Manager → env var."""
        if key in self._cache:
            return self._cache[key]

        if self._client:
            secret_id = f"{settings.SECRETS_MANAGER_PREFIX}/{key}"
            try:
                loop = asyncio.get_event_loop()
                resp = await loop.run_in_executor(
                    None,
                    lambda: self._client.get_secret_value(SecretId=secret_id)
                )
                value = resp.get("SecretString") or resp.get("SecretBinary", b"").decode()
                self._cache[key] = value
                return value
            except Exception as e:
                logger.debug(f"Secret '{key}' not in Secrets Manager: {e}")

        # Fallback to environment variable
        return os.getenv(key.upper().replace("-", "_"))

    async def load_all_api_keys(self):
        """Load all optional API keys from Secrets Manager into settings"""
        key_map = {
            "openai-api-key": "OPENAI_API_KEY",
            "anthropic-api-key": "ANTHROPIC_API_KEY",
            "google-api-key": "GOOGLE_API_KEY",
        }
        for secret_name, env_name in key_map.items():
            value = await self.get_secret(secret_name)
            if value:
                os.environ[env_name] = value
                logger.debug(f"Loaded {env_name} from Secrets Manager")


# ─────────────────────────────────────────────
# Redis Cache (ElastiCache in AWS)
# ─────────────────────────────────────────────

class CacheBackend:
    """Redis cache for sessions, rate limiting, model responses"""

    def __init__(self):
        self._redis = None
        self.enabled = bool(settings.REDIS_URL)

    async def initialize(self):
        if not settings.REDIS_URL:
            logger.info("Redis not configured — caching disabled")
            return
        try:
            import aioredis
            self._redis = await aioredis.from_url(
                settings.REDIS_URL,
                encoding="utf-8",
                decode_responses=True,
                max_connections=20,
            )
            await self._redis.ping()
            logger.info("✅ Redis cache connected")
        except Exception as e:
            logger.warning(f"Redis unavailable: {e}. Caching disabled.")
            self._redis = None

    async def get(self, key: str) -> Optional[str]:
        if self._redis:
            try:
                return await self._redis.get(key)
            except Exception:
                return None
        return None

    async def set(self, key: str, value: str, ttl: int = 3600):
        if self._redis:
            try:
                await self._redis.setex(key, ttl, value)
            except Exception:
                pass

    async def delete(self, key: str):
        if self._redis:
            try:
                await self._redis.delete(key)
            except Exception:
                pass

    async def incr(self, key: str, ttl: int = 60) -> int:
        """Atomic increment — used for rate limiting"""
        if self._redis:
            try:
                pipe = self._redis.pipeline()
                pipe.incr(key)
                pipe.expire(key, ttl)
                results = await pipe.execute()
                return results[0]
            except Exception:
                pass
        return 0

    async def close(self):
        if self._redis:
            await self._redis.aclose()


# ─────────────────────────────────────────────
# Cognito Auth Middleware
# ─────────────────────────────────────────────

class CognitoAuth:
    """Verify Cognito JWT tokens"""

    def __init__(self):
        self.enabled = settings.AUTH_ENABLED and bool(settings.COGNITO_USER_POOL_ID)
        self._jwks = None

    async def verify_token(self, token: str) -> Optional[Dict]:
        """Verify a Cognito JWT and return claims, or None if invalid"""
        if not self.enabled:
            return {"sub": "local-user", "email": "local@jarvix.local"}

        try:
            import cognitojwt
            loop = asyncio.get_event_loop()
            claims = await loop.run_in_executor(
                None,
                lambda: cognitojwt.decode(
                    token,
                    settings.COGNITO_REGION,
                    settings.COGNITO_USER_POOL_ID,
                    app_client_id=settings.COGNITO_CLIENT_ID,
                )
            )
            return claims
        except Exception as e:
            logger.debug(f"Token verification failed: {e}")
            return None


# ─────────────────────────────────────────────
# Singleton instances
# ─────────────────────────────────────────────

storage = StorageBackend()
secrets = SecretsManager()
cache = CacheBackend()
cognito_auth = CognitoAuth()
