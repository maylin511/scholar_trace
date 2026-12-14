import asyncio
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app.api import admin as admin_api
from app.api import auth, chat, compare, demo, favorites, health, me, notes, papers, space, tags, uploads
from app.core.config import get_settings
from app.integrations.es import get_es
from app.integrations.milvus import get_milvus
from app.integrations.minio_client import ensure_buckets
from app.integrations.mongo import get_mongo_client
from app.integrations.mysql import get_engine

settings = get_settings()


@asynccontextmanager
async def lifespan(_: FastAPI):
    # 启动时确保 MinIO 桶存在（MinIO 不可用时不阻塞启动）
    try:
        await asyncio.to_thread(ensure_buckets)
    except Exception:
        pass
    yield
    # 优雅关闭各客户端
    try:
        await get_es().close()
    except Exception:
        pass
    try:
        get_milvus().close()
    except Exception:
        pass
    try:
        closer = get_mongo_client().close()
        if hasattr(closer, "__await__"):
            await closer
    except Exception:
        pass
    try:
        await get_engine().dispose()
    except Exception:
        pass


app = FastAPI(
    title=f"{settings.app_name} API",
    version="0.1.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(health.router, prefix="/api")
app.include_router(auth.router, prefix="/api")
app.include_router(auth.me_router, prefix="/api")
app.include_router(papers.router, prefix="/api")
app.include_router(me.router, prefix="/api")
app.include_router(space.router, prefix="/api")
app.include_router(chat.router, prefix="/api")
app.include_router(uploads.router, prefix="/api")
app.include_router(favorites.router, prefix="/api")
app.include_router(compare.router, prefix="/api")
app.include_router(notes.router, prefix="/api")
app.include_router(tags.router, prefix="/api")
app.include_router(admin_api.router, prefix="/api")
app.include_router(demo.router, prefix="/api")


# ─── 静态目录定义 ─────────────────────────────────────────
# 演示文件（PDF 等），无需认证
_DEMO_DIR = Path(__file__).resolve().parent.parent / "data" / "demo"
# 前端 SPA 产出目录（由 `npm run build` 产出）
# main.py 在 backend/app/main.py，parents[2] = 项目根
# 开发模式下 dist 可能不存在，此时跳过（前端走 Vite dev server :5173）
_FRONTEND_DIST = Path(__file__).resolve().parents[2] / "frontend" / "dist"


@app.get("/", include_in_schema=False)
async def root():
    # 生产环境（dist 存在）：返回前端 SPA 入口
    if _FRONTEND_DIST.is_dir() and (_FRONTEND_DIST / "index.html").is_file():
        return FileResponse(str(_FRONTEND_DIST / "index.html"))
    return {"name": settings.app_name, "docs": "/docs"}

# 挂载演示文件静态目录
app.mount("/api/demo/files", StaticFiles(directory=str(_DEMO_DIR)), name="demo-files")

# ─── 生产环境：后端托管前端 SPA ──────────────────────────
if _FRONTEND_DIST.is_dir():
    # 静态资源（JS/CSS/图片等）
    app.mount("/assets", StaticFiles(directory=str(_FRONTEND_DIST / "assets")), name="frontend-assets")
    # 其他根级静态文件（favicon.svg 等）
    for _static_file in _FRONTEND_DIST.iterdir():
        if _static_file.is_file():

            def _make_static_route(fp: Path):
                async def _serve():
                    return FileResponse(str(fp))
                return _serve

            app.get(f"/{_static_file.name}", include_in_schema=False)(_make_static_route(_static_file))

    # SPA 兜底：所有非 /api、非 /assets 路径返回 index.html（前端路由接管）
    _INDEX_HTML = _FRONTEND_DIST / "index.html"

    @app.get("/{full_path:path}", include_in_schema=False)
    async def spa_fallback(full_path: str):
        # /api/* 交给对应路由（404）；/assets/* 已由 mount 处理
        if full_path.startswith("api") or full_path.startswith("assets"):
            from fastapi import HTTPException
            raise HTTPException(status_code=404)
        return FileResponse(str(_INDEX_HTML))
