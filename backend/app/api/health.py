import asyncio

from fastapi import APIRouter

from app.core.config import get_settings
from app.integrations.es import get_es
from app.integrations.milvus import get_milvus
from app.integrations.minio_client import get_minio
from app.integrations.mongo import get_mongo_client
from app.integrations.mysql import get_engine

router = APIRouter(prefix="/health", tags=["health"])


@router.get("")
async def health():
    return {"status": "ok", "service": get_settings().app_name}


@router.get("/deps")
async def health_deps():
    """逐项探测五个存储的连通性，返回 ok / down / error。开发期自检用。"""
    results: dict[str, str] = {}

    # MySQL
    try:
        async with get_engine().connect() as conn:
            await conn.exec_driver_sql("SELECT 1")
        results["mysql"] = "ok"
    except Exception as exc:  # noqa: BLE001
        results["mysql"] = f"error: {type(exc).__name__}"

    # Elasticsearch
    try:
        results["elasticsearch"] = "ok" if await get_es().ping() else "down"
    except Exception as exc:  # noqa: BLE001
        results["elasticsearch"] = f"error: {type(exc).__name__}"

    # Milvus
    try:
        collections = await asyncio.to_thread(get_milvus().list_collections)
        results["milvus"] = f"ok ({len(collections)} collections)"
    except Exception as exc:  # noqa: BLE001
        results["milvus"] = f"error: {type(exc).__name__}"

    # MongoDB
    try:
        await get_mongo_client().admin.command("ping")
        results["mongodb"] = "ok"
    except Exception as exc:  # noqa: BLE001
        results["mongodb"] = f"error: {type(exc).__name__}"

    # MinIO
    try:
        count = await asyncio.to_thread(lambda: len(list(get_minio().list_buckets())))
        results["minio"] = f"ok ({count} buckets)"
    except Exception as exc:  # noqa: BLE001
        results["minio"] = f"error: {type(exc).__name__}"

    return {"deps": results}
