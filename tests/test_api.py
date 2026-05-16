"""Test API endpoints."""
import pytest
from httpx import AsyncClient, ASGITransport

from src.api import app
from src.database import init_db


@pytest.mark.asyncio
async def test_health():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        resp = await client.get("/health")
    assert resp.status_code == 200
    assert resp.json()["status"] == "ok"


@pytest.mark.asyncio
async def test_ingest_conversation():
    await init_db()
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        resp = await client.post("/api/conversations", json={
            "customer_name": "Test User",
            "customer_email": "test@example.com",
            "channel": "web_chat",
            "messages": [
                {"role": "customer", "content": "I want to learn about your product"},
                {"role": "agent", "content": "Happy to help! What brings you here?"},
            ],
        })
    assert resp.status_code == 201
    data = resp.json()
    assert data["customer_name"] == "Test User"
    assert data["external_id"]  # auto-generated UUID


@pytest.mark.asyncio
async def test_list_conversations():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        resp = await client.get("/api/conversations")
    assert resp.status_code == 200
    assert isinstance(resp.json(), list)
