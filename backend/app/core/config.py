from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

# backend/app/core/config.py -> 向上四层为项目根目录（scholar-trace/）
PROJECT_ROOT = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    """全局配置。字段名与项目根目录 .env 中的 UPPER_SNAKE 变量一一对应。"""

    model_config = SettingsConfigDict(
        env_file=str(PROJECT_ROOT / ".env"),
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    app_name: str = "ScholarTrace"
    debug: bool = False

    # 鉴权
    jwt_secret: str = "change-me"
    jwt_expire_minutes: int = 1440

    # MySQL
    mysql_host: str = "127.0.0.1"
    mysql_port: int = 3306
    mysql_user: str = "root"
    mysql_password: str = ""
    mysql_db: str = "scholar_trace"

    # Milvus
    milvus_uri: str = "http://127.0.0.1:19530"
    milvus_token: str = ""

    # Elasticsearch
    es_url: str = "http://127.0.0.1:9200"
    es_username: str = ""
    es_password: str = ""

    # MongoDB
    mongo_uri: str = "mongodb://127.0.0.1:27017"
    mongo_db: str = "scholar_trace"

    # MinIO
    minio_endpoint: str = "127.0.0.1:9000"
    minio_access_key: str = ""
    minio_secret_key: str = ""
    minio_secure: bool = False
    minio_bucket_pdfs: str = "scholar-pdfs"
    minio_bucket_covers: str = "scholar-covers"
    minio_bucket_avatars: str = "scholar-avatars"

    # MinerU
    mineru_api_base: str = ""
    mineru_api_key: str = ""

    # LLM（OpenAI 兼容）
    llm_base_url: str = ""
    llm_api_key: str = ""
    llm_model: str = "deepseek-chat"
    llm_temperature: float = 0.3
    llm_max_tokens: int = 2048

    # Embedding（bge-m3）
    embedding_base_url: str = ""
    embedding_api_key: str = ""
    embedding_model: str = "bge-m3"
    embedding_dim: int = 1024

    # Rerank（bge-reranker-v2-m3）
    rerank_base_url: str = ""
    rerank_api_key: str = ""
    rerank_model: str = "bge-reranker-v2-m3"

    # SMTP 邮件（用于找回密码；留空则不发邮件，开发模式下直接返回重置链接）
    smtp_host: str = ""
    smtp_port: int = 465
    smtp_user: str = ""
    smtp_password: str = ""
    smtp_from: str = ""
    smtp_use_ssl: bool = True

    # 找回密码
    reset_token_expire_minutes: int = 30
    frontend_base_url: str = "http://localhost:5173"

    # 检索参数
    retrieval_top_k: int = 30
    rrf_k: int = 60
    rerank_top_n: int = 20
    rerank_keep: int = 5

    @property
    def mysql_url(self) -> str:
        return (
            f"mysql+aiomysql://{self.mysql_user}:{self.mysql_password}"
            f"@{self.mysql_host}:{self.mysql_port}/{self.mysql_db}?charset=utf8mb4"
        )


@lru_cache
def get_settings() -> Settings:
    return Settings()
