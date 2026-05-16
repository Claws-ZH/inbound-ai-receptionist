"""Test database models."""
import datetime
import pytest
import pytest_asyncio
from sqlalchemy import select

from src.models import Conversation, CustomerProfile, ICPTag


@pytest.mark.asyncio
async def test_create_conversation(db_session):
    conv = Conversation(
        external_id="test-001",
        customer_name="Alice",
        customer_email="alice@example.com",
        channel="web_chat",
        messages=[
            {"role": "customer", "content": "Hi, I need help with pricing"},
            {"role": "agent", "content": "Sure! What plan are you interested in?"},
        ],
    )
    db_session.add(conv)
    await db_session.commit()

    result = await db_session.execute(select(Conversation))
    saved = result.scalar_one()
    assert saved.external_id == "test-001"
    assert saved.customer_name == "Alice"
    assert len(saved.messages) == 2


@pytest.mark.asyncio
async def test_create_profile_with_tags(db_session):
    profile = CustomerProfile(
        email="bob@acme.com",
        name="Bob",
        company="Acme Corp",
        role="CTO",
        company_size="mid_market",
        industry="SaaS",
        pain_points=["slow onboarding", "no analytics"],
        interests=["enterprise plan", "API access"],
        budget_signal="high",
        urgency="evaluating",
    )
    db_session.add(profile)
    await db_session.flush()

    tag = ICPTag(
        profile_id=profile.id,
        tag="high_intent",
        confidence=0.85,
        reason="Asked about enterprise pricing, CTO-level decision maker",
    )
    db_session.add(tag)
    await db_session.commit()

    result = await db_session.execute(select(CustomerProfile))
    saved = result.scalar_one()
    assert saved.company == "Acme Corp"
    assert "slow onboarding" in saved.pain_points

    tags_result = await db_session.execute(select(ICPTag).where(ICPTag.profile_id == saved.id))
    tags = tags_result.scalars().all()
    assert len(tags) == 1
    assert tags[0].tag == "high_intent"
    assert tags[0].confidence == 0.85


@pytest.mark.asyncio
async def test_conversation_profile_relationship(db_session):
    profile = CustomerProfile(email="carol@startup.io", name="Carol")
    db_session.add(profile)
    await db_session.flush()

    conv = Conversation(
        external_id="test-002",
        customer_email="carol@startup.io",
        messages=[{"role": "customer", "content": "Tell me about integrations"}],
        profile_id=profile.id,
    )
    db_session.add(conv)
    await db_session.commit()

    result = await db_session.execute(select(Conversation).where(Conversation.external_id == "test-002"))
    saved = result.scalar_one()
    assert saved.profile_id == profile.id
