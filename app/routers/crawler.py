"""크롤링 제어 라우터"""

import asyncio
import logging

from fastapi import APIRouter

from app.agent.graph import run_crawl_pipeline
from app.crawler.scheduler import last_crawl_status

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/crawl", tags=["crawler"])


@router.post("/trigger")
async def trigger_crawl():
    """크롤링 수동 실행"""
    if last_crawl_status["running"]:
        return {"status": "already_running", "message": "크롤링이 이미 실행 중입니다."}

    # 백그라운드에서 실행
    asyncio.create_task(_run_crawl())
    return {"status": "started", "message": "크롤링이 시작되었습니다."}


async def _run_crawl():
    from datetime import datetime

    last_crawl_status["running"] = True
    last_crawl_status["last_run"] = datetime.now().isoformat()
    try:
        result = await run_crawl_pipeline()
        last_crawl_status["last_result"] = {
            "stored_count": len(result.get("stored_ids", [])),
            "error_count": len(result.get("errors", [])),
            "errors": result.get("errors", [])[:10],  # 최근 10건만
            "status": result.get("status", "unknown"),
        }
    except Exception as e:
        logger.error("Manual crawl failed: %s", e)
        last_crawl_status["last_result"] = {"status": "error", "error": str(e)}
    finally:
        last_crawl_status["running"] = False


@router.get("/status")
async def crawl_status():
    """크롤링 상태 조회"""
    return last_crawl_status
