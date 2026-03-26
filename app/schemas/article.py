"""Pydantic 응답 스키마"""

from datetime import datetime

from pydantic import BaseModel


class ImageSchema(BaseModel):
    id: int
    image_url: str | None = None
    local_path: str | None = None
    caption: str | None = None
    display_order: int = 0

    model_config = {"from_attributes": True}


class ArticleSchema(BaseModel):
    id: int
    naver_url: str
    title: str
    content: str | None = None
    content_html: str | None = None
    summary: str | None = None
    source: str | None = None
    author: str | None = None
    published_at: datetime | None = None
    crawled_at: datetime
    category: str | None = None
    thumbnail_path: str | None = None
    images: list[ImageSchema] = []

    model_config = {"from_attributes": True}


class ArticleListResponse(BaseModel):
    article: ArticleSchema | None = None
    total: int = 0
    page: int = 1
    has_prev: bool = False
    has_next: bool = False


class SearchResponse(BaseModel):
    articles: list[ArticleSchema] = []
    total: int = 0
    page: int = 1
    has_prev: bool = False
    has_next: bool = False
    query: str = ""
    mode: str = "fulltext"
