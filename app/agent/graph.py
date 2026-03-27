"""LangGraph 크롤링 파이프라인"""

import asyncio
import logging
from dataclasses import dataclass, field
from typing import TypedDict

import httpx
from langgraph.graph import END, StateGraph

from sqlalchemy import select

from app.config import settings
from app.crawler.article_parser import ParsedArticle, parse_article
from app.crawler.headline import collect_headline_urls
from app.crawler.search import collect_search_urls
from app.database import async_session
from app.services.article_service import save_article, url_exists

logger = logging.getLogger(__name__)


class CrawlState(TypedDict):
    urls: list[str]
    articles: list[dict]
    stored_ids: list[int]
    errors: list[str]
    status: str


async def crawl_node(state: CrawlState) -> CrawlState:
    """헤드라인 + 키워드 검색으로 URL 목록 수집"""
    urls: list[str] = []
    errors: list[str] = []

    async with httpx.AsyncClient(timeout=30, verify=False) as client:
        # 헤드라인 수집
        try:
            headline_urls = await collect_headline_urls(client)
            urls.extend(headline_urls)
        except Exception as e:
            errors.append(f"Headline crawl error: {e}")
            logger.error("Headline crawl failed: %s", e)

        await asyncio.sleep(settings.crawl_delay_seconds)

        # 키워드 검색 수집
        for keyword in settings.keyword_list:
            try:
                search_urls = await collect_search_urls(client, keyword)
                urls.extend(search_urls)
            except Exception as e:
                errors.append(f"Search crawl error ({keyword}): {e}")
                logger.error("Search crawl failed for '%s': %s", keyword, e)
            await asyncio.sleep(settings.crawl_delay_seconds)

    # 중복 URL 제거
    seen: set[str] = set()
    unique_urls = []
    for u in urls:
        if u not in seen:
            seen.add(u)
            unique_urls.append(u)

    logger.info("Crawl node: collected %d unique URLs", len(unique_urls))
    return {
        **state,
        "urls": unique_urls,
        "errors": state.get("errors", []) + errors,
        "status": "crawled",
    }


async def parse_node(state: CrawlState) -> CrawlState:
    """각 URL에서 기사 본문/이미지 추출"""
    articles: list[dict] = []
    errors: list[str] = []

    # DB에서 이미 존재하는 URL 필터링
    async with async_session() as db:
        new_urls = []
        for url in state["urls"]:
            if not await url_exists(db, url):
                new_urls.append(url)
            else:
                logger.debug("Skipping existing URL: %s", url)

    logger.info("Parse node: %d new URLs to parse (skipped %d existing)",
                len(new_urls), len(state["urls"]) - len(new_urls))

    async with httpx.AsyncClient(timeout=30, verify=False) as client:
        for url in new_urls:
            try:
                parsed = await parse_article(client, url)
                if parsed:
                    articles.append({
                        "url": parsed.url,
                        "title": parsed.title,
                        "content": parsed.content,
                        "content_html": parsed.content_html,
                        "source": parsed.source,
                        "author": parsed.author,
                        "published_at": parsed.published_at.isoformat() if parsed.published_at else None,
                        "thumbnail_path": parsed.thumbnail_path,
                        "images": parsed.images,
                    })
            except Exception as e:
                errors.append(f"Parse error ({url}): {e}")
                logger.error("Parse failed for %s: %s", url, e)

            await asyncio.sleep(settings.crawl_delay_seconds)

    logger.info("Parse node: parsed %d articles", len(articles))
    return {
        **state,
        "articles": articles,
        "errors": state.get("errors", []) + errors,
        "status": "parsed",
    }


async def store_node(state: CrawlState) -> CrawlState:
    """MariaDB에 저장, 중복 제거"""
    stored_ids: list[int] = []
    errors: list[str] = []

    async with async_session() as db:
        for art_data in state["articles"]:
            try:
                from datetime import datetime

                parsed = ParsedArticle(
                    url=art_data["url"],
                    title=art_data["title"],
                    content=art_data["content"],
                    content_html=art_data["content_html"],
                    source=art_data["source"],
                    author=art_data["author"],
                    published_at=(
                        datetime.fromisoformat(art_data["published_at"])
                        if art_data["published_at"]
                        else None
                    ),
                    thumbnail_path=art_data["thumbnail_path"],
                    images=art_data["images"],
                )

                # 카테고리 결정: 키워드가 제목/본문에 포함되었는지 확인
                category = _determine_category(parsed)
                saved = await save_article(db, parsed, category)
                if saved:
                    stored_ids.append(saved.id)
            except Exception as e:
                errors.append(f"Store error ({art_data.get('title', '?')}): {e}")
                logger.error("Store failed: %s", e)

        await db.commit()

    logger.info("Store node: saved %d new articles", len(stored_ids))
    return {
        **state,
        "stored_ids": stored_ids,
        "errors": state.get("errors", []) + errors,
        "status": "stored",
    }


async def summarize_node(state: CrawlState) -> CrawlState:
    """Qwen3로 각 신규 기사 요약 생성"""
    errors: list[str] = []

    if not state["stored_ids"]:
        return {**state, "status": "summarized"}

    try:
        from app.services.llm_service import summarize_article
        from sqlalchemy import update
        from app.models.article import Article

        async with async_session() as db:
            for article_id in state["stored_ids"]:
                try:
                    result = await db.execute(
                        select(Article).where(Article.id == article_id)
                    )
                    article = result.scalar_one_or_none()
                    if not article or article.summary:
                        continue

                    summary = await summarize_article(article.title, article.content or "")
                    if summary:
                        await db.execute(
                            update(Article)
                            .where(Article.id == article_id)
                            .values(summary=summary)
                        )
                except Exception as e:
                    errors.append(f"Summarize error (id={article_id}): {e}")
                    logger.error("Summarize failed for %d: %s", article_id, e)

            await db.commit()
    except Exception as e:
        errors.append(f"Summarize node error: {e}")
        logger.error("Summarize node failed: %s", e)

    logger.info("Summarize node: processed %d articles", len(state["stored_ids"]))
    return {
        **state,
        "errors": state.get("errors", []) + errors,
        "status": "summarized",
    }


async def embed_node(state: CrawlState) -> CrawlState:
    """bge-m3 임베딩 생성 → Milvus 저장"""
    errors: list[str] = []

    if not state["stored_ids"]:
        return {**state, "status": "embedded"}

    try:
        from app.services.vector_service import upsert_article_embedding
        from sqlalchemy import update
        from app.models.article import Article

        async with async_session() as db:
            for article_id in state["stored_ids"]:
                try:
                    result = await db.execute(
                        select(Article).where(Article.id == article_id)
                    )
                    article = result.scalar_one_or_none()
                    if not article or article.is_embedded:
                        continue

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
                            .where(Article.id == article_id)
                            .values(is_embedded=True)
                        )
                except Exception as e:
                    errors.append(f"Embed error (id={article_id}): {e}")
                    logger.error("Embed failed for %d: %s", article_id, e)

            await db.commit()
    except Exception as e:
        errors.append(f"Embed node error: {e}")
        logger.error("Embed node failed: %s", e)

    logger.info("Embed node: processed %d articles", len(state["stored_ids"]))
    return {
        **state,
        "errors": state.get("errors", []) + errors,
        "status": "embedded",
    }


def _determine_category(parsed: ParsedArticle) -> str:
    """기사 내용으로 카테고리 결정"""
    text_lower = (parsed.title + " " + parsed.content).lower()
    for keyword in settings.keyword_list:
        if keyword.lower() in text_lower:
            return keyword
    return "headline"


def build_crawl_graph() -> StateGraph:
    """전체 파이프라인 그래프 (crawl → parse → store → summarize → embed)"""
    graph = StateGraph(CrawlState)

    graph.add_node("crawl", crawl_node)
    graph.add_node("parse", parse_node)
    graph.add_node("store", store_node)
    graph.add_node("summarize", summarize_node)
    graph.add_node("embed", embed_node)

    graph.set_entry_point("crawl")
    graph.add_edge("crawl", "parse")
    graph.add_edge("parse", "store")
    graph.add_edge("store", "summarize")
    graph.add_edge("summarize", "embed")
    graph.add_edge("embed", END)

    return graph


def build_crawl_only_graph() -> StateGraph:
    """크롤링 전용 그래프 (crawl → parse → store, 요약/임베딩 제외)"""
    graph = StateGraph(CrawlState)

    graph.add_node("crawl", crawl_node)
    graph.add_node("parse", parse_node)
    graph.add_node("store", store_node)

    graph.set_entry_point("crawl")
    graph.add_edge("crawl", "parse")
    graph.add_edge("parse", "store")
    graph.add_edge("store", END)

    return graph


# 컴파일된 그래프 (싱글톤)
crawl_pipeline = build_crawl_graph().compile()
crawl_only_pipeline = build_crawl_only_graph().compile()


def _initial_state() -> CrawlState:
    return {
        "urls": [],
        "articles": [],
        "stored_ids": [],
        "errors": [],
        "status": "starting",
    }


async def run_crawl_pipeline() -> CrawlState:
    """전체 파이프라인 실행 (크롤링 + 요약 + 임베딩)"""
    result = await crawl_pipeline.ainvoke(_initial_state())
    result["status"] = "done"
    logger.info(
        "Crawl pipeline completed: %d articles stored, %d errors",
        len(result["stored_ids"]),
        len(result["errors"]),
    )
    return result


async def run_crawl_only_pipeline() -> CrawlState:
    """크롤링 전용 파이프라인 실행 (요약/임베딩 제외)"""
    result = await crawl_only_pipeline.ainvoke(_initial_state())
    result["status"] = "done"
    logger.info(
        "Crawl-only pipeline completed: %d articles stored, %d errors",
        len(result["stored_ids"]),
        len(result["errors"]),
    )
    return result
