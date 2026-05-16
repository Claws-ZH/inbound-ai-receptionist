"""FastAPI application — webhook to receive conversations + query endpoints."""
import datetime
import uuid
from contextlib import asynccontextmanager
from fastapi import FastAPI, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.database import init_db, get_session
from src.models import Conversation, CustomerProfile, ICPTag
from src.pipeline import run_nightly_pipeline
from src.scheduler import start_scheduler, shutdown_scheduler


@asynccontextmanager
async def lifespan(app: FastAPI):
    await init_db()
    start_scheduler()
    yield
    shutdown_scheduler()


app = FastAPI(
    title="Inbound AI Receptionist",
    description="Nightly cron digests conversations → extracts profiles → updates ICP tags",
    version="0.1.0",
    lifespan=lifespan,
)


# ── Schemas ──────────────────────────────────────────────

class MessageIn(BaseModel):
    role: str  # "customer" or "agent"
    content: str
    timestamp: str | None = None


class ConversationIn(BaseModel):
    external_id: str | None = None
    customer_name: str | None = None
    customer_email: str | None = None
    channel: str = "web_chat"
    messages: list[MessageIn]


class ConversationOut(BaseModel):
    id: int
    external_id: str
    customer_name: str | None
    customer_email: str | None
    channel: str
    summary: str | None
    created_at: datetime.datetime

    model_config = {"from_attributes": True}


class ProfileOut(BaseModel):
    id: int
    email: str | None
    name: str | None
    company: str | None
    role: str | None
    company_size: str | None
    industry: str | None
    pain_points: list | None
    interests: list | None
    budget_signal: str | None
    urgency: str | None
    tags: list[dict] = []

    model_config = {"from_attributes": True}


# ── Endpoints ────────────────────────────────────────────

@app.post("/api/conversations", response_model=ConversationOut, status_code=201)
async def ingest_conversation(data: ConversationIn, session: AsyncSession = Depends(get_session)):
    """Receive an inbound conversation via webhook."""
    conv = Conversation(
        external_id=data.external_id or str(uuid.uuid4()),
        customer_name=data.customer_name,
        customer_email=data.customer_email,
        channel=data.channel,
        messages=[m.model_dump() for m in data.messages],
    )
    session.add(conv)
    await session.commit()
    await session.refresh(conv)
    return conv


@app.get("/api/conversations", response_model=list[ConversationOut])
async def list_conversations(
    limit: int = 50,
    offset: int = 0,
    session: AsyncSession = Depends(get_session),
):
    result = await session.execute(
        select(Conversation).order_by(Conversation.created_at.desc()).offset(offset).limit(limit)
    )
    return result.scalars().all()


@app.get("/api/profiles", response_model=list[ProfileOut])
async def list_profiles(session: AsyncSession = Depends(get_session)):
    result = await session.execute(select(CustomerProfile))
    profiles = result.scalars().all()
    out = []
    for p in profiles:
        tags_result = await session.execute(select(ICPTag).where(ICPTag.profile_id == p.id))
        tags = [{"tag": t.tag, "confidence": t.confidence, "reason": t.reason} for t in tags_result.scalars()]
        out.append(ProfileOut(
            id=p.id, email=p.email, name=p.name, company=p.company, role=p.role,
            company_size=p.company_size, industry=p.industry, pain_points=p.pain_points,
            interests=p.interests, budget_signal=p.budget_signal, urgency=p.urgency,
            tags=tags,
        ))
    return out


@app.get("/api/profiles/{profile_id}", response_model=ProfileOut)
async def get_profile(profile_id: int, session: AsyncSession = Depends(get_session)):
    result = await session.execute(select(CustomerProfile).where(CustomerProfile.id == profile_id))
    profile = result.scalar_one_or_none()
    if not profile:
        raise HTTPException(status_code=404, detail="Profile not found")
    tags_result = await session.execute(select(ICPTag).where(ICPTag.profile_id == profile.id))
    tags = [{"tag": t.tag, "confidence": t.confidence, "reason": t.reason} for t in tags_result.scalars()]
    return ProfileOut(
        id=profile.id, email=profile.email, name=profile.name, company=profile.company,
        role=profile.role, company_size=profile.company_size, industry=profile.industry,
        pain_points=profile.pain_points, interests=profile.interests,
        budget_signal=profile.budget_signal, urgency=profile.urgency, tags=tags,
    )


@app.post("/api/pipeline/run")
async def trigger_pipeline(date: str | None = None):
    """Manually trigger the nightly pipeline (for testing or catch-up)."""
    target = datetime.date.fromisoformat(date) if date else None
    result = await run_nightly_pipeline(target)
    return result


@app.get("/health")
async def health():
    return {"status": "ok", "service": "inbound-ai-receptionist"}
