"""论文元数据启发式：按标题/摘要/关键词猜测公共分类。"""
CATEGORY_RULES = [
    (
        "rag",
        (
            "检索增强",
            "RAG",
            "知识图谱",
            "向量检索",
            "召回",
            "重排序",
            "retrieval-augmented",
            "retrieval augmented",
            "knowledge graph",
            "rerank",
        ),
    ),
    ("agent", ("智能体", "Agent", "多智能体", "工具调用", "agentic", "tool use")),
    (
        "multimodal",
        ("多模态", "视觉", "图像", "视频", "语音", "跨模态", "multimodal", "vision-language"),
    ),
    (
        "evaluation",
        (
            "评测",
            "评估",
            "基准",
            "安全",
            "隐私",
            "对抗",
            "幻觉",
            "benchmark",
            "evaluation",
            "hallucination",
            "safety",
        ),
    ),
    (
        "finetune",
        (
            "微调",
            "对齐",
            "强化学习",
            "指令微调",
            "RLHF",
            "fine-tuning",
            "instruction tuning",
            "alignment",
        ),
    ),
]


def guess_category(text: str) -> str:
    """返回分类 slug；无法判断时返回 misc（综述与其他）。"""
    lowered = (text or "").lower()
    for slug, keywords in CATEGORY_RULES:
        if any(keyword.lower() in lowered for keyword in keywords):
            return slug
    return "misc"
