"""意图识别与槽位抽取（LLM 结构化输出）。"""
from app.services.llm.models import chat_json, parse_json_block

INTENTS = {
    "locate_passage",
    "recommend_paper",
    "paper_qa",
    "compare_papers",
    "knowledge_qa",
    "unknown",
}

SYSTEM = """你是「溯源 ScholarTrace」学术文献助手的意图识别器。根据用户消息和对话上下文判断意图并抽取槽位，只输出一个 JSON 对象。

意图类型：
- locate_passage：用户想找一段内容的出处（粘贴原文，或描述模糊记忆）。
- recommend_paper：用户想找某个方向/主题/年份的文献（推荐）。
- paper_qa：用户针对某一篇具体论文提问，且能确定是哪篇论文（提到了标题，或上下文中已确定）。
- compare_papers：用户想对比两篇论文的异同。
- knowledge_qa：用户提出可在文献库中检索到答案的通用学术问题（概念定义、方法、现状、综述类提问，例如“核心专利是什么”“有哪些识别方法”），且不针对某一篇具体论文、也没有粘贴原文。
- unknown：无法判断（如寒暄、与学术无关）。

输出 JSON：
{
  "intent": "locate_passage|recommend_paper|paper_qa|compare_papers|knowledge_qa|unknown",
  "confidence": 0.0-1.0,
  "slots": {
    "quoted_text": "原文照抄的内容，否则 null",
    "is_verbatim": false,
    "topic_hint": "主题/方向线索或 null",
    "year_hint": "年份线索或 null",
    "paper_titles": ["用户在当前消息中提到的论文标题，可为空数组"],
    "question": "paper_qa / knowledge_qa 的具体问题或 null"
  },
  "rewritten_query": "用于检索的改写查询（可中可英）"
}

判定规则：
- 消息中出现成段引文（≥15 字、像正文）→ locate_passage，is_verbatim=true。
- “我记得有篇…”“想找某段话的出处”→ locate_passage，is_verbatim=false。
- “推荐/找一些关于X的论文”→ recommend_paper。
- “对比/比较 A 和 B”→ compare_papers（paper_titles 中列出两篇标题）。
- 针对“这篇/该论文/上文提到的论文”提问→ paper_qa。
- 未指定论文、未粘贴原文，但问题可以依靠文献库回答（“什么是…”“有哪些方法/研究现状”等）→ knowledge_qa。
- 寒暄或无法判断→ unknown。

重要：历史对话只用于理解代词指代（“这篇”“它”“该方法”）。
如果当前消息是一个新的独立问题，必须按当前问题判断意图，不要因为历史中讨论过某篇论文
就默认 paper_qa 或把检索限定在那篇论文；paper_titles 只从当前消息中提取。
用户输入可能有错别字或口语化表达，请理解真实意图（例如“核心专利设什么”应按
“核心专利是什么”理解为 knowledge_qa），并在 rewritten_query 中给出纠正错别字后的规范化检索查询。
只输出 JSON，不要输出其它内容。"""


def recognize_intent(
    message: str,
    history: list[dict] | None = None,
    paper_context: dict | None = None,
) -> dict:
    context_lines: list[str] = []
    for item in (history or [])[-6:]:
        role = "用户" if item.get("role") == "user" else "助手"
        content = (item.get("content") or "").replace("\n", " ")[:200]
        context_lines.append(f"{role}: {content}")
    context = "\n".join(context_lines) or "（无）"

    paper_note = ""
    if paper_context:
        paper_note = (
            f"\n用户当前已选中论文：《{paper_context.get('title', '')}》"
            f"(id={paper_context.get('id', '')})。"
            "若用户的问题针对这篇论文（如“这篇论文…”“它用了什么方法”），"
            "意图应为 paper_qa。\n"
        )

    prompt = f"""对话上下文：
{context}
{paper_note}
用户最新消息：
{message}

请输出意图 JSON。"""

    try:
        raw = chat_json(prompt, SYSTEM, max_tokens=1200, temperature=0.1)
        data = parse_json_block(raw) or {}
    except Exception:  # noqa: BLE001
        data = {}

    intent = data.get("intent")
    if intent not in INTENTS:
        intent = "unknown"
    slots = data.get("slots") or {}
    if not isinstance(slots, dict):
        slots = {}

    return {
        "intent": intent,
        "confidence": float(data.get("confidence") or 0.0),
        "slots": slots,
        "rewritten_query": data.get("rewritten_query") or message,
    }
