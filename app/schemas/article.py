"""Pydantic 응답 스키마"""

from datetime import datetime

from pydantic import BaseModel


class ImageSchema(BaseModel):
    id: int
    image_url: str | None = None
    local_path: str | None = None
    caption: str | None = None
    display_order: int = 0
    has_image_data: bool = False

    model_config = {"from_attributes": True}

    @classmethod
    def model_validate(cls, obj, **kwargs):
        """image_data 존재 여부를 has_image_data로 변환"""
        instance = super().model_validate(obj, **kwargs)
        if hasattr(obj, "image_data") and obj.image_data:
            instance.has_image_data = True
        return instance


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
    is_embedded: bool = False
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
