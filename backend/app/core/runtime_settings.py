"""运行时配置：从 settings 表读取（30 秒缓存），管理端保存后自动失效。

用于让管理后台调整的检索参数真正生效，而无需重启服务。
"""
import json
import time

from sqlalchemy import text

from app.integrations.mysql import get_sessionmaker

_TTL_SECONDS = 30
_cache: dict = {"data": {}, "loaded_at": 0.0}


def invalidate_runtime_settings() -> None:
    _cache["loaded_at"] = 0.0


async def get_runtime_settings() -> dict:
    now = time.time()
    if now - _cache["loaded_at"] < _TTL_SECONDS:
        return _cache["data"]

    data: dict = {}
    try:
        async with get_sessionmaker()() as db:
            rows = (await db.execute(text("SELECT k, v FROM settings"))).all()
        for row in rows:
            value = row.v
            if isinstance(value, str):
                try:
                    value = json.loads(value)
                except (TypeError, ValueError):
                    pass
            data[row.k] = value
    except Exception:  # noqa: BLE001
        pass

    _cache["data"] = data
    _cache["loaded_at"] = now
    return data
