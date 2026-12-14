"""从 MinerU content_list 首页文本块中启发式提取作者与单位。

面向常见中英文论文版式：
- 标题块之后通常是「作者行」，再之后是「单位行」；
- 作者与单位也可能合并在一块（如 "A1 B2 (大学 学院)" 或 "A1 B2 1大学 2研究所"）；
- 提取失败返回空字符串，调用方保持原值即可。
"""
import re

_INST_HINTS = (
    "大学",
    "学院",
    "研究所",
    "研究院",
    "实验室",
    "重点实验室",
    "系",
    "医院",
    "中心",
    "university",
    "institute",
    "department",
    "college",
    "school",
    "laboratory",
    "lab",
    "academy",
    "center",
    "centre",
)
_EMAIL_RE = re.compile(r"[\w.+-]+@\s*[\w.-]+")
_EMAIL_LABEL_RE = re.compile(r"\bemail\s*[:：]?\s*", re.IGNORECASE)
_TAG_RE = re.compile(r"<[^>]{1,30}>")
# 姓名后粘连的角标数字：张三1 / Smith2
_SUP_DIGIT_RE = re.compile(r"(?<=[A-Za-z一-鿿])\d{1,2}\b")
# 分隔符后的角标：、2 / ,3
_SEP_DIGIT_RE = re.compile(r"[、,，]\s*\d{1,2}\b")
# 单位前的编号：（1． / 1. / [2]
_AFF_NUM_RE = re.compile(r"[（(［\[]?\s*\d{1,2}\s*[．.、)）］\]]\s*")
_STOP_HEADS = (
    "摘要",
    "Abstract",
    "ABSTRACT",
    "关键词",
    "关键字",
    "Keywords",
    "KEYWORDS",
    "Key words",
    "中图分类号",
    "文献标志码",
    "DOI",
)


def _clean(text: str) -> str:
    text = _TAG_RE.sub("", text or "")
    return re.sub(r"\s+", " ", text).strip()


def _clean_authors(text: str) -> str:
    text = _EMAIL_RE.sub("", text)
    text = _EMAIL_LABEL_RE.sub("", text)
    text = _SUP_DIGIT_RE.sub("", text)
    text = _SEP_DIGIT_RE.sub("", text)
    text = re.sub(r"\s+", " ", text)
    return text.strip(" ,，、;；:：()（）")


def _clean_affiliation(text: str) -> str:
    text = _EMAIL_RE.sub("", text)
    text = _EMAIL_LABEL_RE.sub("", text)
    text = re.sub(r"\(\s*\)", "", text)
    text = _AFF_NUM_RE.sub("", text)
    text = re.sub(r"^\d{1,2}\s*", "", text)
    text = re.sub(r"\s+", " ", text)
    return text.strip(" ,，、;；:：()（）．.］】")


def _first_inst_pos(text: str) -> int:
    lower = text.lower()
    positions = [lower.find(hint) for hint in _INST_HINTS if lower.find(hint) >= 0]
    return min(positions) if positions else -1


def extract_front_matter(content_list: list[dict]) -> dict:
    """返回 {"authors": str, "affiliation": str}（可能为空字符串）。"""
    page0: list[dict] = []
    for item in content_list or []:
        if item.get("type") != "text":
            continue
        if int(item.get("page_idx", 0) or 0) != 0:
            continue
        text = _clean(item.get("text"))
        if not text:
            continue
        page0.append({"text": text, "level": item.get("text_level")})

    if not page0:
        return {"authors": "", "affiliation": ""}

    title_idx = 0
    for index, block in enumerate(page0[:4]):
        if block["level"] in (1, 2):
            title_idx = index
            break

    authors = ""
    affiliation = ""
    for block in page0[title_idx + 1 : title_idx + 8]:
        text = block["text"]
        if any(hint in text[:20] for hint in _STOP_HEADS):
            break
        if len(text) > 400:
            continue

        inst_pos = _first_inst_pos(text)
        paren_candidates = [pos for pos in (text.find("("), text.find("（")) if pos >= 0]
        paren_pos = min(paren_candidates) if paren_candidates else -1

        if not authors:
            # 优先按括号切分（如 "作者1 作者2 ( 单位 城市)"），
            # 再退回按机构关键词位置切分（如 "A1 B2 1University..."）
            if paren_pos >= 2 and (inst_pos == -1 or inst_pos > paren_pos):
                authors = _clean_authors(text[:paren_pos])
                if not affiliation:
                    affiliation = _clean_affiliation(text[paren_pos:])
            elif inst_pos > 2:
                authors = _clean_authors(text[:inst_pos])
                if not affiliation:
                    affiliation = _clean_affiliation(text[inst_pos:])
            else:
                authors = _clean_authors(text)
        elif not affiliation and inst_pos >= 0:
            affiliation = _clean_affiliation(text)
        if authors and affiliation:
            break

    return {"authors": authors, "affiliation": affiliation}


# 作者姓名拆分
_AUTHOR_SEP_RE = re.compile(r"[,，;；、]\s*|\s{2,}")
# 中文人名：2-4 个汉字（含间隔号 ·）
_CJK_NAME_RE = re.compile(r"^[\u4e00-\u9fff·]{2,4}$")
# 英文人名：含空格的 First Last 格式
_EN_NAME_RE = re.compile(r"^[A-Za-z][A-Za-z.\- ]{2,}$")


def split_authors(authors_str: str) -> list[str]:
    """把提取到的作者字符串拆分为独立姓名列表。

    兼容：
    - 英文逗号/分号分隔："Ali Naseh, Yuefeng Peng"
    - 中文逗号/顿号分隔："张三，李四、王五"
    - 空格分隔的中文名："马建红 张少光 曹文斌"
    """
    if not authors_str or not authors_str.strip():
        return []

    text = re.sub(r"\s+", " ", authors_str).strip()

    # 先按显式分隔符拆（逗号/分号/顿号）
    parts = re.split(r"[,，;；、]\s*", text)
    parts = [re.sub(r"\d{1,2}$", "", p).strip() for p in parts if p.strip()]

    # 如果只有 1 个 part 且含空格，尝试按空格拆分中文人名
    if len(parts) == 1 and " " in parts[0]:
        single = parts[0]
        cjk_chars = len(re.findall(r"[\u4e00-\u9fff]", single))
        non_space_len = len(single.replace(" ", "").replace("·", ""))
        # 纯中文 + 空格分隔 → 按空格拆
        if cjk_chars == non_space_len and cjk_chars >= 4:
            space_parts = [p.strip() for p in single.split(" ") if p.strip()]
            # 验证每段是 2-4 字中文人名
            if all(_CJK_NAME_RE.match(p) for p in space_parts):
                parts = space_parts
        # 英文多词名 "Ali Naseh Yuefeng Peng" — 难以可靠拆分，保持原样

    # 清理：去掉单字（太短不可能是姓名）和过长的
    result = []
    for p in parts:
        p = p.strip(" .·")
        if len(p) >= 2 and len(p) <= 60:
            result.append(p)
    return result
