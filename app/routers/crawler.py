"""크롤링 제어 라우터"""

import asyncio
import logging
import shutil
from datetime import datetime
from pathlib import Path

from fastapi import APIRouter, Query

from app.agent.graph import run_crawl_only_pipeline
from app.crawler.scheduler import last_crawl_status

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/crawl", tags=["crawler"])

IMAGE_CACHE_DIR = Path(__file__).resolve().parent.parent / "static" / "images"

# 작업 상태 추적
_task_status: dict = {
    "running": False,
    "task": None,
    "last_result": None,
}


@router.post("/trigger")
async def trigger_crawl():
    """크롤링 수동 실행"""
    if last_crawl_status["running"]:
        return {"status": "already_running", "message": "크롤링이 이미 실행 중입니다."}

    asyncio.create_task(_run_crawl())
    return {"status": "started", "message": "크롤링이 시작되었습니다."}


async def _run_crawl():
    last_crawl_status["running"] = True
    last_crawl_status["last_run"] = datetime.now().isoformat()
    try:
        result = await run_crawl_only_pipeline()
        last_crawl_status["last_result"] = {
            "stored_count": len(result.get("stored_ids", [])),
            "error_count": len(result.get("errors", [])),
            "errors": result.get("errors", [])[:10],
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
    return {**last_crawl_status, "task_status": _task_status}


@router.post("/summarize")
async def trigger_summarize(target: str = Query("failed")):
    """AI 요약 실행. target: 'failed' (요약 없는 것만) / 'all' (전체 재생성)"""
    if _task_status["running"]:
        return {"status": "already_running", "message": "작업이 이미 실행 중입니다."}

    asyncio.create_task(_run_summarize(target))
    return {"status": "started", "message": f"AI 요약 ({target}) 시작되었습니다."}


async def _run_summarize(target: str):
    _task_status["running"] = True
    _task_status["task"] = "summarize"
    _task_status["last_result"] = None

    success_count = 0
    error_count = 0

    try:
        from sqlalchemy import select, update
        from app.database import async_session
        from app.models.article import Article
        from app.services.llm_service import summarize_article

        async with async_session() as db:
            if target == "all":
                query = select(Article).where(Article.content.isnot(None))
            else:
                query = select(Article).where(
                    Article.summary.is_(None),
                    Article.content.isnot(None),
                )

            result = await db.execute(query)
            articles = list(result.scalars().all())

            for article in articles:
                try:
                    summary = await summarize_article(article.title, article.content or "")
                    if summary:
                        await db.execute(
                            update(Article)
                            .where(Article.id == article.id)
                            .values(summary=summary)
                        )
                        success_count += 1
                    else:
                        error_count += 1
                except Exception as e:
                    error_count += 1
                    logger.error("Summarize failed for %d: %s", article.id, e)

            await db.commit()
    except Exception as e:
        logger.error("Summarize task failed: %s", e)

    _task_status["last_result"] = {
        "task": "summarize",
        "target": target,
        "success": success_count,
        "errors": error_count,
    }
    _task_status["running"] = False
    _task_status["task"] = None


@router.post("/embed")
async def trigger_embed(target: str = Query("failed")):
    """임베딩 실행. target: 'failed' (미완료만) / 'all' (전체 재생성)"""
    if _task_status["running"]:
        return {"status": "already_running", "message": "작업이 이미 실행 중입니다."}

    asyncio.create_task(_run_embed(target))
    return {"status": "started", "message": f"임베딩 ({target}) 시작되었습니다."}


async def _run_embed(target: str):
    _task_status["running"] = True
    _task_status["task"] = "embed"
    _task_status["last_result"] = None

    success_count = 0
    error_count = 0

    try:
        from sqlalchemy import select, update
        from app.database import async_session
        from app.models.article import Article
        from app.services.vector_service import upsert_article_embedding

        async with async_session() as db:
            if target == "all":
                query = select(Article).where(Article.content.isnot(None))
            else:
                query = select(Article).where(
                    Article.is_embedded == False,
                    Article.content.isnot(None),
                )

            result = await db.execute(query)
            articles = list(result.scalars().all())

            for article in articles:
                try:
                    published_ts = (
                        int(article.published_at.timestamp())
                        if article.published_at
                        else 0
                    )
                    success = await upsert_article_embedding(
                        article.id,
                        article.title,
                        article.content or "",
                        article.category or "",
                        published_ts,
                    )
                    if success:
                        await db.execute(
                            update(Article)
                            .where(Article.id == article.id)
                            .values(is_embedded=True)
                        )
                        success_count += 1
                    else:
                        error_count += 1
                except Exception as e:
                    error_count += 1
                    logger.error("Embed failed for %d: %s", article.id, e)

            await db.commit()
    except Exception as e:
        logger.error("Embed task failed: %s", e)

    _task_status["last_result"] = {
        "task": "embed",
        "target": target,
        "success": success_count,
        "errors": error_count,
    }
    _task_status["running"] = False
    _task_status["task"] = None


@router.post("/clear-cache")
async def clear_image_cache():
    """파일시스템 이미지 캐시 삭제 (static/images/)"""
    if not IMAGE_CACHE_DIR.exists():
        return {"status": "ok", "message": "캐시 폴더가 없습니다.", "deleted": 0}

    count = 0
    for child in IMAGE_CACHE_DIR.iterdir():
        if child.is_dir():
            shutil.rmtree(child)
            count += 1
        elif child.is_file():
            child.unlink()
            count += 1

    logger.info("Cleared image cache: %d items", count)
    return {"status": "ok", "message": f"이미지 캐시 {count}건 삭제됨", "deleted": count}
