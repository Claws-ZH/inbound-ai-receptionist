"""Test the nightly pipeline stages with mocked LLM."""
import datetime
import json
import pytest
import pytest_asyncio
from unittest.mock import AsyncMock, patch

from src.models import Conversation, CustomerProfile, ICPTag
from src.pipeline import stage_digest, stage_profile, stage_icp_tag


@pytest.mark.asyncio
async def test_stage_digest(db_session):
    """Test digest stage summarizes conversations."""
    conv = Conversation(
        external_id="digest-test-001",
        customer_name="Alice",
        customer_email="alice@corp.com",
        messages=[
            {"role": "customer", "content": "Hi, we need a CRM that handles 10k contacts"},
            {"role": "agent", "content": "We support up to 100k contacts on our Pro plan"},
            {"role": "customer", "content": "What\'s the pricing? We\'re a 50-person startup"},
        ],
        created_at=datetime.datetime.utcnow(),
    )
    db_session.add(conv)
    await db_session.commit()

    mock_response = {"summary": "• Customer needs CRM for 10k contacts\n• 50-person startup\n• Asked about Pro plan pricing"}

    with patch("src.pipeline.llm_client") as mock_llm:
        mock_llm.chat = AsyncMock(return_value=mock_response)
        count = await stage_digest(db_session, target_date=datetime.date.today())

    assert count == 1
    await db_session.refresh(conv)
    assert conv.summary is not None
    assert "CRM" in conv.summary


@pytest.mark.asyncio
async def test_stage_profile(db_session):
    """Test profile extraction from summarized conversation."""
    conv = Conversation(
        external_id="profile-test-001",
        customer_name="Bob",
        customer_email="bob@acme.io",
        messages=[{"role": "customer", "content": "test"}],
        summary="• CTO at Acme, 200-person company\n• Needs API access\n• Budget approved, ready to buy",
    )
    db_session.add(conv)
    await db_session.commit()

    mock_response = {
        "name": "Bob",
        "company": "Acme",
        "role": "CTO",
        "company_size": "mid_market",
        "industry": "Technology",
        "pain_points": ["lack of API integrations"],
        "interests": ["API access", "enterprise plan"],
        "budget_signal": "high",
        "urgency": "ready_to_buy",
    }

    with patch("src.pipeline.llm_client") as mock_llm:
        mock_llm.chat = AsyncMock(return_value=mock_response)
        count = await stage_profile(db_session)

    assert count == 1
    await db_session.refresh(conv)
    assert conv.profile_id is not None


@pytest.mark.asyncio
async def test_stage_icp_tag(db_session):
    """Test ICP tagging assigns tags to profiles."""
    profile = CustomerProfile(
        email="carol@enterprise.com",
        name="Carol",
        company="Big Enterprise",
        role="VP Engineering",
        company_size="enterprise",
        budget_signal="high",
        urgency="evaluating",
    )
    db_session.add(profile)
    await db_session.commit()

    mock_response = {
        "tags": [
            {"tag": "enterprise", "confidence": 0.95, "reason": "Enterprise company size"},
            {"tag": "high_intent", "confidence": 0.8, "reason": "High budget signal, VP level"},
        ]
    }

    with patch("src.pipeline.llm_client") as mock_llm:
        mock_llm.chat = AsyncMock(return_value=mock_response)
        count = await stage_icp_tag(db_session)

    assert count == 1
    from sqlalchemy import select
    tags = (await db_session.execute(select(ICPTag).where(ICPTag.profile_id == profile.id))).scalars().all()
    assert len(tags) == 2
    tag_names = {t.tag for t in tags}
    assert "enterprise" in tag_names
    assert "high_intent" in tag_names


@pytest.mark.asyncio
async def test_full_pipeline_integration(db_session):
    """Test full pipeline: digest → profile → ICP tag."""
    conv = Conversation(
        external_id="full-test-001",
        customer_name="Dave",
        customer_email="dave@startup.co",
        messages=[
            {"role": "customer", "content": "We are a 10-person AI startup looking for analytics"},
            {"role": "agent", "content": "Our Starter plan includes basic analytics"},
            {"role": "customer", "content": "What about advanced dashboards? Budget is tight"},
        ],
        created_at=datetime.datetime.utcnow(),
    )
    db_session.add(conv)
    await db_session.commit()

    digest_resp = {"summary": "• 10-person AI startup\n• Needs analytics/dashboards\n• Budget-conscious"}
    profile_resp = {
        "name": "Dave", "company": "Startup Co", "role": "Founder",
        "company_size": "startup", "industry": "AI",
        "pain_points": ["no analytics"], "interests": ["dashboards"],
        "budget_signal": "low", "urgency": "evaluating",
    }
    icp_resp = {"tags": [
        {"tag": "startup", "confidence": 0.9, "reason": "10-person company"},
        {"tag": "price_sensitive", "confidence": 0.85, "reason": "Mentioned tight budget"},
    ]}

    with patch("src.pipeline.llm_client") as mock_llm:
        mock_llm.chat = AsyncMock(side_effect=[digest_resp, profile_resp, icp_resp])

        from src.pipeline import stage_digest, stage_profile, stage_icp_tag
        await stage_digest(db_session, target_date=datetime.date.today())
        await stage_profile(db_session)
        await stage_icp_tag(db_session)

    await db_session.refresh(conv)
    assert conv.summary is not None
    assert conv.profile_id is not None

    from sqlalchemy import select
    profile = (await db_session.execute(select(CustomerProfile))).scalar_one()
    assert profile.company == "Startup Co"

    tags = (await db_session.execute(select(ICPTag))).scalars().all()
    assert len(tags) == 2
