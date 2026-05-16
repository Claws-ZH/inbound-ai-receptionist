"""Async database session factory."""
import os
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession
from src.config import settings
from src.models import Base


def _ensure_data_dir(url: str) -> None:
    """Create data directory if using SQLite file."""
    if "sqlite" in url and ":///" in url:
        path = url.split("///")[-1]
        dirn = os.path.dirname(path)
        if dirn:
            os.makedirs(dirn, exist_ok=True)


_ensure_data_dir(settings.database_url)

engine = create_async_engine(settings.database_url, echo=False)
async_session = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)


async def init_db() -> None:
    """Create all tables."""
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)


async def get_session() -> AsyncSession:
    async with async_session() as session:
        yield session
