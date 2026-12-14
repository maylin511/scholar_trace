# ScholarTrace 后端镜像
# 用法（由 docker/docker-compose.yml 编排，不要单独 build）：
#   cd docker && docker compose build backend && docker compose up -d backend
#
# 构建上下文为项目根目录（docker-compose.yml 中 context: .. ），
# 这样可以同时拷贝 backend/app 和 frontend/dist。
FROM python:3.12-slim

# pymupdf 需要的运行时库；curl 用于容器内健康检查
RUN apt-get update && apt-get install -y --no-install-recommends \
        libglib2.0-0 libsm6 libxrender1 libxext6 libgl1 curl \
    && rm -rf /var/lib/apt/lists/*

ENV PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app

# 先装依赖（利用层缓存：requirements 变了才重装）
COPY backend/requirements.txt /app/requirements.txt
RUN pip install -r requirements.txt

# 拷贝应用代码
COPY backend/app /app/app
COPY backend/scripts /app/scripts

# 拷贝前端构建产物（生产环境由后端托管 SPA）
# 需先在宿主机执行 `cd frontend && npm run build` 产出 dist/
COPY frontend/dist /app/frontend/dist

# config.py 用 parents[3] 定位项目根；容器内 /app 即项目根，
# 所以 .env 放在 /app/.env（由 compose 挂载或 COPY）
EXPOSE 8000

# 默认起 uvicorn；worker 由 compose 用相同镜像 + 覆盖 command 启动
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
