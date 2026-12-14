"""AI 问答接口（SSE 流式）：意图识别 → 混合检索 → 出处卡片 → 流式回答。"""
import asyncio
import json
import time
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import StreamingResponse
from sqlalchemy import bindparam, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import get_current_user, get_current_user_optional, get_db
from app.core.ratelimit import chat_limiter
from app.integrations.mongo import get_mongo_db
from app.integrations.mysql import get_sessionmaker
from app.models.chat import ChatMessage, ChatSession
from app.models.paper import Paper
from app.models.user import User
from app.schemas.chat import ChatFeedback, ChatRequest, HydrateRequest, SessionRename
from app.services.intent.recognizer import recognize_intent
from app.services.llm.answers import (
    compose_compare,
    compose_knowledge_answer,
    compose_locate_answer,
    compose_paper_qa_answer,
    compose_recommend_answer,
)
from app.services.retrieval.search import (
    find_paper_by_title,
    hybrid_search_chunks,
    recommend_papers,
    search_chunks_in_paper,
)

router = APIRouter(tags=["chat"])

CLARIFY_OPTIONS = [
    "帮我找一段内容的出处",
    "推荐某个方向的文献",
    "对比两篇文献",
    "问某篇论文的问题",
]


def _sse(event: str, data: dict) -> str:
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


async def _stream_text(text: str, size: int = 24):
    for i in range(0, len(text), size):
        yield text[i : i + size]
        await asyncio.sleep(0.01)


def _provenance_cards(results: list[dict]) -> list[dict]:
    return [
        {
            "type": "provenance",
            "chunk_id": r["id"],
            "paper_id": r["paper_id"],
            "paper_title": r["paper_title"],
            "section_title": r["section_title"],
            "page_from": r["page_from"],
            "page_to": r["page_to"],
            "content": r["content"][:400],
            "score": round(r["rerank_score"], 4) if r.get("rerank_score") is not None else None,
        }
        for r in results
    ]


@router.post("/chat/stream")
async def chat_stream(
    payload: ChatRequest,
    request: Request,
    user: User | None = Depends(get_current_user_optional),
):
    client_ip = request.client.host if request.client else "unknown"
    chat_limiter.check(f"user:{user.id}" if user is not None else f"ip:{client_ip}")

    async def event_stream():
        session_factory = get_sessionmaker()
        started = time.time()
        session_id: int | None = None
        assistant_text = ""
        intent = "unknown"
        slots: dict = {}
        refs: list = []
        stats: dict = {}
        error_note: str | None = None
        msg_id: int | None = None

        try:
            # 会话 + 历史 + 保存用户消息
            async with session_factory() as db:
                if payload.session_id:
                    session = await db.get(ChatSession, payload.session_id)
                    if session is None:
                        raise RuntimeError("会话不存在")
                    if user is not None and session.user_id not in (None, user.id):
                        raise RuntimeError("无权访问该会话")
                else:
                    session = ChatSession(
                        user_id=user.id if user else None,
                        space_id=payload.space_id if payload.scope == "space" else None,
                        scope=payload.scope,
                        title=payload.message[:50],
                    )
                    db.add(session)
                    await db.flush()
                session_id = session.id
                rows = (
                    await db.execute(
                        text(
                            "SELECT role, content FROM chat_messages "
                            "WHERE session_id=:sid ORDER BY id DESC LIMIT 6"
                        ),
                        {"sid": session_id},
                    )
                ).all()
                history = [{"role": row.role, "content": row.content} for row in reversed(rows)]
                db.add(ChatMessage(session_id=session_id, role="user", content=payload.message))
                await db.commit()

            yield _sse("session", {"session_id": session_id})

            if user is None:
                assistant_text = "请先登录后再使用 AI 问答。"
                async for piece in _stream_text(assistant_text):
                    yield _sse("delta", {"text": piece})
            else:
                # 确定检索范围：个人文献 or 空间共享文献
                owner_ids: tuple[int, ...] = (user.id,)
                if payload.scope == "space" and payload.space_id:
                    from app.models.space import SpaceMember
                    async with session_factory() as scope_db:
                        # 验证成员资格
                        member = await scope_db.scalar(
                            select(SpaceMember).where(
                                SpaceMember.space_id == payload.space_id,
                                SpaceMember.user_id == user.id,
                            )
                        )
                        if member is not None:
                            # 获取空间内文献的所有 owner_id
                            owner_rows = await scope_db.execute(
                                select(Paper.owner_id).where(
                                    Paper.space_id == payload.space_id,
                                    Paper.owner_id.isnot(None),
                                ).distinct()
                            )
                            space_owners = tuple(r for r in owner_rows.scalars() if r)
                            if space_owners:
                                owner_ids = space_owners

                # 详情页「问问这篇论文」带入的论文上下文（校验可见性）
                paper_context: dict | None = None
                if payload.paper_id:
                    async with session_factory() as context_db:
                        selected = await context_db.get(Paper, payload.paper_id)
                    if (
                        selected is not None
                        and selected.status == "online"
                        and selected.owner_id == user.id
                    ):
                        paper_context = {"id": selected.id, "title": selected.title}

                # 1) 意图识别
                yield _sse("status", {"stage": "intent"})
                intent_data = await asyncio.to_thread(
                    recognize_intent, payload.message, history, paper_context
                )
                intent = intent_data["intent"]
                slots = intent_data.get("slots") or {}
                query = intent_data.get("rewritten_query") or payload.message
                yield _sse(
                    "intent",
                    {"intent": intent, "confidence": intent_data.get("confidence", 0)},
                )

                # 2) 按意图分流
                if intent == "locate_passage":
                    yield _sse("status", {"stage": "searching"})
                    # 原文照抄时，必须用原始文本检索（改写后的 query 会让 ES 精确匹配失效）
                    search_query = query
                    if slots.get("is_verbatim"):
                        quoted = slots.get("quoted_text")
                        search_query = (
                            quoted
                            if isinstance(quoted, str) and len(quoted.strip()) >= 15
                            else payload.message
                        )
                    results, stats = await hybrid_search_chunks(
                        search_query,
                        owner_ids=owner_ids,
                        skip_rerank=bool(slots.get("is_verbatim")),
                    )
                    yield _sse("status", {"stage": "answering"})
                    assistant_text = await asyncio.to_thread(
                        compose_locate_answer, payload.message, results
                    )
                    async for piece in _stream_text(assistant_text):
                        yield _sse("delta", {"text": piece})
                    if results:
                        cards = _provenance_cards(results)
                        refs = cards
                        yield _sse("cards", {"items": cards})

                elif intent == "recommend_paper":
                    yield _sse("status", {"stage": "searching"})
                    papers = await recommend_papers(query, owner_ids=owner_ids)
                    stats = {"papers": len(papers)}
                    yield _sse("status", {"stage": "answering"})
                    assistant_text = await asyncio.to_thread(
                        compose_recommend_answer, payload.message, papers
                    )
                    async for piece in _stream_text(assistant_text):
                        yield _sse("delta", {"text": piece})
                    if papers:
                        cards = [{"type": "paper", **p} for p in papers]
                        refs = cards
                        yield _sse("cards", {"items": cards})

                elif intent == "knowledge_qa":
                    # 通用文献知识问答：检索文献库（含用户私有库，若 owner_ids 包含）后带出处回答
                    yield _sse("status", {"stage": "searching"})
                    results, stats = await hybrid_search_chunks(query, owner_ids=owner_ids)
                    yield _sse("status", {"stage": "answering"})
                    assistant_text = await asyncio.to_thread(
                        compose_knowledge_answer, payload.message, results
                    )
                    async for piece in _stream_text(assistant_text):
                        yield _sse("delta", {"text": piece})
                    if results:
                        cards = _provenance_cards(results)
                        refs = cards
                        yield _sse("cards", {"items": cards})

                elif intent == "paper_qa":
                    paper = paper_context
                    question = slots.get("question") or payload.message
                    if paper is None:
                        title_hints = [
                            t
                            for t in (slots.get("paper_titles") or [])
                            if isinstance(t, str) and t.strip()
                        ]
                        if title_hints:
                            paper = await find_paper_by_title(
                                title_hints[0], owner_ids=owner_ids
                            )
                    if paper is None:
                        assistant_text = (
                            "你想问哪篇论文？可以说出论文标题，"
                            "或者先在文献库打开一篇论文再点「问问这篇论文」。"
                        )
                        yield _sse(
                            "clarify", {"question": assistant_text, "options": []}
                        )
                        async for piece in _stream_text(assistant_text):
                            yield _sse("delta", {"text": piece})
                    else:
                        yield _sse("status", {"stage": "searching"})
                        results = await search_chunks_in_paper(
                            query, paper["id"], owner_ids=owner_ids
                        )
                        stats = {"paper_id": paper["id"], "chunks": len(results)}
                        yield _sse("status", {"stage": "answering"})
                        assistant_text = await asyncio.to_thread(
                            compose_paper_qa_answer, question, paper, results
                        )
                        async for piece in _stream_text(assistant_text):
                            yield _sse("delta", {"text": piece})
                        if results:
                            cards = _provenance_cards(results)
                            refs = cards
                            yield _sse("cards", {"items": cards})

                elif intent == "compare_papers":
                    titles = [
                        t for t in (slots.get("paper_titles") or []) if isinstance(t, str) and t.strip()
                    ]
                    found: list[dict] = []
                    for title in titles[:3]:
                        paper = await find_paper_by_title(title, owner_ids=owner_ids)
                        if paper and all(paper["id"] != p["id"] for p in found):
                            found.append(paper)
                        if len(found) == 2:
                            break
                    if len(found) < 2:
                        assistant_text = (
                            "要对比哪两篇论文？请告诉我两篇论文的标题（可以照抄标题或说个大概）。"
                        )
                        yield _sse(
                            "clarify",
                            {"question": assistant_text, "options": []},
                        )
                        async for piece in _stream_text(assistant_text):
                            yield _sse("delta", {"text": piece})
                    else:
                        yield _sse("status", {"stage": "comparing"})
                        table, assistant_text = await asyncio.to_thread(
                            compose_compare, found[0], found[1]
                        )
                        refs = [{"paper_id": found[0]["id"]}, {"paper_id": found[1]["id"]}]
                        if table:
                            yield _sse("table", table)
                        async for piece in _stream_text(assistant_text):
                            yield _sse("delta", {"text": piece})

                else:  # unknown → 澄清
                    assistant_text = (
                        "我还不太确定你想做什么。你可以：① 粘贴一段原文，我帮你找出处；"
                        "② 让我推荐某个方向的文献；③ 对比两篇论文；④ 询问某篇论文的细节。"
                    )
                    yield _sse(
                        "clarify",
                        {"question": assistant_text, "options": CLARIFY_OPTIONS},
                    )
                    async for piece in _stream_text(assistant_text):
                        yield _sse("delta", {"text": piece})

        except Exception as exc:  # noqa: BLE001
            error_note = f"{type(exc).__name__}: {exc}"[:300]
            yield _sse("error", {"message": f"处理失败：{type(exc).__name__}"})
        finally:
            latency_ms = int((time.time() - started) * 1000)
            try:
                async with session_factory() as db:
                    message_row = ChatMessage(
                        session_id=session_id,
                        role="assistant",
                        content=assistant_text,
                        intent=intent,
                        slots=slots,
                        refs=refs,
                        latency_ms=latency_ms,
                    )
                    db.add(message_row)
                    await db.commit()
                    await db.refresh(message_row)
                    msg_id = message_row.id
            except Exception:  # noqa: BLE001
                pass
            try:
                await get_mongo_db()["qa_logs"].insert_one(
                    {
                        "session_id": session_id,
                        "message_id": msg_id,
                        "user_id": user.id if user else None,
                        "intent": intent,
                        "slots": slots,
                        "retrieval": stats,
                        "answer": assistant_text[:2000],
                        "error": error_note,
                        "latency_ms": latency_ms,
                        "created_at": datetime.now(timezone.utc),
                    }
                )
            except Exception:  # noqa: BLE001
                pass
            yield _sse("done", {"message_id": msg_id, "latency_ms": latency_ms})

    response = StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
    return response


@router.get("/chat/sessions")
async def list_chat_sessions(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """当前用户的会话列表（按最近消息排序）。"""
    rows = (
        await db.execute(
            text(
                "SELECT s.id, s.title, s.scope, s.created_at, "
                "(SELECT COUNT(*) FROM chat_messages m WHERE m.session_id=s.id) AS msg_count, "
                "(SELECT MAX(m.id) FROM chat_messages m WHERE m.session_id=s.id) AS last_msg_id, "
                "(SELECT m.content FROM chat_messages m WHERE m.session_id=s.id "
                " ORDER BY m.id DESC LIMIT 1) AS last_message "
                "FROM chat_sessions s WHERE s.user_id=:uid "
                "ORDER BY last_msg_id DESC LIMIT 50"
            ),
            {"uid": user.id},
        )
    ).all()
    return {"items": [dict(row._mapping) for row in rows]}


@router.patch("/chat/sessions/{session_id}")
async def rename_chat_session(
    session_id: int,
    payload: SessionRename,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    session = await db.get(ChatSession, session_id)
    if session is None or session.user_id != user.id:
        raise HTTPException(status_code=404, detail="会话不存在")
    session.title = payload.title.strip()
    await db.commit()
    return {"ok": True}


@router.delete("/chat/sessions/{session_id}")
async def delete_chat_session(
    session_id: int,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    session = await db.get(ChatSession, session_id)
    if session is None or session.user_id != user.id:
        raise HTTPException(status_code=404, detail="会话不存在")
    await db.execute(
        text("DELETE FROM chat_messages WHERE session_id=:sid"), {"sid": session_id}
    )
    await db.delete(session)
    await db.commit()
    return {"ok": True}


@router.get("/chat/sessions/{session_id}/messages")
async def chat_session_messages(
    session_id: int,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    session = await db.get(ChatSession, session_id)
    if session is None or session.user_id != user.id:
        raise HTTPException(status_code=404, detail="会话不存在")
    rows = (
        await db.execute(
            text(
                "SELECT id, role, content, intent, refs, feedback, created_at "
                "FROM chat_messages WHERE session_id=:sid ORDER BY id"
            ),
            {"sid": session_id},
        )
    ).all()
    items: list[dict] = []
    for row in rows:
        item = dict(row._mapping)
        refs_value = item.get("refs")
        if isinstance(refs_value, str):
            try:
                item["refs"] = json.loads(refs_value)
            except (TypeError, ValueError):
                item["refs"] = []
        items.append(item)
    return {"items": items}


@router.post("/chat/messages/{message_id}/feedback")
async def chat_message_feedback(
    message_id: int,
    payload: ChatFeedback,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    row = (
        await db.execute(
            text(
                "SELECT m.id FROM chat_messages m "
                "JOIN chat_sessions s ON s.id = m.session_id "
                "WHERE m.id=:mid AND s.user_id=:uid LIMIT 1"
            ),
            {"mid": message_id, "uid": user.id},
        )
    ).first()
    if row is None:
        raise HTTPException(status_code=404, detail="消息不存在")
    await db.execute(
        text("UPDATE chat_messages SET feedback=:v WHERE id=:mid"),
        {"v": payload.value, "mid": message_id},
    )
    await db.commit()
    return {"ok": True, "feedback": payload.value}


@router.post("/chat/hydrate")
async def hydrate_chat_cards(
    payload: HydrateRequest,
    user: User | None = Depends(get_current_user_optional),
):
    """历史回放：按 chunk_id / paper_id 补全出处卡片与文献推荐卡片。"""
    session_factory = get_sessionmaker()
    chunk_map: dict[str, dict] = {}
    paper_map: dict[str, dict] = {}

    chunk_ids = list(dict.fromkeys(payload.chunk_ids))[:100]
    if chunk_ids:
        stmt = text(
            "SELECT c.id, c.paper_id, c.content, c.page_from, c.page_to, c.section_title, "
            "p.title AS paper_title, p.visibility, p.owner_id "
            "FROM paper_chunks c JOIN papers p ON p.id = c.paper_id "
            "WHERE c.id IN :ids"
        ).bindparams(bindparam("ids", expanding=True))
        async with session_factory() as db:
            rows = (await db.execute(stmt, {"ids": chunk_ids})).all()
        for row in rows:
            if user is None or row.owner_id != user.id:
                continue
            chunk_map[str(row.id)] = {
                "type": "provenance",
                "chunk_id": row.id,
                "paper_id": row.paper_id,
                "paper_title": row.paper_title,
                "section_title": row.section_title,
                "page_from": row.page_from,
                "page_to": row.page_to,
                "content": (row.content or "")[:400],
                "score": None,
            }

    paper_ids = list(dict.fromkeys(payload.paper_ids))[:50]
    if paper_ids:
        stmt = text(
            "SELECT id, title, authors, year, venue, lang, abstract, ai_summary, "
            "visibility, owner_id FROM papers WHERE id IN :ids"
        ).bindparams(bindparam("ids", expanding=True))
        async with session_factory() as db:
            rows = (await db.execute(stmt, {"ids": paper_ids})).all()
        for row in rows:
            if user is None or row.owner_id != user.id:
                continue
            authors = row.authors
            if isinstance(authors, str):
                try:
                    authors = json.loads(authors)
                except (TypeError, ValueError):
                    authors = []
            ai_summary = row.ai_summary
            if isinstance(ai_summary, str):
                try:
                    ai_summary = json.loads(ai_summary)
                except (TypeError, ValueError):
                    ai_summary = None
            summary = ai_summary.get("one_line") if isinstance(ai_summary, dict) else None
            if not summary and row.abstract:
                summary = row.abstract.strip().replace("\n", " ")[:160]
            paper_map[str(row.id)] = {
                "type": "paper",
                "paper_id": row.id,
                "title": row.title,
                "authors": authors or [],
                "year": row.year,
                "venue": row.venue,
                "lang": row.lang,
                "summary": summary,
            }

    return {"chunks": chunk_map, "papers": paper_map}
