import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
import pymysql
from sqlalchemy import text

from app.config import settings
from app.database import engine
from app.models.article import Base

logger = logging.getLogger(__name__)

BASE_DIR = Path(__file__).resolve().parent
STATIC_DIR = BASE_DIR / "static"
TEMPLATES_DIR = BASE_DIR / "templates"

# 이미지 디렉토리 생성
(STATIC_DIR / "images").mkdir(parents=True, exist_ok=True)


def _ensure_database_exists():
    """MariaDB에 데이터베이스가 없으면 생성"""
    conn = pymysql.connect(
        host=settings.mariadb_host,
        port=settings.mariadb_port,
        user=settings.mariadb_user,
        password=settings.mariadb_password,
    )
    try:
        with conn.cursor() as cur:
            cur.execute(
                f"CREATE DATABASE IF NOT EXISTS `{settings.mariadb_database}` "
                "CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci"
            )
        conn.commit()
    finally:
        conn.close()


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup: DB 생성 → 테이블 생성 → FULLTEXT 인덱스
    _ensure_database_exists()
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
        # FULLTEXT INDEX는 SQLAlchemy에서 직접 생성 어려우므로 DDL로 추가
        try:
            await conn.execute(
                text(
                    "ALTER TABLE articles ADD FULLTEXT INDEX ft_search (title, content)"
                )
            )
        except Exception:
            pass  # 이미 존재하면 무시
    logger.info("Database tables ready")

    # Milvus 연결
    try:
        from app.services.vector_service import connect_milvus
        connect_milvus()
    except Exception as e:
        logger.warning("Milvus connection skipped: %s", e)

    # 스케줄러 시작
    from app.crawler.scheduler import start_scheduler, stop_scheduler
    start_scheduler()

    yield

    # Shutdown
    stop_scheduler()
    await engine.dispose()


def create_app() -> FastAPI:
    app = FastAPI(
        title="Naver News Crawler & Viewer",
        version="1.0.0",
        lifespan=lifespan,
    )

    # Templates
    app.state.templates = Jinja2Templates(directory=str(TEMPLATES_DIR))

    # Routers
    from app.routers import articles, crawler, search
    app.include_router(articles.router)
    app.include_router(search.router)
    app.include_router(crawler.router)

    from fastapi import Request

    @app.get("/")
    async def index(request: Request):
        return app.state.templates.TemplateResponse(request, "index.html")

    # Static files (라우터 뒤에 마운트해야 API 경로가 우선)
    app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

    return app


app = create_app()
