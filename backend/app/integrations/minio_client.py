from datetime import timedelta
from functools import lru_cache

from minio import Minio

from app.core.config import get_settings


@lru_cache
def get_minio() -> Minio:
    settings = get_settings()
    return Minio(
        settings.minio_endpoint,
        access_key=settings.minio_access_key,
        secret_key=settings.minio_secret_key,
        secure=settings.minio_secure,
    )


def ensure_buckets(settings=None, client: Minio | None = None) -> list[str]:
    """确保应用所需桶存在，返回本次新建的桶名列表。"""
    settings = settings or get_settings()
    client = client or get_minio()
    created: list[str] = []
    for bucket in (
        settings.minio_bucket_pdfs,
        settings.minio_bucket_covers,
        settings.minio_bucket_avatars,
    ):
        if not client.bucket_exists(bucket):
            client.make_bucket(bucket)
            created.append(bucket)
    return created


def presigned_get_url(bucket: str, key: str, expires_minutes: int = 60) -> str:
    """生成短时效预签名下载 URL（同步调用，异步端点里请用 asyncio.to_thread）。"""
    return get_minio().presigned_get_object(
        bucket, key, expires=timedelta(minutes=expires_minutes)
    )
