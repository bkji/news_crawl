"""APScheduler 크롤링 스케줄러"""

import asyncio
import logging
from datetime import datetime

from apscheduler.schedulers.asyncio import AsyncIOScheduler

from app.config import settings

logger = logging.getLogger(__name__)

scheduler = AsyncIOScheduler()

# 마지막 크롤링 상태 추적
last_crawl_status: dict = {
    "running": False,
    "last_run": None,
    "last_result": None,
}


async def _crawl_job():
    """스케줄된 크롤링 작업"""
    if last_crawl_status["running"]:
        logger.info("Crawl already running, skipping scheduled run")
        return

    last_crawl_status["running"] = True
    last_crawl_status["last_run"] = datetime.now().isoformat()

    try:
        from app.agent.graph import run_crawl_only_pipeline

        result = await run_crawl_only_pipeline()
        last_crawl_status["last_result"] = {
            "stored_count": len(result.get("stored_ids", [])),
            "error_count": len(result.get("errors", [])),
            "status": result.get("status", "unknown"),
        }
    except Exception as e:
        logger.error("Scheduled crawl failed: %s", e)
        last_crawl_status["last_result"] = {"status": "error", "error": str(e)}
    finally:
        last_crawl_status["running"] = False


def start_scheduler():
    """스케줄러 시작"""
    scheduler.add_job(
        _crawl_job,
        "interval",
        minutes=settings.crawl_interval_minutes,
        id="news_crawl",
        replace_existing=True,
    )
    scheduler.start()
    logger.info(
        "Scheduler started: crawl every %d minutes", settings.crawl_interval_minutes
    )


def stop_scheduler():
    """스케줄러 중지"""
    if scheduler.running:
        scheduler.shutdown(wait=False)
        logger.info("Scheduler stopped")
