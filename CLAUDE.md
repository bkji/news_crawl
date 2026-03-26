# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

Naver News(https://news.naver.com/) 크롤러 + 뷰어 프로젝트.
- 네이버 뉴스에서 주요 뉴스 및 "display" 또는 "삼성" 관련 기사를 수집
- 기사 본문, 이미지 등을 MariaDB에 저장 (웹페이지와 유사하게)
- 날짜별 흐름 파악을 위한 브라우저 기반 프론트엔드 제공
- Milvus(벡터DB)를 활용한 의미 검색, Qwen3 LLM으로 기사 요약

## Tech Stack

- **Backend:** FastAPI + SQLAlchemy 2.0 (async) + uvicorn
- **Scraping:** httpx + BeautifulSoup4
- **Frontend:** Vanilla HTML/CSS/JS + Jinja2 (SPA 프레임워크 없음)
- **DB:** MariaDB (localhost:3306, DB: `news`)
- **Vector DB:** Milvus (Docker, localhost:19530, DB: `m_news`)
- **LLM:** Qwen3 via vLLM (OpenAI-compatible, localhost:20020/v1)
- **Embedding:** bge-m3 (dim: 1024)
- **Agent:** LangGraph (크롤링 파이프라인)
- **Scheduler:** APScheduler (in-process)
- **Observability:** Langfuse (localhost:20025)
- **Python 3.12** (air-gapped/closed network)

## Commands

```bash
# Project-specific WinPython — use this interpreter for ALL commands
D:/WPy64-312101_news/python/python.exe -m pip install -r requirements.txt
D:/WPy64-312101_news/python/python.exe run.py          # 서버 실행 (http://localhost:20035)
```

## Architecture

```
app/
├── main.py           # FastAPI app factory, lifespan (DB init, Milvus, scheduler)
├── config.py         # pydantic-settings (.env → typed config)
├── database.py       # async SQLAlchemy engine + session
├── models/article.py # Article, ArticleImage ORM (articles, article_images 테이블)
├── schemas/article.py# Pydantic response schemas
├── routers/          # API endpoints (/api/articles, /api/search, /api/crawl)
├── crawler/          # headline.py, search.py, article_parser.py, scheduler.py
├── services/         # article_service, llm_service, vector_service
├── agent/graph.py    # LangGraph pipeline: crawl → parse → store → summarize → embed
├── templates/index.html
└── static/           # css/style.css, js/app.js, images/ (runtime)
```

### LangGraph Pipeline
`crawl_node` → `parse_node` → `store_node` → `summarize_node` → `embed_node`

### Key API Endpoints
- `GET /` — 뷰어 페이지
- `GET /api/articles?page=1&category=&sort=newest` — 기사 목록 (1건씩)
- `GET /api/search?q=&mode=fulltext|semantic` — 검색
- `POST /api/crawl/trigger` — 크롤링 수동 실행
- `GET /api/crawl/status` — 크롤링 상태

## Infrastructure

- MariaDB: `localhost:3306` (DB: `news`, user: `root`)
- Milvus: `localhost:19530` (DB: `m_news`, collection: `m_news_collection`)
- LLM/Embedding API: `localhost:20020/v1`
- App: `localhost:20035`

## 제약사항

- 폐쇄망 환경이므로 외부 API 호출 불가 — 모든 서비스는 로컬/사내망 사용
- 네이버 크롤링 시 최소 5초 딜레이 필수 (CRAWL_DELAY_SECONDS in .env)
- httpx에 `verify=False` 사용 (SSL 인증서 문제)
- MariaDB는 `NULLS LAST/FIRST` 미지원 — CASE로 대체
- 환경변수는 반드시 `.env` 파일에서 관리
