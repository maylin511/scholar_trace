from functools import lru_cache

from pymilvus import MilvusClient

from app.core.config import get_settings


@lru_cache
def get_milvus() -> MilvusClient:
    settings = get_settings()
    kwargs: dict = {"uri": settings.milvus_uri}
    if settings.milvus_token:
        kwargs["token"] = settings.milvus_token
    return MilvusClient(**kwargs)
