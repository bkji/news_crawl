from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    # MariaDB
    mariadb_host: str = "localhost"
    mariadb_port: int = 3306
    mariadb_user: str = "root"
    mariadb_password: str = ""
    mariadb_database: str = "news"

    # Milvus
    milvus_host: str = "localhost"
    milvus_port: int = 19530
    milvus_database: str = "m_news"
    milvus_collection: str = "m_news_collection"

    # LLM
    llm_base_url: str = "http://localhost:20020/v1"
    llm_api_key: str = "lm-studio"
    llm_model: str = "qwen3-0.6b"

    # Embedding
    embedding_base_url: str = "http://localhost:20020/v1"
    embedding_api_key: str = "lm-studio"
    embedding_model: str = "text-embedding-bge-m3"
    embedding_dim: int = 1024

    # Langfuse
    langfuse_secret_key: str = ""
    langfuse_public_key: str = ""
    langfuse_base_url: str = "http://localhost:20025"

    # Server
    server_host: str = "0.0.0.0"
    server_port: int = 20035

    # Crawler
    crawl_delay_seconds: float = 5.0
    crawl_interval_minutes: int = 60
    crawl_max_pages: int = 3
    crawl_keywords: str = "display,삼성"

    # RAG
    chunk_size: int = 2000
    chunk_overlap: int = 200
    top_k: int = 5

    @property
    def mariadb_url(self) -> str:
        return (
            f"mysql+aiomysql://{self.mariadb_user}:{self.mariadb_password}"
            f"@{self.mariadb_host}:{self.mariadb_port}/{self.mariadb_database}"
            "?charset=utf8mb4"
        )

    @property
    def mariadb_sync_url(self) -> str:
        return (
            f"mysql+pymysql://{self.mariadb_user}:{self.mariadb_password}"
            f"@{self.mariadb_host}:{self.mariadb_port}/{self.mariadb_database}"
            "?charset=utf8mb4"
        )

    @property
    def keyword_list(self) -> list[str]:
        return [k.strip() for k in self.crawl_keywords.split(",") if k.strip()]

    model_config = {"env_file": ".env", "env_file_encoding": "utf-8", "extra": "ignore"}


settings = Settings()
