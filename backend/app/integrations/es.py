from functools import lru_cache

from elasticsearch import AsyncElasticsearch

from app.core.config import get_settings


@lru_cache
def get_es() -> AsyncElasticsearch:
    settings = get_settings()
    kwargs: dict = {"hosts": [settings.es_url]}
    if settings.es_username:
        kwargs["http_auth"] = (settings.es_username, settings.es_password)
    return AsyncElasticsearch(**kwargs)
