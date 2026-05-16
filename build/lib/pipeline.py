"""Nightly cron pipeline: digest → profile extract → ICP tag update.

Three stages run sequentially:
1. DIGEST: Summarize each unprocessed conversation
2. PROFILE: Extract customer profile fields from summaries
3. ICP TAG: Assign/update ICP tags based on profiles
"""
import datetime
import json
import logging
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.database import async_session, init_db
from src.models import Conversation, CustomerProfile, ICPTag
from src.llm import llm_client

logger = logging.getLogger(__name__)

# ── Prompts ──────────────────────────────────────────────

DIGEST_SYSTEM = """You are a conversation analyst for a B2B SaaS company.
Summarize the following customer conversation in 3-5 bullet points.
Focus on: what the customer asked about, their pain points, buying signals, and next steps.
Return JSON: {"summary": "bullet point summary"}"""

PROFILE_SYSTEM = """You are a customer intelligence analyst.
Given a conversation summary (and optionally prior profile data), extract/update the customer profile.
Return JSON:
{
  "name": "string or null",
  "company": "string or null",
  "role": "string or null",
  "company_size": "startup|smb|mid_market|enterprise|null",
  "industry": "string or null",
  "pain_points": ["list of pain points"],
  "interests": ["list of product interests"],
  "budget_signal": "low|medium|high|null",
  "urgency": "browsing|evaluating|ready_to_buy|null"
}"""

ICP_TAG_SYSTEM = """You are an ICP (Ideal Customer Profile) scoring engine.
Given a customer profile, assign ICP tags with confidence scores.
Available tags: high_intent, low_intent, enterprise, mid_market, smb, startup,
product_led, sales_led, technical_buyer, business_buyer, champion, blocker,
price_sensitive, feature_driven, integration_focused, quick_win, long_cycle.

Return JSON:
{"tags": [{"tag": "string", "confidence": 0.0-1.0, "reason": "why"}]}"""


# ── Stage 1: Digest ──────────────────────────────────────

async def stage_digest(session: AsyncSession, target_date: datetime.date | None = None) -> int:
    """Summarize conversations that don't have a summary yet."""
    if target_date is None:
        target_date = datetime.date.today() - datetime.timedelta(days=1)

    start = datetime.datetime.combine(target_date, datetime.time.min)
    end = datetime.datetime.combine(target_date, datetime.time.max)

    stmt = (
        select(Conversation)
        .where(Conversation.summary.is_(None))
        .where(Conversation.created_at >= start)
        .where(Conversation.created_at <= end)
    )
    result = await session.execute(stmt)
    convos = result.scalars().all()

    count = 0
    for conv in convos:
        messages_text = json.dumps(conv.messages, ensure_ascii=False)
        try:
            resp = await llm_client.chat(
                messages=[
                    {"role": "system", "content": DIGEST_SYSTEM},
                    {"role": "user", "content": f"Conversation (channel={conv.channel}):\n{messages_text}"},
                ],
                response_format={"type": "json_object"},
            )
            conv.summary = resp.get("summary", resp.get("raw", ""))
            count += 1
        except Exception as e:
            logger.error(f"Digest failed for conversation {conv.id}: {e}")

    await session.commit()
    logger.info(f"Stage DIGEST: processed {count}/{len(convos)} conversations for {target_date}")
    return count


# ── Stage 2: Profile Extract ────────────────────────────

async def stage_profile(session: AsyncSession) -> int:
    """Extract/update customer profiles from summarized conversations without a profile."""
    stmt = (
        select(Conversation)
        .where(Conversation.summary.isnot(None))
        .where(Conversation.profile_id.is_(None))
    )
    result = await session.execute(stmt)
    convos = result.scalars().all()

    count = 0
    for conv in convos:
        # Check if profile already exists for this email
        existing_profile = None
        if conv.customer_email:
            p_result = await session.execute(
                select(CustomerProfile).where(CustomerProfile.email == conv.customer_email)
            )
            existing_profile = p_result.scalar_one_or_none()

        prior_context = ""
        if existing_profile:
            prior_context = f"\nPrior profile: {json.dumps({'name': existing_profile.name, 'company': existing_profile.company, 'role': existing_profile.role, 'pain_points': existing_profile.pain_points}, ensure_ascii=False)}"

        try:
            resp = await llm_client.chat(
                messages=[
                    {"role": "system", "content": PROFILE_SYSTEM},
                    {"role": "user", "content": f"Summary: {conv.summary}\nCustomer: {conv.customer_name or 'unknown'} ({conv.customer_email or 'no email'}){prior_context}"},
                ],
                response_format={"type": "json_object"},
            )

            if existing_profile:
                profile = existing_profile
            else:
                profile = CustomerProfile(email=conv.customer_email)
                session.add(profile)

            # Update fields from LLM response
            for field in ["name", "company", "role", "company_size", "industry", "budget_signal", "urgency"]:
                val = resp.get(field)
                if val:
                    setattr(profile, field, val)
            for list_field in ["pain_points", "interests"]:
                new_items = resp.get(list_field, [])
                existing = getattr(profile, list_field) or []
                merged = list(set(existing + new_items))
                setattr(profile, list_field, merged)

            profile.raw_extraction = resp
            await session.flush()

            conv.profile_id = profile.id
            count += 1
        except Exception as e:
            logger.error(f"Profile extraction failed for conversation {conv.id}: {e}")

    await session.commit()
    logger.info(f"Stage PROFILE: extracted {count}/{len(convos)} profiles")
    return count


# ── Stage 3: ICP Tag ─────────────────────────────────────

async def stage_icp_tag(session: AsyncSession) -> int:
    """Assign ICP tags to profiles that were recently updated."""
    # Find profiles with no tags or updated after last tag
    stmt = select(CustomerProfile)
    result = await session.execute(stmt)
    profiles = result.scalars().all()

    count = 0
    for profile in profiles:
        profile_data = {
            "name": profile.name,
            "company": profile.company,
            "role": profile.role,
            "company_size": profile.company_size,
            "industry": profile.industry,
            "pain_points": profile.pain_points,
            "interests": profile.interests,
            "budget_signal": profile.budget_signal,
            "urgency": profile.urgency,
        }
        try:
            resp = await llm_client.chat(
                messages=[
                    {"role": "system", "content": ICP_TAG_SYSTEM},
                    {"role": "user", "content": json.dumps(profile_data, ensure_ascii=False)},
                ],
                response_format={"type": "json_object"},
            )

            # Clear old tags and set new ones
            await session.execute(
                ICPTag.__table__.delete().where(ICPTag.profile_id == profile.id)
            )

            for tag_data in resp.get("tags", []):
                tag = ICPTag(
                    profile_id=profile.id,
                    tag=tag_data["tag"],
                    confidence=tag_data.get("confidence", 0.5),
                    reason=tag_data.get("reason", ""),
                )
                session.add(tag)
            count += 1
        except Exception as e:
            logger.error(f"ICP tagging failed for profile {profile.id}: {e}")

    await session.commit()
    logger.info(f"Stage ICP TAG: tagged {count}/{len(profiles)} profiles")
    return count


# ── Main pipeline entry point ────────────────────────────

async def run_nightly_pipeline(target_date: datetime.date | None = None) -> dict:
    """Run the full 3-stage nightly pipeline. Returns stage counts."""
    await init_db()
    async with async_session() as session:
        digest_count = await stage_digest(session, target_date)
        profile_count = await stage_profile(session)
        icp_count = await stage_icp_tag(session)

    result = {
        "date": str(target_date or datetime.date.today()),
        "digested": digest_count,
        "profiles_extracted": profile_count,
        "icp_tagged": icp_count,
    }
    logger.info(f"Nightly pipeline complete: {result}")
    return result
