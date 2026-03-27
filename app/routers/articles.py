"""기사 목록/상세 API 라우터"""

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import Response
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.database import get_db
from app.models.article import Article, ArticleImage
from app.schemas.article import ArticleListResponse, ArticleSchema
from app.services.article_service import get_available_dates, list_articles

router = APIRouter(prefix="/api", tags=["articles"])


@router.get("/articles/dates")
async def get_dates(db: AsyncSession = Depends(get_db)):
    """기사가 존재하는 날짜 목록"""
    dates = await get_available_dates(db)
    return {"dates": dates}


@router.get("/articles", response_model=ArticleListResponse)
async def get_articles(
    page: int = Query(1, ge=1),
    category: str | None = Query(None),
    sort: str = Query("newest"),
    date: str | None = Query(None),
    db: AsyncSession = Depends(get_db),
):
    """기사 목록 (1건씩 페이지네이션)"""
    articles, total = await list_articles(
        db, page=page, size=1, category=category, sort=sort, date_filter=date,
    )

    article = articles[0] if articles else None

    return ArticleListResponse(
        article=ArticleSchema.model_validate(article) if article else None,
        total=total,
        page=page,
        has_prev=page > 1,
        has_next=page < total,
    )


@router.get("/articles/{article_id}", response_model=ArticleSchema)
async def get_article(
    article_id: int,
    db: AsyncSession = Depends(get_db),
):
    """기사 상세"""
    result = await db.execute(
        select(Article)
        .options(selectinload(Article.images))
        .where(Article.id == article_id)
    )
    article = result.scalar_one_or_none()
    if not article:
        raise HTTPException(status_code=404, detail="기사를 찾을 수 없습니다.")
    return ArticleSchema.model_validate(article)


@router.get("/images/{image_id}")
async def get_image(
    image_id: int,
    db: AsyncSession = Depends(get_db),
):
    """DB에 저장된 이미지 바이너리 서빙"""
    result = await db.execute(
        select(ArticleImage).where(ArticleImage.id == image_id)
    )
    img = result.scalar_one_or_none()
    if not img or not img.image_data:
        raise HTTPException(status_code=404, detail="이미지를 찾을 수 없습니다.")
    return Response(
        content=img.image_data,
        media_type=img.content_type or "image/jpeg",
        headers={"Cache-Control": "public, max-age=86400"},
    )
