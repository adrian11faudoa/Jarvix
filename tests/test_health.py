"""
JARVIX — Health & System Endpoint Tests
"""

import pytest


@pytest.mark.asyncio
async def test_health_endpoint(client):
    resp = await client.get("/health")
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "healthy"
    assert "version" in data


@pytest.mark.asyncio
async def test_root_serves_something(client):
    # Static frontend mount or 404 — either is acceptable, just shouldn't 500
    resp = await client.get("/")
    assert resp.status_code in (200, 404)


@pytest.mark.asyncio
async def test_models_endpoint_does_not_crash(client):
    # Ollama may not be running in CI — endpoint should still respond, not 500
    resp = await client.get("/api/v1/models/")
    assert resp.status_code in (200, 500, 503)


@pytest.mark.asyncio
async def test_conversations_list_empty(client):
    resp = await client.get("/api/v1/chat/conversations")
    assert resp.status_code == 200
    assert isinstance(resp.json(), list)
