"""네이버 뉴스 키워드 검색 URL 수집"""

import logging

import httpx
from bs4 import BeautifulSoup

from app.config import settings
from app.crawler.article_parser import HEADERS

logger = logging.getLogger(__name__)

SEARCH_URL = "https://search.naver.com/search.naver"


async def collect_search_urls(
    client: httpx.AsyncClient,
    keyword: str,
    max_pages: int | None = None,
) -> list[str]:
    """키워드로 네이버 뉴스 검색, 기사 URL 목록 반환"""
    if max_pages is None:
        max_pages = settings.crawl_max_pages

    urls: list[str] = []
    seen: set[str] = set()

    for page in range(1, max_pages + 1):
        start = (page - 1) * 10 + 1
        params = {
            "where": "news",
            "query": keyword,
            "sort": "1",  # 최신순
            "start": str(start),
        }

        try:
            resp = await client.get(
                SEARCH_URL, params=params, headers=HEADERS, follow_redirects=True
            )
            resp.raise_for_status()
        except httpx.HTTPError as e:
            logger.error("Search failed for '%s' page %d: %s", keyword, page, e)
            break

        soup = BeautifulSoup(resp.text, "lxml")
        page_urls = _extract_article_urls(soup)

        if not page_urls:
            break  # 더 이상 결과 없음

        for u in page_urls:
            if u not in seen:
                seen.add(u)
                urls.append(u)

    logger.info("Collected %d URLs for keyword '%s'", len(urls), keyword)
    return urls


def _extract_article_urls(soup: BeautifulSoup) -> list[str]:
    """검색 결과 페이지에서 네이버 뉴스 기사 URL 추출"""
    urls = []

    # 네이버 검색 결과의 기사 링크들
    for a_tag in soup.select("a.info[href]"):
        href = a_tag["href"]
        if "n.news.naver.com" in href and "/article/" in href:
            urls.append(href)

    # 대체 셀렉터
    if not urls:
        for a_tag in soup.select("a.news_tit[href]"):
            href = a_tag["href"]
            if "n.news.naver.com" in href and "/article/" in href:
                urls.append(href)

    # 모든 링크에서 네이버 뉴스 URL 추출 (fallback)
    if not urls:
        for a_tag in soup.find_all("a", href=True):
            href = a_tag["href"]
            if (
                "n.news.naver.com" in href
                and "/article/" in href
                and href.startswith("http")
            ):
                urls.append(href)

    return urls
