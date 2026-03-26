"""Qwen3 LLM을 이용한 기사 요약 서비스"""

import logging

from openai import AsyncOpenAI

from app.config import settings

logger = logging.getLogger(__name__)

_client = AsyncOpenAI(
    base_url=settings.llm_base_url,
    api_key=settings.llm_api_key,
)


async def summarize_article(title: str, content: str) -> str | None:
    """기사 제목+본문으로 한국어 요약 생성"""
    if not content or len(content) < 50:
        return None

    # 본문이 너무 길면 앞부분만 사용
    truncated = content[:3000]

    try:
        resp = await _client.chat.completions.create(
            model=settings.llm_model,
            messages=[
                {
                    "role": "system",
                    "content": "당신은 뉴스 기사를 요약하는 전문가입니다. 핵심 내용을 2-3문장으로 간결하게 한국어로 요약해주세요.",
                },
                {
                    "role": "user",
                    "content": f"제목: {title}\n\n본문:\n{truncated}",
                },
            ],
            max_tokens=300,
            temperature=0.3,
        )
        summary = resp.choices[0].message.content.strip()
        logger.info("Summarized: %s", title[:50])
        return summary
    except Exception as e:
        logger.warning("Summarization failed for '%s': %s", title[:50], e)
        return None
