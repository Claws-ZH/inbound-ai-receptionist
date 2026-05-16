"""SQLAlchemy models — conversations, customer profiles, ICP tags."""
import datetime
from sqlalchemy import Column, Integer, String, Text, DateTime, JSON, ForeignKey, Float
from sqlalchemy.orm import DeclarativeBase, relationship


class Base(DeclarativeBase):
    pass


class Conversation(Base):
    """A single inbound conversation (e.g. from chat widget, phone, email)."""
    __tablename__ = "conversations"

    id = Column(Integer, primary_key=True, autoincrement=True)
    external_id = Column(String(255), unique=True, index=True, nullable=False)
    customer_name = Column(String(255), nullable=True)
    customer_email = Column(String(255), nullable=True)
    channel = Column(String(50), default="web_chat")  # web_chat, phone, email, whatsapp
    messages = Column(JSON, nullable=False, default=list)  # [{role, content, ts}]
    summary = Column(Text, nullable=True)  # filled by nightly digest
    created_at = Column(DateTime, default=datetime.datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.datetime.utcnow, onupdate=datetime.datetime.utcnow)

    # relationships
    profile_id = Column(Integer, ForeignKey("customer_profiles.id"), nullable=True)
    profile = relationship("CustomerProfile", back_populates="conversations")


class CustomerProfile(Base):
    """Extracted customer profile — company, role, pain points, etc."""
    __tablename__ = "customer_profiles"

    id = Column(Integer, primary_key=True, autoincrement=True)
    email = Column(String(255), unique=True, index=True, nullable=True)
    name = Column(String(255), nullable=True)
    company = Column(String(255), nullable=True)
    role = Column(String(255), nullable=True)
    company_size = Column(String(50), nullable=True)  # startup, smb, mid-market, enterprise
    industry = Column(String(255), nullable=True)
    pain_points = Column(JSON, default=list)  # ["slow onboarding", "no CRM"]
    interests = Column(JSON, default=list)  # ["pricing", "enterprise plan"]
    budget_signal = Column(String(50), nullable=True)  # low, medium, high
    urgency = Column(String(50), nullable=True)  # browsing, evaluating, ready_to_buy
    raw_extraction = Column(JSON, nullable=True)  # full LLM output
    created_at = Column(DateTime, default=datetime.datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.datetime.utcnow, onupdate=datetime.datetime.utcnow)

    conversations = relationship("Conversation", back_populates="profile")
    icp_tags = relationship("ICPTag", back_populates="profile")


class ICPTag(Base):
    """ICP (Ideal Customer Profile) tags assigned to a customer."""
    __tablename__ = "icp_tags"

    id = Column(Integer, primary_key=True, autoincrement=True)
    profile_id = Column(Integer, ForeignKey("customer_profiles.id"), nullable=False)
    tag = Column(String(100), nullable=False)  # e.g. "high_intent", "enterprise", "product_led"
    confidence = Column(Float, default=0.0)  # 0.0 - 1.0
    reason = Column(Text, nullable=True)
    created_at = Column(DateTime, default=datetime.datetime.utcnow)

    profile = relationship("CustomerProfile", back_populates="icp_tags")
