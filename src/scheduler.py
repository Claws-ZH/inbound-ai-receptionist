"""APScheduler cron job — runs the nightly pipeline."""
import asyncio
import logging
from apscheduler.schedulers.background import BackgroundScheduler
from src.config import settings

logger = logging.getLogger(__name__)

scheduler = BackgroundScheduler()


def _run_pipeline():
    """Sync wrapper to run the async pipeline in a new event loop."""
    from src.pipeline import run_nightly_pipeline
    loop = asyncio.new_event_loop()
    try:
        result = loop.run_until_complete(run_nightly_pipeline())
        logger.info(f"Scheduled pipeline result: {result}")
    except Exception as e:
        logger.error(f"Scheduled pipeline failed: {e}")
    finally:
        loop.close()


def start_scheduler():
    """Start the APScheduler cron job."""
    scheduler.add_job(
        _run_pipeline,
        "cron",
        hour=settings.cron_hour,
        minute=settings.cron_minute,
        id="nightly_pipeline",
        replace_existing=True,
    )
    scheduler.start()
    logger.info(f"Scheduler started — nightly pipeline at {settings.cron_hour:02d}:{settings.cron_minute:02d}")


def shutdown_scheduler():
    scheduler.shutdown(wait=False)
    logger.info("Scheduler shut down")
