"""LLM / Embedding 客户端封装（OpenAI 兼容接口，全部线上 API）。"""
import json
import re
import time

import openai
from openai import OpenAI

from app.core.config import get_settings

_JSON_FENCE_RE = re.compile(r"```(?:json)?\s*(.*?)```", re.S)


def _client(base_url: str, api_key: str) -> OpenAI:
    return OpenAI(base_url=base_url, api_key=api_key, timeout=120.0, max_retries=1)


def chat_json(
    prompt: str,
    system: str,
    max_tokens: int | None = None,
    temperature: float | None = None,
) -> str:
    """调用 LLM 并返回文本（推理模型可能先输出 reasoning_content）。

    对限流（429）/超时/连接错误做 3 次指数退避重试。
    """
    settings = get_settings()
    client = _client(settings.llm_base_url, settings.llm_api_key)
    last_exc: Exception | None = None
    for attempt in range(3):
        try:
            resp = client.chat.completions.create(
                model=settings.llm_model,
                messages=[
                    {"role": "system", "content": system},
                    {"role": "user", "content": prompt},
                ],
                temperature=(
                    temperature if temperature is not None else settings.llm_temperature
                ),
                max_tokens=max_tokens or settings.llm_max_tokens,
            )
            message = resp.choices[0].message
            content = (message.content or "").strip()
            if not content:
                # reasoning_content 是模型的思考过程，绝不能当作回答返回给用户；
                # 出现空内容通常是 max_tokens 被思考过程耗尽，交由调用方走兜底逻辑。
                raise RuntimeError("LLM 未返回有效内容（reasoning 可能占用全部 token）")
            return content
        except (openai.RateLimitError, openai.APITimeoutError, openai.APIConnectionError) as exc:
            last_exc = exc
            wait = 15 * (attempt + 1)
            print(f"  [LLM] 限流/网络错误，{wait}s 后重试（{attempt + 1}/3）")
            time.sleep(wait)
    raise last_exc  # type: ignore[misc]


def parse_json_block(text: str) -> dict | None:
    """从模型输出中提取第一个 JSON 对象（兼容 ```json 围栏与多余文字）。"""
    if not text:
        return None
    match = _JSON_FENCE_RE.search(text)
    if match:
        text = match.group(1)
    start = text.find("{")
    end = text.rfind("}")
    if start == -1 or end == -1 or end <= start:
        return None
    try:
        return json.loads(text[start : end + 1])
    except json.JSONDecodeError:
        return None


def embed_texts(texts: list[str], batch_size: int = 32) -> list[list[float]]:
    """批量调用 bge-m3 嵌入接口，返回与输入顺序一致的向量列表。"""
    settings = get_settings()
    client = _client(settings.embedding_base_url, settings.embedding_api_key)
    vectors: list[list[float]] = []
    for i in range(0, len(texts), batch_size):
        batch = texts[i : i + batch_size]
        resp = client.embeddings.create(model=settings.embedding_model, input=batch)
        vectors.extend(item.embedding for item in resp.data)
    return vectors
