"""创建 Milvus 集合：chunk_vectors / paper_summary_vectors

运行（在 backend 目录下）：
    python scripts/init_milvus.py

幂等：集合已存在时跳过；如需重建加 --recreate 参数（会删数据）。
"""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # backend/

from pymilvus import DataType  # noqa: E402

from app.core.config import get_settings  # noqa: E402
from app.integrations.milvus import get_milvus  # noqa: E402

CHUNK_COLLECTION = "chunk_vectors"
SUMMARY_COLLECTION = "paper_summary_vectors"


def _vector_index_params(client):
    params = client.prepare_index_params()
    params.add_index(
        field_name="vector",
        index_type="HNSW",
        metric_type="IP",  # bge-m3 向量已归一化，IP 等价余弦
        params={"M": 16, "efConstruction": 200},
    )
    params.add_index(field_name="owner_id", index_type="INVERTED")
    return params


def create_chunk_collection(client, dim: int) -> None:
    if client.has_collection(CHUNK_COLLECTION):
        print(f"集合已存在，跳过：{CHUNK_COLLECTION}")
        return
    schema = client.create_schema(auto_id=False, enable_dynamic_field=False)
    schema.add_field("chunk_id", DataType.INT64, is_primary=True)  # = paper_chunks.id
    schema.add_field("paper_id", DataType.INT64)
    schema.add_field("owner_id", DataType.INT64)  # 0 = 公共库
    schema.add_field("vector", DataType.FLOAT_VECTOR, dim=dim)
    client.create_collection(
        collection_name=CHUNK_COLLECTION,
        schema=schema,
        index_params=_vector_index_params(client),
    )
    print(f"已创建集合：{CHUNK_COLLECTION}")


def create_summary_collection(client, dim: int) -> None:
    if client.has_collection(SUMMARY_COLLECTION):
        print(f"集合已存在，跳过：{SUMMARY_COLLECTION}")
        return
    schema = client.create_schema(auto_id=False, enable_dynamic_field=False)
    schema.add_field("paper_id", DataType.INT64, is_primary=True)
    schema.add_field("owner_id", DataType.INT64)  # 0 = 公共库
    schema.add_field("vector", DataType.FLOAT_VECTOR, dim=dim)
    client.create_collection(
        collection_name=SUMMARY_COLLECTION,
        schema=schema,
        index_params=_vector_index_params(client),
    )
    print(f"已创建集合：{SUMMARY_COLLECTION}")


def main() -> None:
    parser = argparse.ArgumentParser(description="初始化 Milvus 集合")
    parser.add_argument("--recreate", action="store_true", help="删除并重建集合（会清空数据）")
    args = parser.parse_args()

    settings = get_settings()
    client = get_milvus()
    try:
        if args.recreate:
            for name in (CHUNK_COLLECTION, SUMMARY_COLLECTION):
                if client.has_collection(name):
                    client.drop_collection(name)
                    print(f"已删除旧集合：{name}")
        create_chunk_collection(client, settings.embedding_dim)
        create_summary_collection(client, settings.embedding_dim)
    finally:
        client.close()


if __name__ == "__main__":
    main()
