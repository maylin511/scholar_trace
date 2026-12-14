from functools import lru_cache

from pymongo import AsyncMongoClient
from pymongo.asynchronous.database import AsyncDatabase

from app.core.config import get_settings


@lru_cache
def get_mongo_client() -> AsyncMongoClient:
    settings = get_settings()
    return AsyncMongoClient(settings.mongo_uri)


def get_mongo_db() -> AsyncDatabase:
    settings = get_settings()
    return get_mongo_client()[settings.mongo_db]
