"""模型 / API 连通性冒烟测试：LLM / Embedding / Rerank / MinerU

运行（在 backend 目录、已激活 venv）：
    python scripts/smoke_models.py

注意：LLM 为推理模型，content 之前可能有 reasoning_content；
这里给足 max_tokens，避免思考过程耗尽 token。
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # backend/

import httpx  # noqa: E402
from openai import OpenAI  # noqa: E402

from app.core.config import get_settings  # noqa: E402

settings = get_settings()


def test_llm() -> None:
    print(f"[LLM] model={settings.llm_model} base={settings.llm_base_url}")
    client = OpenAI(base_url=settings.llm_base_url, api_key=settings.llm_api_key)
    resp = client.chat.completions.create(
        model=settings.llm_model,
        messages=[{"role": "user", "content": "只输出两个字：正常"}],
        temperature=0,
        max_tokens=200,
    )
    msg = resp.choices[0].message
    extra = getattr(msg, "model_extra", None) or {}
    print("  -> content:", (msg.content or "")[:60])
    if extra.get("reasoning_content"):
        print("  -> reasoning_content 长度:", len(extra["reasoning_content"]))


def test_embedding() -> None:
    print(f"[Embedding] model={settings.embedding_model} base={settings.embedding_base_url}")
    client = OpenAI(base_url=settings.embedding_base_url, api_key=settings.embedding_api_key)
    resp = client.embeddings.create(model=settings.embedding_model, input=["测试嵌入向量"])
    dim = len(resp.data[0].embedding)
    flag = "OK" if dim == settings.embedding_dim else f"警告：期望 {settings.embedding_dim}"
    print(f"  -> dim={dim}（{flag}）")


def test_rerank() -> None:
    print(f"[Rerank] model={settings.rerank_model} base={settings.rerank_base_url}")
    url = settings.rerank_base_url.rstrip("/") + "/rerank"
    payload = {
        "model": settings.rerank_model,
        "query": "检索增强生成",
        "documents": ["这是一篇关于 RAG 检索增强生成的论文", "今天天气很好"],
        "top_n": 2,
    }
    headers = {"Authorization": f"Bearer {settings.rerank_api_key}"}
    resp = httpx.post(url, json=payload, headers=headers, timeout=30)
    resp.raise_for_status()
    results = resp.json().get("results", [])
    print("  ->", [(r.get("index"), round(r.get("relevance_score", 0), 4)) for r in results])


def test_mineru() -> None:
    print(f"[MinerU] base={settings.mineru_api_base}")
    url = settings.mineru_api_base.rstrip("/") + "/extract-results/batch/0"
    headers = {"Authorization": f"Bearer {settings.mineru_api_key}"}
    try:
        resp = httpx.get(url, headers=headers, timeout=15)
        body = resp.text[:120]
        print(f"  -> HTTP {resp.status_code}: {body}")
        print("  -> 说明：401 为 Token 问题；200/404 等说明鉴权链路正常")
    except Exception as exc:  # noqa: BLE001
        print(f"  -> 请求失败：{type(exc).__name__}: {exc}")


def main() -> None:
    failed = 0
    for name, fn in [
        ("LLM", test_llm),
        ("Embedding", test_embedding),
        ("Rerank", test_rerank),
        ("MinerU", test_mineru),
    ]:
        try:
            fn()
        except Exception as exc:  # noqa: BLE001
            failed += 1
            print(f"  !! {name} 失败：{type(exc).__name__}: {exc}")
        print()
    print("全部通过 ✅" if failed == 0 else f"有 {failed} 项失败 ❌")
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
