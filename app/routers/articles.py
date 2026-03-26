"""기사 목록/상세 API 라우터"""

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.database import get_db
from app.models.article import Article
from app.schemas.article import ArticleListResponse, ArticleSchema
from app.services.article_service import list_articles

router = APIRouter(prefix="/api/articles", tags=["articles"])


@router.get("", response_model=ArticleListResponse)
async def get_articles(
    page: int = Query(1, ge=1),
    category: str | None = Query(None),
    sort: str = Query("newest"),
    db: AsyncSession = Depends(get_db),
):
    """기사 목록 (1건씩 페이지네이션)"""
    articles, total = await list_articles(db, page=page, size=1, category=category, sort=sort)

    article = articles[0] if articles else None

    return ArticleListResponse(
        article=ArticleSchema.model_validate(article) if article else None,
        total=total,
        page=page,
        has_prev=page > 1,
        has_next=page < total,
    )


@router.get("/{article_id}", response_model=ArticleSchema)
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
