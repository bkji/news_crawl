"""기존 파일시스템 이미지를 DB(article_images.image_data)로 마이그레이션"""

import asyncio
import logging
from pathlib import Path

from sqlalchemy import select, update

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
logger = logging.getLogger(__name__)

STATIC_DIR = Path(__file__).resolve().parent / "app" / "static"

EXT_TO_CT = {
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
    ".gif": "image/gif",
    ".webp": "image/webp",
}


async def migrate():
    from app.database import async_session
    from app.models.article import Article, ArticleImage

    success = 0
    fail = 0
    skip = 0

    async with async_session() as db:
        result = await db.execute(select(ArticleImage).where(ArticleImage.image_data.is_(None)))
        images = list(result.scalars().all())
        total = len(images)
        logger.info("Found %d images to migrate", total)

        for i, img in enumerate(images):
            if not img.local_path:
                skip += 1
                continue

            # local_path: "/static/images/xxxx/000.jpg"
            file_path = STATIC_DIR / img.local_path.lstrip("/").removeprefix("static/")
            if not file_path.exists():
                logger.warning("File not found: %s", file_path)
                fail += 1
                continue

            try:
                image_bytes = file_path.read_bytes()
                ext = file_path.suffix.lower()
                content_type = EXT_TO_CT.get(ext, "image/jpeg")

                await db.execute(
                    update(ArticleImage)
                    .where(ArticleImage.id == img.id)
                    .values(image_data=image_bytes, content_type=content_type)
                )
                success += 1
            except Exception as e:
                logger.error("Failed to migrate image %d: %s", img.id, e)
                fail += 1

            if (i + 1) % 50 == 0:
                logger.info("Progress: %d/%d", i + 1, total)
                await db.commit()

        # thumbnail_path 업데이트: 이미지가 있는 기사의 첫 번째 이미지 ID로
        result = await db.execute(select(Article))
        articles = list(result.scalars().all())
        for art in articles:
            img_result = await db.execute(
                select(ArticleImage)
                .where(ArticleImage.article_id == art.id)
                .order_by(ArticleImage.display_order)
                .limit(1)
            )
            first_img = img_result.scalar_one_or_none()
            if first_img:
                await db.execute(
                    update(Article)
                    .where(Article.id == art.id)
                    .values(thumbnail_path=f"/api/images/{first_img.id}")
                )

        await db.commit()

    logger.info("Migration done: %d success, %d fail, %d skip", success, fail, skip)


if __name__ == "__main__":
    asyncio.run(migrate())
