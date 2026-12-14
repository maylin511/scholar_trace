"""演示接口：为首页文献效果演示提供真实数据，无需登录即可访问。"""
import json
from pathlib import Path

from fastapi import APIRouter

router = APIRouter(prefix="/demo", tags=["demo"])

_DEMO_DIR = Path(__file__).resolve().parent.parent.parent / "data" / "demo"
_DEMO_JSON = _DEMO_DIR / "demo.json"


def _load_demo_data() -> dict:
    """读取 demo.json 配置文件。"""
    with open(_DEMO_JSON, encoding="utf-8") as f:
        return json.load(f)


@router.get("/paper")
async def get_demo_paper() -> dict:
    """返回演示文献的完整元数据 + AI 摘要 + 相似文献推荐。

    无需登录，数据来自 backend/data/demo/demo.json，
    PDF 通过 /api/demo/files/demo.pdf 静态文件提供。
    """
    data = _load_demo_data()
    paper = data.get("paper", {})
    similar = data.get("similar", [])
    return {
        "paper": paper,
        "pdf_url": "/api/demo/files/demo.pdf",
        "similar": similar,
        "is_demo": True,
    }
