"""네이버 뉴스 개별 기사 파싱 모듈"""

import asyncio
import hashlib
import logging
import re
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

import httpx
from bs4 import BeautifulSoup

from app.config import settings

logger = logging.getLogger(__name__)

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/120.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "ko-KR,ko;q=0.9,en-US;q=0.8,en;q=0.7",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
}

IMAGE_DIR = Path(__file__).resolve().parent.parent / "static" / "images"


@dataclass
class ParsedArticle:
    url: str
    title: str = ""
    content: str = ""
    content_html: str = ""
    source: str = ""
    author: str = ""
    published_at: datetime | None = None
    thumbnail_path: str | None = None
    images: list[dict] = field(default_factory=list)


async def parse_article(
    client: httpx.AsyncClient, url: str, download_images: bool = True
) -> ParsedArticle | None:
    """네이버 뉴스 기사 1건 파싱"""
    try:
        resp = await client.get(url, headers=HEADERS, follow_redirects=True)
        resp.raise_for_status()
    except httpx.HTTPError as e:
        logger.warning("Failed to fetch %s: %s", url, e)
        return None

    soup = BeautifulSoup(resp.text, "lxml")
    article = ParsedArticle(url=str(resp.url))

    # 제목
    article.title = _extract_title(soup)
    if not article.title:
        logger.warning("No title found for %s", url)
        return None

    # 본문
    body_el = _find_body(soup)
    if body_el:
        article.content_html = str(body_el)
        article.content = body_el.get_text(separator="\n", strip=True)

    # 언론사
    article.source = _extract_source(soup)

    # 기자
    article.author = _extract_author(soup)

    # 발행일
    article.published_at = _extract_date(soup)

    # 이미지 다운로드
    if download_images and body_el:
        article.images, article.thumbnail_path = await _download_images(
            client, body_el, article.url
        )

    return article


def _extract_title(soup: BeautifulSoup) -> str:
    for selector in ["#title_area", "h2.media_end_head_title", "#articleTitle"]:
        el = soup.select_one(selector)
        if el:
            return el.get_text(strip=True)
    og = soup.find("meta", property="og:title")
    if og and og.get("content"):
        return og["content"].strip()
    return ""


def _find_body(soup: BeautifulSoup):
    for selector in [
        "#newsct_article",
        "article#dic_area",
        "#articeBody",
        "#articleBodyContents",
    ]:
        el = soup.select_one(selector)
        if el:
            return el
    return None


def _extract_source(soup: BeautifulSoup) -> str:
    # 언론사 로고 alt 또는 meta
    logo = soup.select_one("img.media_end_head_top_logo_img")
    if logo and logo.get("alt"):
        return logo["alt"].strip()
    og = soup.find("meta", property="og:article:author")
    if og and og.get("content"):
        return og["content"].strip()
    # 메타 태그 fallback
    meta = soup.find("meta", attrs={"name": "twitter:creator"})
    if meta and meta.get("content"):
        return meta["content"].strip()
    return ""


def _extract_author(soup: BeautifulSoup) -> str:
    byline = soup.select_one("span.byline_s")
    if byline:
        return byline.get_text(strip=True)
    em = soup.select_one("em.media_end_head_journalist_name")
    if em:
        return em.get_text(strip=True)
    return ""


def _extract_date(soup: BeautifulSoup) -> datetime | None:
    # data-date-time 속성
    for selector in [
        "span.media_end_head_info_datestamp_time",
        "span[data-date-time]",
    ]:
        el = soup.select_one(selector)
        if el and el.get("data-date-time"):
            try:
                return datetime.fromisoformat(el["data-date-time"])
            except ValueError:
                pass

    # og:regDate meta
    meta = soup.find("meta", property="article:published_time")
    if meta and meta.get("content"):
        try:
            return datetime.fromisoformat(meta["content"])
        except ValueError:
            pass

    # 텍스트에서 날짜 추출 fallback
    for el in soup.select("span.media_end_head_info_datestamp_time"):
        text = el.get_text(strip=True)
        m = re.search(r"(\d{4}\.\d{2}\.\d{2}\.?\s*\d{2}:\d{2})", text)
        if m:
            try:
                return datetime.strptime(m.group(1).replace(".", "-", 2).replace(".", " "), "%Y-%m-%d %H:%M")
            except ValueError:
                pass
    return None


async def _download_images(
    client: httpx.AsyncClient, body_el, article_url: str
) -> tuple[list[dict], str | None]:
    """본문 내 이미지를 다운로드하고 로컬 경로 반환"""
    images = []
    thumbnail_path = None
    img_tags = body_el.find_all("img")

    # 기사 URL에서 고유 ID 추출
    article_hash = hashlib.md5(article_url.encode()).hexdigest()[:12]
    save_dir = IMAGE_DIR / article_hash
    save_dir.mkdir(parents=True, exist_ok=True)

    for idx, img in enumerate(img_tags):
        src = img.get("data-src") or img.get("src") or ""
        if not src or src.startswith("data:"):
            continue
        # 네이버 이미지 URL 정규화
        if src.startswith("//"):
            src = "https:" + src

        caption = img.get("alt", "")
        ext = _guess_ext(src)
        filename = f"{idx:03d}{ext}"
        local_path = save_dir / filename
        rel_path = f"/static/images/{article_hash}/{filename}"

        try:
            resp = await client.get(src, headers=HEADERS, follow_redirects=True)
            resp.raise_for_status()
            local_path.write_bytes(resp.content)
        except Exception as e:
            logger.warning("Image download failed %s: %s", src, e)
            continue

        images.append(
            {
                "image_url": src,
                "local_path": rel_path,
                "caption": caption,
                "display_order": idx,
            }
        )
        if thumbnail_path is None:
            thumbnail_path = rel_path

        await asyncio.sleep(0.5)  # 이미지 다운로드 간 짧은 딜레이

    return images, thumbnail_path


def _guess_ext(url: str) -> str:
    url_lower = url.split("?")[0].lower()
    for ext in (".jpg", ".jpeg", ".png", ".gif", ".webp"):
        if url_lower.endswith(ext):
            return ext
    return ".jpg"
