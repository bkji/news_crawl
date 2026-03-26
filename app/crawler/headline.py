"""네이버 뉴스 헤드라인(메인 페이지) URL 수집"""

import logging

import httpx
from bs4 import BeautifulSoup

from app.crawler.article_parser import HEADERS

logger = logging.getLogger(__name__)

NAVER_NEWS_MAIN = "https://news.naver.com/"

# 메인 페이지에서 수집할 최대 헤드라인 수
MAX_HEADLINES = 30


async def collect_headline_urls(
    client: httpx.AsyncClient, max_count: int = MAX_HEADLINES
) -> list[str]:
    """메인 페이지에서 헤드라인 기사 URL 목록 수집 (상위 N건)"""
    try:
        resp = await client.get(NAVER_NEWS_MAIN, headers=HEADERS, follow_redirects=True)
        resp.raise_for_status()
    except httpx.HTTPError as e:
        logger.error("Failed to fetch Naver News main page: %s", e)
        return []

    soup = BeautifulSoup(resp.text, "lxml")
    urls: list[str] = []
    seen: set[str] = set()

    # 주요 헤드라인 영역 우선 탐색
    headline_selectors = [
        "div.cjs_journal_wrap a",   # 주요 뉴스 영역
        "div.cjs_news_mw a",        # 메인 뉴스
        "ul.cjs_t1 a",              # 탑 뉴스
        "div.cjs_ctw a",            # 컨텐츠 영역
    ]

    for selector in headline_selectors:
        for a_tag in soup.select(selector):
            href = a_tag.get("href", "")
            if _is_naver_article_url(href) and href not in seen:
                seen.add(href)
                urls.append(href)
            if len(urls) >= max_count:
                break
        if len(urls) >= max_count:
            break

    # 셀렉터로 부족하면 전체 링크에서 보충
    if len(urls) < max_count:
        for a_tag in soup.find_all("a", href=True):
            href = a_tag["href"]
            if _is_naver_article_url(href) and href not in seen:
                seen.add(href)
                urls.append(href)
            if len(urls) >= max_count:
                break

    logger.info("Collected %d headline URLs from main page", len(urls))
    return urls


def _is_naver_article_url(url: str) -> bool:
    return (
        "n.news.naver.com" in url
        and "/article/" in url
        and url.startswith("http")
    )
