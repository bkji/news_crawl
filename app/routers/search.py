"""검색 API 라우터"""

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.database import get_db
from app.models.article import Article
from app.schemas.article import ArticleSchema, SearchResponse
from app.services.article_service import search_articles_fulltext

router = APIRouter(prefix="/api/search", tags=["search"])


@router.get("", response_model=SearchResponse)
async def search(
    q: str = Query(..., min_length=1),
    page: int = Query(1, ge=1),
    mode: str = Query("fulltext"),
    db: AsyncSession = Depends(get_db),
):
    """기사 검색 (fulltext / semantic)"""
    if mode == "semantic":
        articles, total = await _semantic_search(db, q, page)
    else:
        articles, total = await search_articles_fulltext(db, q, page=page, size=1)

    return SearchResponse(
        articles=[ArticleSchema.model_validate(a) for a in articles],
        total=total,
        page=page,
        has_prev=page > 1,
        has_next=page < total,
        query=q,
        mode=mode,
    )


async def _semantic_search(
    db: AsyncSession, query: str, page: int
) -> tuple[list[Article], int]:
    """Milvus 벡터 검색 → DB에서 기사 조회"""
    try:
        from app.services.vector_service import search_similar

        results = await search_similar(query, top_k=50)
        if not results:
            # fallback to fulltext
            return await search_articles_fulltext(db, query, page=page, size=1)

        total = len(results)
        # page번째 결과의 article_id
        if page > total:
            return [], total

        article_id = results[page - 1]["id"]
        result = await db.execute(
            select(Article)
            .options(selectinload(Article.images))
            .where(Article.id == article_id)
        )
        article = result.scalar_one_or_none()
        return [article] if article else [], total

    except Exception:
        # fallback
        return await search_articles_fulltext(db, query, page=page, size=1)
