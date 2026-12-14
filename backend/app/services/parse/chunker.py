"""将 MinerU content_list.json 切成带页码/章节的 chunk。

页码从 MinerU 的 page_idx（0-based）转为 1-based；
标题块（text_level 1-3）只作为章节标记，不进入正文。
中英混合：按 token 估算切分（CJK 字符≈1 token，其它≈4 字符/token）。
"""
import re

_CJK_RE = re.compile(r"[一-鿿]")
_SENT_SPLIT_RE = re.compile(r"(?<=[。！？.!?])\s+")

MAX_TOKENS = 512
OVERLAP_TOKENS = 80
MAX_BLOCK_TOKENS = 400

_TAG_RE = re.compile(r"<[^>]{1,30}>")


def _strip_tags(text: str) -> str:
    """去掉 PDF 解析残留的内联标签（如 <sub>。</sub>）。"""
    return _TAG_RE.sub("", text or "")

_ABSTRACT_ZH_RE = re.compile(
    r"摘\s*要[\s:：]*?(.{40,}?)(?:\s*关\s*键\s*词|\s*关键字|\s*中图分类号|\s*Abstract|\s*ABSTRACT)",
    re.S,
)
_ABSTRACT_EN_RE = re.compile(
    r"(?:Abstract|ABSTRACT)[\s:：—\-]*?(.{40,}?)(?:\s*(?:Index Terms|Keywords|KEYWORDS|1\s+[A-Z]|I\.\s+[A-Z])|$)",
    re.S,
)


def extract_abstract(chunks: list[dict], max_chars: int = 2500) -> str | None:
    """从前几个 chunk 中提取论文自身的摘要（中英文均可）。"""
    text = _strip_tags("\n".join(chunk["content"] for chunk in chunks[:6]))
    for pattern in (_ABSTRACT_ZH_RE, _ABSTRACT_EN_RE):
        match = pattern.search(text)
        if not match:
            continue
        abstract = re.sub(r"\s+", " ", match.group(1)).strip(" .。:：;；")
        # 去掉 PDF 排版残留的前导符号（如 】, ], 】)
        abstract = abstract.lstrip("】】〕〉》」』])\"'“”，,、")
        if len(abstract) >= 40:
            return abstract[:max_chars]
    return None


_ABSTRACT_HEAD_RE = re.compile(
    r"^\s*(?:【\s*摘\s*要\s*】|［\s*摘\s*要\s*］|摘\s*要|Abstract|ABSTRACT)[\s:：—\-]*",
    re.IGNORECASE,
)
_ABSTRACT_STOP_RE = re.compile(
    r"关\s*键\s*词|关键字|Key\s*words?|KEYWORDS|Index\s*Terms|中图分类号|DOI|文献标志码",
    re.IGNORECASE,
)


def extract_abstract_from_content_list(
    content_list: list[dict], max_chars: int = 2500
) -> str | None:
    """按 MinerU 块结构提取摘要。

    兼容三种版式：
    - 摘要标题单独成块（如 "Abstract" 标题 + 下一块正文）；
    - 标题与正文同块（如 "【摘要】 正文…" / "摘 要 正文…"）；
    - 英文 "Abstract：正文…"。
    """
    texts: list[dict] = []
    for item in content_list or []:
        if item.get("type") != "text":
            continue
        text = _strip_tags((item.get("text") or "").strip())
        if not text:
            continue
        texts.append({"text": text, "level": item.get("text_level")})
        if len(texts) >= 30:
            break

    for index, block in enumerate(texts):
        text = re.sub(r"\s+", " ", block["text"]).strip()
        match = _ABSTRACT_HEAD_RE.match(text)
        if not match:
            continue
        remainder = text[match.end() :].strip()
        if len(remainder) < 10:  # 标题块单独存在 → 取下一块正文
            if index + 1 >= len(texts):
                continue
            remainder = re.sub(r"\s+", " ", texts[index + 1]["text"]).strip()
        stop = _ABSTRACT_STOP_RE.search(remainder)
        if stop:
            remainder = remainder[: stop.start()]
        abstract = remainder.strip(" .。:：;；】〕»])\"'“”，,、")
        if len(abstract) >= 40:
            return abstract[:max_chars]
    return None


def estimate_tokens(text: str) -> int:
    cjk = len(_CJK_RE.findall(text))
    other = max(0, len(text) - cjk)
    return cjk + max(1, other // 4)


# ---------- 关键词 / DOI / 页眉信息提取 ----------

_KEYWORDS_HEAD_RE = re.compile(
    r"^\s*(?:关\s*键\s*词|关键字|Key\s*words?|KEYWORDS|Index\s*Terms)"
    r"[\s:：—\-]*",
    re.IGNORECASE,
)
# DOI 标准格式 10.xxxx/yyy；允许中间有空格（PDF 排版残留），后续会清理
# 匹配 10. + 4-9位数字 + / + 至少一个字符，然后贪婪到行尾或中文/停止词
_DOI_PREFIX_RE = re.compile(r"10\s*\.\s*\d{4,9}\s*/", re.IGNORECASE)
# DOI 后面允许的字符（含空格、字母、数字、标点、全角连字符），遇到中文或换行则停
_DOI_TAIL_CHARS = re.compile(r"[A-Za-z0-9\s.＿_\-－—‐/;:()（）\d]+")
# 页眉中常见的期刊/会议标识
_JOURNAL_HINTS = (
    "Journal", "Proceedings", "Conference", "IEEE", "ACM", "Nature",
    "Science", "Elsevier", "Springer", "Wiley", "MDPI", "arXiv",
    "学报", "期刊", "会议", "论文集",
)
# 年份正则：19xx / 20xx
_YEAR_RE = re.compile(r"\b(19[5-9]\d|20[0-4]\d|2025)\b")
# 卷期号：Vol. xx / No. xx / 第x卷 / 第x期
_VOL_RE = re.compile(r"(?:Vol\.?\s*\d+|No\.?\s*\d+|第\s*\d+\s*卷|第\s*\d+\s*期)", re.IGNORECASE)


def extract_keywords_from_content_list(content_list: list[dict]) -> list[str] | None:
    """从 MinerU content_list 中提取关键词列表（中英文均可）。

    兼容两种版式：
    - "关键词：xxx；yyy；zzz" 标题与正文同块
    - "Keywords" 单独标题块 + 下一块正文
    """
    texts: list[str] = []
    for item in content_list or []:
        if item.get("type") != "text":
            continue
        text = _strip_tags((item.get("text") or "").strip())
        if text:
            texts.append(re.sub(r"\s+", " ", text))
        if len(texts) >= 30:
            break

    for index, text in enumerate(texts):
        match = _KEYWORDS_HEAD_RE.match(text)
        if not match:
            continue
        remainder = text[match.end():].strip()
        if len(remainder) < 2 and index + 1 < len(texts):
            remainder = texts[index + 1].strip()
        if not remainder:
            continue
        # 按中英文分隔符拆分
        parts = re.split(r"[；;,，、]\s*", remainder)
        keywords = [p.strip(" .。:：;；") for p in parts if p.strip(" .。:：;；")]
        # 去掉过长的（可能是误匹配到正文）
        keywords = [k for k in keywords if len(k) <= 60]
        if keywords:
            return keywords[:20]
    return None


def _find_doi_in_text(text: str) -> str | None:
    """从文本中提取 DOI，兼容 PDF 排版残留的空格和全角字符。"""
    match = _DOI_PREFIX_RE.search(text)
    if not match:
        return None
    # 从 DOI 前缀开始，贪心匹配后续合法字符
    start = match.start()
    tail = _DOI_TAIL_CHARS.match(text, match.end())
    raw = text[start : (tail.end() if tail else match.end())]
    # 清理空格和全角字符
    doi = raw.replace(" ", "")
    doi = doi.replace("－", "-").replace("—", "-").replace("‐", "-")
    doi = doi.rstrip(".,;)")
    # 基本校验：至少有 10.xxxx/ + 一个字符
    if len(doi) > 12:
        return doi
    return None


def extract_doi_from_content_list(content_list: list[dict]) -> str | None:
    """从首页文本块中提取 DOI。

    兼容 PDF 排版残留（DOI 中间出现空格、全角连字符等）。
    """
    for item in content_list or []:
        if item.get("type") != "text":
            continue
        if int(item.get("page_idx", 0) or 0) > 1:
            break
        text = _strip_tags(item.get("text") or "")
        doi = _find_doi_in_text(text)
        if doi:
            return doi
    return None


def extract_header_info(content_list: list[dict]) -> dict:
    """从首页标题上方的文本块中提取期刊/年份/卷期信息。

    很多正式发表的论文在标题上方有页眉区域，包含：
    - 期刊名（如 "Article"、"IEEE Trans. on ..."）
    - DOI
    - 卷期号（Vol. xx, No. xx）
    - 出版年份
    - ISSN / 文章编号

    返回 {"venue": str, "year": int|None, "doi": str|None}。
    """
    page0: list[dict] = []
    for item in content_list or []:
        if item.get("type") != "text":
            continue
        if int(item.get("page_idx", 0) or 0) != 0:
            break
        text = _strip_tags((item.get("text") or "").strip())
        if text:
            page0.append({"text": text, "level": item.get("text_level")})
        if len(page0) >= 10:
            break

    # 找到标题块位置
    title_idx = 0
    for i, block in enumerate(page0[:6]):
        if block["level"] in (1, 2):
            title_idx = i
            break

    # 标题上方的所有块
    header_blocks = page0[:title_idx] if title_idx > 0 else []

    result = {"venue": "", "year": None, "doi": None}

    for block in header_blocks:
        text = block["text"]

        # DOI
        if not result["doi"]:
            doi = _find_doi_in_text(text)
            if doi:
                result["doi"] = doi

        # 年份
        if not result["year"]:
            match = _YEAR_RE.search(text)
            if match:
                result["year"] = int(match.group(1))

        # 期刊/会议名（含有期刊标识词的块）
        if not result["venue"]:
            clean = text.strip()
            if any(hint.lower() in clean.lower() for hint in _JOURNAL_HINTS) and len(clean) <= 200:
                result["venue"] = clean

    return result


def _split_long_block(text: str, max_tokens: int = MAX_BLOCK_TOKENS) -> list[str]:
    if estimate_tokens(text) <= max_tokens:
        return [text]
    pieces: list[str] = []
    buf = ""
    for sentence in _SENT_SPLIT_RE.split(text):
        if not sentence:
            continue
        candidate = f"{buf} {sentence}".strip() if buf else sentence
        if buf and estimate_tokens(candidate) > max_tokens:
            pieces.append(buf.strip())
            buf = sentence
        else:
            buf = candidate
    if buf.strip():
        pieces.append(buf.strip())
    return pieces or [text]


def build_chunks(content_list: list[dict]) -> list[dict]:
    """返回 [{content, page_from, page_to, section_title, token_len}]。"""
    blocks: list[dict] = []
    current_section: str | None = None

    for item in content_list or []:
        if item.get("type") != "text":
            continue
        text = _strip_tags((item.get("text") or "")).strip()
        if not text:
            continue
        page = int(item.get("page_idx", 0) or 0)
        level = item.get("text_level")
        if level in (1, 2, 3):
            current_section = text[:200]
            continue
        for piece in _split_long_block(text):
            blocks.append({"text": piece, "page": page, "section": current_section})

    chunks: list[dict] = []
    buf_texts: list[str] = []
    buf_pages: list[int] = []
    buf_section: str | None = None
    buf_tokens = 0

    def emit(keep_overlap: bool) -> None:
        nonlocal buf_texts, buf_pages, buf_tokens
        content = "\n".join(buf_texts).strip()
        if content:
            chunks.append(
                {
                    "content": content,
                    "page_from": min(buf_pages) + 1,
                    "page_to": max(buf_pages) + 1,
                    "section_title": buf_section,
                    "token_len": estimate_tokens(content),
                }
            )
        if not keep_overlap:
            buf_texts, buf_pages, buf_tokens = [], [], 0
            return
        # 保留尾部作为下一 chunk 的重叠上下文
        tail_texts: list[str] = []
        tail_pages: list[int] = []
        tail_tokens = 0
        for text, page in zip(reversed(buf_texts), reversed(buf_pages)):
            tokens = estimate_tokens(text)
            if tail_tokens + tokens > OVERLAP_TOKENS:
                break
            tail_texts.insert(0, text)
            tail_pages.insert(0, page)
            tail_tokens += tokens
        buf_texts, buf_pages, buf_tokens = tail_texts, tail_pages, tail_tokens

    for block in blocks:
        if block["section"] != buf_section and buf_texts:
            emit(keep_overlap=False)
        buf_section = block["section"]
        buf_texts.append(block["text"])
        buf_pages.append(block["page"])
        buf_tokens += estimate_tokens(block["text"])
        if buf_tokens >= MAX_TOKENS:
            emit(keep_overlap=True)

    if buf_texts:
        emit(keep_overlap=False)

    return chunks
