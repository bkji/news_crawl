"""Milvus 벡터 검색 서비스"""

import logging

from openai import AsyncOpenAI
from pymilvus import (
    Collection,
    CollectionSchema,
    DataType,
    FieldSchema,
    connections,
    utility,
)

from app.config import settings

logger = logging.getLogger(__name__)

_embed_client = AsyncOpenAI(
    base_url=settings.embedding_base_url,
    api_key=settings.embedding_api_key,
)

_collection: Collection | None = None


def connect_milvus():
    """Milvus 연결 및 컬렉션 초기화"""
    global _collection
    try:
        connections.connect(
            alias="default",
            host=settings.milvus_host,
            port=settings.milvus_port,
        )

        # 데이터베이스 생성 (존재하지 않으면)
        from pymilvus import db
        existing_dbs = db.list_database()
        if settings.milvus_database not in existing_dbs:
            db.create_database(settings.milvus_database)
        db.using_database(settings.milvus_database)

        # 컬렉션 생성
        collection_name = settings.milvus_collection
        if not utility.has_collection(collection_name):
            fields = [
                FieldSchema("id", DataType.INT64, is_primary=True),
                FieldSchema("embedding", DataType.FLOAT_VECTOR, dim=settings.embedding_dim),
                FieldSchema("title", DataType.VARCHAR, max_length=500),
                FieldSchema("category", DataType.VARCHAR, max_length=50),
                FieldSchema("published_at", DataType.INT64),
            ]
            schema = CollectionSchema(fields, description="News article embeddings")
            _collection = Collection(collection_name, schema)
            # 인덱스 생성
            _collection.create_index(
                "embedding",
                {
                    "index_type": "IVF_FLAT",
                    "metric_type": "COSINE",
                    "params": {"nlist": 128},
                },
            )
            logger.info("Created Milvus collection: %s", collection_name)
        else:
            _collection = Collection(collection_name)

        _collection.load()
        logger.info("Milvus connected: %s", collection_name)
    except Exception as e:
        logger.warning("Milvus connection failed: %s", e)
        _collection = None


async def get_embedding(text: str) -> list[float] | None:
    """텍스트의 임베딩 벡터 생성"""
    try:
        resp = await _embed_client.embeddings.create(
            model=settings.embedding_model,
            input=text[:2000],
        )
        return resp.data[0].embedding
    except Exception as e:
        logger.warning("Embedding failed: %s", e)
        return None


async def upsert_article_embedding(
    article_id: int,
    title: str,
    content: str,
    category: str,
    published_at_ts: int,
) -> bool:
    """기사 임베딩을 Milvus에 저장"""
    if _collection is None:
        return False

    text = f"{title} {content[:2000]}"
    embedding = await get_embedding(text)
    if not embedding:
        return False

    try:
        _collection.upsert([
            [article_id],
            [embedding],
            [title[:500]],
            [category or ""],
            [published_at_ts],
        ])
        logger.info("Embedded article %d: %s", article_id, title[:50])
        return True
    except Exception as e:
        logger.warning("Milvus upsert failed for %d: %s", article_id, e)
        return False


async def search_similar(query: str, top_k: int = 5) -> list[dict]:
    """의미 검색: 쿼리와 유사한 기사 ID 반환"""
    if _collection is None:
        return []

    embedding = await get_embedding(query)
    if not embedding:
        return []

    try:
        results = _collection.search(
            data=[embedding],
            anns_field="embedding",
            param={"metric_type": "COSINE", "params": {"nprobe": 16}},
            limit=top_k,
            output_fields=["title", "category", "published_at"],
        )

        items = []
        for hit in results[0]:
            items.append({
                "id": hit.id,
                "score": hit.score,
                "title": hit.entity.get("title", ""),
                "category": hit.entity.get("category", ""),
            })
        return items
    except Exception as e:
        logger.warning("Milvus search failed: %s", e)
        return []
