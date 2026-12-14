"""问答文本生成：基于检索结果组织回答（不编造，引用标注出处）。"""
from app.services.llm.models import chat_json, parse_json_block

SYSTEM = "你是严谨的学术文献助手。只基于给定的检索内容回答，不要编造任何信息。"

BOLD_HINT = (
    "排版要求：用 Markdown 加粗（**...**）标记关键术语、作者姓名与核心定义，"
    "每段最多 1-2 处，不要整句加粗；引用出处保持原有 [《…》§…, p.x] 格式。\n"
)


def _authors_text(authors, limit: int = 2) -> str:
    names = [a.get("name", "") for a in (authors or [])[:limit] if a.get("name")]
    return "、".join(names) or "未知作者"


def compose_locate_answer(message: str, results: list[dict]) -> str:
    if not results:
        return (
            "我在当前文献库里没有找到足够匹配的内容。可以补充一下：这段内容的主题、"
            "大概年份或作者？也可以让我帮你推荐相关方向的文献。"
        )
    lines = []
    for i, result in enumerate(results[:3], 1):
        lines.append(
            f"{i}. 《{result['paper_title']}》（{_authors_text(result['authors'])}, "
            f"{result.get('year') or '?'}）§{result.get('section_title') or '正文'}, "
            f"p.{result['page_from']}-{result['page_to']}\n   片段：{result['content'][:240]}"
        )
    prompt = f"""用户想找一段内容的出处。用户请求：
{message}

检索命中的候选出处（按相关度排序）：
{chr(10).join(lines)}

请用中文简要回答（不超过 150 字）：
1) 指出最可能的出处，格式：《标题》§章节, p.页码；
2) 若候选与请求明显不符，如实说明并建议补充线索；
3) 结尾提醒“引用前请核对原文”。
{BOLD_HINT}不要编造候选之外的信息。"""
    fallback = (
        f"最可能出自《{results[0]['paper_title']}》"
        f"§{results[0].get('section_title') or '正文'}, "
        f"p.{results[0]['page_from']}-{results[0]['page_to']}。引用前请核对原文。"
    )
    try:
        return chat_json(prompt, SYSTEM, max_tokens=1200, temperature=0.2).strip() or fallback
    except Exception:  # noqa: BLE001
        return fallback


def compose_recommend_answer(message: str, papers: list[dict]) -> str:
    if not papers:
        return "暂时没有找到匹配的文献。可以换个说法，或放宽主题/年份限制试试。"
    lines = [
        f"{i}. 《{p['title']}》（{p.get('year') or '?'}）{p.get('summary') or ''}"
        for i, p in enumerate(papers, 1)
    ]
    prompt = f"""用户希望推荐文献。用户请求：
{message}

候选文献（按相关度排序）：
{chr(10).join(lines)}

请用中文回答（不超过 120 字）：简要说明为什么推荐这几篇（一句话即可），并提示可以点开查看详情或对比其中两篇。
{BOLD_HINT}不要编造候选之外的信息。"""
    try:
        return chat_json(prompt, SYSTEM, max_tokens=900, temperature=0.3).strip() or (
            "为你推荐了以上文献，均来自当前文献库；可以点开卡片查看详情，或让我对比其中两篇。"
        )
    except Exception:  # noqa: BLE001
        return "为你推荐了以上文献，均来自当前文献库；可以点开卡片查看详情，或让我对比其中两篇。"


def compose_paper_qa_answer(question: str, paper: dict, results: list[dict]) -> str:
    if not results:
        return f"在《{paper['title']}》中没有检索到与该问题相关的内容（可能尚未解析完成）。"
    excerpts = "\n".join(
        f"[p.{r['page_from']}-{r['page_to']} §{r.get('section_title') or '正文'}] "
        f"{r['content'][:320]}"
        for r in results
    )
    prompt = f"""论文：《{paper['title']}》
用户问题：{question}

论文相关片段：
{excerpts}

请严格基于上述片段用中文回答（不超过 200 字）。每处关键结论后用 [p.页码] 标注出处；
片段中没有的信息请明确说明“论文中未提及”，不要编造。
{BOLD_HINT}"""
    try:
        return chat_json(prompt, SYSTEM, max_tokens=1200, temperature=0.2).strip() or (
            "相关内容如下，请以原文为准。"
        )
    except Exception:  # noqa: BLE001
        top = results[0]
        return (
            "（AI 生成暂时不可用，先为你展示最相关的原文片段）\n"
            f"[p.{top['page_from']}-{top['page_to']} §{top.get('section_title') or '正文'}] "
            f"{top['content'][:300]}"
        )


def compose_knowledge_answer(question: str, results: list[dict]) -> str:
    """通用文献知识问答：检索文献库片段后组织带出处的回答。"""
    if not results:
        return (
            "文献库中暂时没有找到能回答这个问题的内容。可以换个问法，"
            "或先在「我的文献」中上传相关论文并等待解析完成。"
        )
    excerpts = "\n".join(
        f"[{index}] 《{result['paper_title']}》"
        f"§{result.get('section_title') or '正文'}, "
        f"p.{result['page_from']}-{result['page_to']}：{result['content'][:280]}"
        for index, result in enumerate(results[:4], 1)
    )
    prompt = f"""用户问题：{question}

文献库检索到的相关片段（按相关度排序）：
{excerpts}

请用中文回答（不超过 200 字）：
1) 先给出直接结论；
2) 结论必须基于上述片段，并在句末标注出处，格式 [《论文标题》§章节, p.页码]；
3) 片段中没有的信息不要编造，可说明“现有文献中未找到相关内容”。
{BOLD_HINT}"""
    top = results[0]
    fallback = (
        f"根据文献库中的相关内容：{top['content'][:160]}"
        f"（《{top['paper_title']}》§{top.get('section_title') or '正文'}, "
        f"p.{top['page_from']}-{top['page_to']}）"
    )
    try:
        return chat_json(prompt, SYSTEM, max_tokens=1200, temperature=0.2).strip() or fallback
    except Exception:  # noqa: BLE001
        return fallback


def compose_compare(paper_a: dict, paper_b: dict) -> tuple[dict | None, str]:
    prompt = f"""请对比以下两篇论文，输出 JSON：
{{
  "dimensions": {{
    "研究问题": {{"a": "...", "b": "..."}},
    "核心方法": {{"a": "...", "b": "..."}},
    "数据集": {{"a": "...", "b": "..."}},
    "主要贡献": {{"a": "...", "b": "..."}},
    "局限性": {{"a": "...", "b": "..."}}
  }},
  "same_points": "相同点（不超过 80 字）",
  "diff_points": "不同点（不超过 120 字）"
}}

论文 A：《{paper_a['title']}》
摘要：{(paper_a.get('abstract') or '')[:1200]}
AI 摘要：{paper_a.get('ai_summary') or {}}

论文 B：《{paper_b['title']}》
摘要：{(paper_b.get('abstract') or '')[:1200]}
AI 摘要：{paper_b.get('ai_summary') or {}}

要求：中文输出，信息缺失填“未提及”，只输出 JSON。"""
    try:
        data = parse_json_block(chat_json(prompt, SYSTEM, max_tokens=1800, temperature=0.2))
    except Exception:  # noqa: BLE001
        data = None

    if not data:
        return None, (
            f"两篇论文：《{paper_a['title']}》与《{paper_b['title']}》。"
            "对比详情暂时生成失败，建议直接查看两篇论文的 AI 摘要。"
        )

    table = {
        "paper_a": {"paper_id": paper_a["id"], "title": paper_a["title"]},
        "paper_b": {"paper_id": paper_b["id"], "title": paper_b["title"]},
        "dimensions": data.get("dimensions") or {},
        "same_points": data.get("same_points") or "",
        "diff_points": data.get("diff_points") or "",
    }
    text = (
        f"《{paper_a['title']}》与《{paper_b['title']}》的对比已生成：\n"
        f"- 相同点：{table['same_points']}\n- 不同点：{table['diff_points']}\n"
        "建议结合原文核对具体细节。"
    )
    return table, text
