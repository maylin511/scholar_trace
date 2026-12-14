"""创建 MinIO 桶：scholar-pdfs / scholar-covers / scholar-avatars

说明：复用 milvus-minio 实例（127.0.0.1:9000），只新建独立桶，
不触碰 Milvus 内部数据。

运行（在 backend 目录下）：
    python scripts/init_minio.py

幂等：桶已存在时跳过。
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # backend/

from app.core.config import get_settings  # noqa: E402
from app.integrations.minio_client import ensure_buckets  # noqa: E402


def main() -> None:
    settings = get_settings()
    created = ensure_buckets(settings)
    if created:
        print("已创建桶：" + ", ".join(created))
    else:
        print("所有桶均已存在，跳过")


if __name__ == "__main__":
    main()
