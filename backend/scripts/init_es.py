"""创建 Elasticsearch 索引：paper_chunks / papers

前置条件：
    ES 已安装 analysis-ik 插件（版本必须与 ES 一致），否则会报
    "analyzer [ik_max_word] not found"。

运行（在 backend 目录下）：
    python scripts/init_es.py

幂等：索引已存在时跳过；如需重建加 --recreate 参数（会删数据）。
"""
import argparse
import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # backend/

from app.integrations.es import get_es  # noqa: E402

PAPER_CHUNKS_MAPPING = {
    "settings": {"number_of_shards": 1, "number_of_replicas": 0},
    "mappings": {
        "properties": {
            "chunk_id": {"type": "long"},
            "paper_id": {"type": "long"},
            "owner_id": {"type": "long"},
            "visibility": {"type": "keyword"},
            "lang": {"type": "keyword"},
            "section_title": {
                "type": "text",
                "analyzer": "ik_max_word",
                "search_analyzer": "ik_smart",
            },
            "content": {
                "type": "text",
                "analyzer": "ik_max_word",
                "search_analyzer": "ik_smart",
                "fields": {"en": {"type": "text", "analyzer": "standard"}},
            },
        }
    },
}

PAPERS_MAPPING = {
    "settings": {"number_of_shards": 1, "number_of_replicas": 0},
    "mappings": {
        "properties": {
            "paper_id": {"type": "long"},
            "title": {
                "type": "text",
                "analyzer": "ik_max_word",
                "search_analyzer": "ik_smart",
                "fields": {
                    "en": {"type": "text", "analyzer": "standard"},
                    "raw": {"type": "keyword", "ignore_above": 512},
                },
            },
            "abstract": {
                "type": "text",
                "analyzer": "ik_max_word",
                "search_analyzer": "ik_smart",
            },
            "authors": {"type": "text", "fields": {"raw": {"type": "keyword"}}},
            "venue": {"type": "keyword"},
            "year": {"type": "integer"},
            "lang": {"type": "keyword"},
            "category": {"type": "keyword"},
            "keywords": {
                "type": "text",
                "analyzer": "ik_max_word",
                "search_analyzer": "ik_smart",
            },
            "owner_id": {"type": "long"},
            "visibility": {"type": "keyword"},
        }
    },
}


async def ensure_index(es, index: str, body: dict, recreate: bool) -> None:
    exists = await es.indices.exists(index=index)
    if exists and recreate:
        await es.indices.delete(index=index)
        print(f"已删除旧索引：{index}")
        exists = False
    if exists:
        print(f"索引已存在，跳过：{index}")
        return
    await es.indices.create(index=index, **body)
    print(f"已创建索引：{index}")


async def main() -> None:
    parser = argparse.ArgumentParser(description="初始化 ES 索引")
    parser.add_argument("--recreate", action="store_true", help="删除并重建索引（会清空数据）")
    args = parser.parse_args()

    es = get_es()
    try:
        await ensure_index(es, "paper_chunks", PAPER_CHUNKS_MAPPING, args.recreate)
        await ensure_index(es, "papers", PAPERS_MAPPING, args.recreate)
    except Exception as exc:  # noqa: BLE001
        print(f"创建失败：{type(exc).__name__}: {exc}")
        print("提示：如果报 analyzer [ik_max_word] not found，请先安装 analysis-ik 插件。")
        raise
    finally:
        await es.close()


if __name__ == "__main__":
    asyncio.run(main())
