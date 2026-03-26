"""기사 CRUD 및 중복 제거 서비스"""

import logging

from sqlalchemy import case, func, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.crawler.article_parser import ParsedArticle
from app.models.article import Article, ArticleImage

logger = logging.getLogger(__name__)


async def save_article(
    db: AsyncSession, parsed: ParsedArticle, category: str
) -> Article | None:
    """파싱된 기사를 DB에 저장. 중복이면 None 반환."""
    article = Article(
        naver_url=parsed.url,
        title=parsed.title,
        content=parsed.content,
        content_html=parsed.content_html,
        summary=None,
        source=parsed.source,
        author=parsed.author,
        published_at=parsed.published_at,
        category=category,
        thumbnail_path=parsed.thumbnail_path,
        is_embedded=False,
    )

    for img_data in parsed.images:
        article.images.append(
            ArticleImage(
                image_url=img_data["image_url"],
                local_path=img_data["local_path"],
                caption=img_data.get("caption", ""),
                display_order=img_data.get("display_order", 0),
            )
        )

    db.add(article)
    try:
        await db.flush()
        logger.info("Saved article: %s", parsed.title[:60])
        return article
    except IntegrityError:
        await db.rollback()
        logger.debug("Duplicate article skipped: %s", parsed.url)
        return None


async def get_article_by_id(db: AsyncSession, article_id: int) -> Article | None:
    result = await db.execute(
        select(Article).where(Article.id == article_id)
    )
    return result.scalar_one_or_none()


async def list_articles(
    db: AsyncSession,
    page: int = 1,
    size: int = 1,
    category: str | None = None,
    sort: str = "newest",
) -> tuple[list[Article], int]:
    """기사 목록 조회 (페이지네이션)"""
    query = select(Article).options(selectinload(Article.images))
    count_query = select(func.count(Article.id))

    if category:
        query = query.where(Article.category == category)
        count_query = count_query.where(Article.category == category)

    # MariaDB는 NULLS LAST/FIRST를 지원하지 않으므로 CASE로 대체
    if sort == "newest":
        query = query.order_by(
            case((Article.published_at.is_(None), 1), else_=0),
            Article.published_at.desc(),
            Article.id.desc(),
        )
    else:
        query = query.order_by(
            case((Article.published_at.is_(None), 1), else_=0),
            Article.published_at.asc(),
            Article.id.asc(),
        )

    total = (await db.execute(count_query)).scalar() or 0
    query = query.offset((page - 1) * size).limit(size)
    result = await db.execute(query)
    articles = list(result.scalars().all())
    return articles, total


async def search_articles_fulltext(
    db: AsyncSession,
    query_str: str,
    page: int = 1,
    size: int = 1,
) -> tuple[list[Article], int]:
    """FULLTEXT 검색 (LIKE fallback 포함)"""
    # FULLTEXT 검색 시도
    try:
        where_clause = text(
            "MATCH(title, content) AGAINST(:q IN BOOLEAN MODE)"
        )
        relevance = text(
            "MATCH(title, content) AGAINST(:q IN BOOLEAN MODE) AS relevance"
        )

        count_q = select(func.count(Article.id)).where(where_clause)
        total = (await db.execute(count_q, {"q": query_str})).scalar() or 0

        if total > 0:
            query = (
                select(Article)
                .options(selectinload(Article.images))
                .where(where_clause)
                .order_by(text("MATCH(title, content) AGAINST(:q IN BOOLEAN MODE) DESC"))
                .offset((page - 1) * size)
                .limit(size)
            )
            result = await db.execute(query, {"q": query_str})
            articles = list(result.scalars().all())
            return articles, total
    except Exception:
        pass

    # LIKE fallback
    like_pattern = f"%{query_str}%"
    where = Article.title.like(like_pattern) | Article.content.like(like_pattern)
    count_q = select(func.count(Article.id)).where(where)
    total = (await db.execute(count_q)).scalar() or 0

    query = (
        select(Article)
        .options(selectinload(Article.images))
        .where(where)
        .order_by(Article.published_at.desc(), Article.id.desc())
        .offset((page - 1) * size)
        .limit(size)
    )
    result = await db.execute(query)
    articles = list(result.scalars().all())
    return articles, total


async def url_exists(db: AsyncSession, naver_url: str) -> bool:
    result = await db.execute(
        select(func.count(Article.id)).where(Article.naver_url == naver_url)
    )
    return (result.scalar() or 0) > 0
