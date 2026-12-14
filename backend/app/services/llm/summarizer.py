"""生成论文结构化 AI 摘要（研究问题/方法/贡献/结论/局限/一句话评价）。"""
from app.services.llm.models import chat_json, parse_json_block

SYSTEM = (
    "你是严谨的学术论文分析助手。只输出一个合法的 JSON 对象，"
    "不要输出任何解释、markdown 代码块或其它文字。"
)

FIELDS = ["research_question", "method", "contribution", "conclusion", "limitation", "one_line"]


def build_prompt(title: str, abstract: str | None, excerpt: str) -> str:
    return f"""请基于以下论文内容提取结构化摘要，输出 JSON，字段固定为：
{{
  "research_question": "研究问题（不超过80字）",
  "method": "核心方法（不超过80字）",
  "contribution": "主要贡献（不超过80字）",
  "conclusion": "主要结论（不超过80字）",
  "limitation": "局限性（不超过60字，若未提及填 未提及）",
  "one_line": "一句话评价（不超过40字）"
}}
请使用中文（必要术语可保留英文）。节选中没有的信息填 "未提及"。

论文标题：{title}

摘要：{(abstract or "（无）")[:1500]}

正文节选：
{excerpt[:4000]}"""


def generate_summary(title: str, abstract: str | None, excerpt: str) -> dict | None:
    raw = chat_json(build_prompt(title, abstract, excerpt), SYSTEM, max_tokens=2048)
    data = parse_json_block(raw)
    if not data:
        return None
    return {key: str(data.get(key) or "未提及")[:200] for key in FIELDS}
