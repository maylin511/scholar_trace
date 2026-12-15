# 溯源 ScholarTrace

基于 RAG 的中英双语 AI 文献助手：浏览文献、模糊记忆反查原文出处（页码级溯源）、双文献结构化对比、全文问答。

## 功能一览

| 模块 | 功能 |
|------|------|
| 文献管理 | 上传 PDF → 自动解析 → 切片 → 向量索引 → 全文检索 |
| AI 问答 | 六类意图识别 + 页码级出处卡片 + 历史会话 |
| 模糊溯源 | 输入模糊记忆片段，反查原文出处（哪篇文献、哪一页） |
| 双文献对比 | 选择两篇文献，AI 生成结构化异同对比 |
| 文献笔记 | 私密笔记 |
| 课题空间 | 多人共享文献库，支持投稿 → 审核闭环 |
| 管理后台 | 看板 / 文献 CRUD / 审核 / 日志 / 索引重建 / 配置 |
| 移动端适配 | 响应式布局 |

## 目录结构

```
scholar-trace/
├── docs/                  # 数据模型与架构设计
├── backend/               # FastAPI 后端
│   ├── app/
│   │   ├── api/           # 路由（auth/papers/chat/notes/admin…）
│   │   ├── core/          # 配置、鉴权、依赖
│   │   ├── integrations/  # MySQL/Milvus/ES/Mongo/MinIO 客户端
│   │   ├── models/        # SQLAlchemy 模型
│   │   ├── schemas/       # Pydantic 模型
│   │   ├── worker/        # PDF 解析 worker
│   │   └── main.py        # FastAPI 入口（生产环境同时托管前端 SPA）
│   ├── scripts/           # 初始化脚本（MySQL 建表 / ES 索引 / Milvus 集合）
│   ├── Dockerfile
│   └── requirements.txt
├── frontend/              # Vue3 + Vite 前端
│   ├── src/
│   │   ├── api/           # Axios API 封装
│   │   ├── views/         # 页面组件
│   │   ├── components/    # 通用组件
│   │   ├── stores/        # Pinia 状态管理
│   │   └── router/        # Vue Router
│   ├── vite.config.ts
│   └── package.json
├── docker/                # Docker Compose
│   ├── docker-compose.yml       # 开发环境
│   ├── docker-compose.prod.yml  # 生产环境（2GB 内存优化）
│   ├── nginx/scholartrace.conf  # Nginx 反向代理配置
│   └── start.sh                 # 开发环境启动脚本
├── deploy.sh              # 生产环境一键部署脚本
├── .env.example           # 开发配置模板
├── .env.production        # 生产配置模板
├── .gitignore
├── .dockerignore
├── LICENSE
└── README.md
```

## 技术栈

| 层 | 选型 |
|---|---|
| 前端 | Vue3 + Vite + TypeScript + Pinia + Tailwind CSS + pdf.js；管理端 Element Plus |
| 后端 | FastAPI + Uvicorn + SQLAlchemy 2.0 (async) + Pydantic v2 |
| 关系库 | MySQL 8，库名 `scholar_trace` |
| 向量库 | Milvus，集合 `chunk_vectors` / `paper_summary_vectors` |
| 全文检索 | Elasticsearch + analysis-ik 中文分词 |
| 文档库 | MongoDB，集合 `parse_results` / `qa_logs` |
| 对象存储 | MinIO，桶 `scholar-pdfs` / `scholar-covers` / `scholar-avatars` |
| PDF 解析 | MinerU API |
| 模型 | LLM（OpenAI 兼容）+ bge-m3（1024 维）+ bge-reranker-v2-m3 |
| 异步任务 | MySQL `parse_jobs` 表 + asyncio worker（不引入 Redis/Celery） |

## 快速开始

### 前置条件

- [Docker](https://docs.docker.com/get-docker/) + Docker Compose
- [Node.js](https://nodejs.org/) 18+（用于构建前端）
- 外部 API Key（LLM / Embedding / Rerank / MinerU）

### 服务器部署（推荐）

适用于云服务器（阿里云 / 腾讯云 / AWS 等），支持 2核 2GB 低配环境：

```bash
# 1. 克隆项目
git clone https://github.com/<your-username>/scholar-trace.git
cd scholar-trace

# 2. 配置环境变量
cp .env.production .env
# 编辑 .env，填写标注 ★必填★ 的项（API Key、数据库密码）

# 3. 一键部署
bash deploy.sh

#### 可能出的错误
#1 服务器没有装 Node.js
curl -fsSL https://deb.nodesource.com/setup_22.x | sudo -E bash -
sudo apt-get install -y nodejs
node -v && npm -v

#2 需要手动创建 swap 的方法
sudo fallocate -l 4G /swapfile
sudo chmod 600 /swapfile
sudo mkswap /swapfile
sudo swapon /swapfile
free -h                       # Swap 行应显示 4.0Gi
```

部署脚本会自动完成：安装 Docker → 创建 4GB Swap → 构建前端 → 构建后端镜像 → 启动数据服务 → 初始化索引 → 创建账号 → 启动应用。

部署完成后访问 `http://<服务器IP>:8000`，后端同时托管前端 SPA，无需 nginx。

> **2GB 内存说明**：已针对低配服务器做了内存极限压缩（ES 256MB / MySQL 128MB / MongoDB 0.1GB），并配置 4GB Swap 兜底。适合演示和低并发使用，高并发场景建议升级到 4GB+。

### 本地开发

```bash
# 终端 1：启动数据服务
cd docker && docker compose up -d mysql etcd milvus-minio-internal milvus elasticsearch mongodb minio

# 终端 2：启动后端
cd backend && source .venv/bin/activate && uvicorn app.main:app --reload --port 8000

# 终端 3：启动解析 Worker
cd backend && source .venv/bin/activate && python -m app.worker.parse_worker

# 终端 4：启动前端 dev server
cd frontend && npm install && npm run dev
# 访问 http://localhost:5173（Vite 代理 /api → :8000）
```

## 默认账号

| 用户名 | 密码 | 角色 |
|--------|------|------|
| admin | admin123456 | 管理员 |
| demo | demo123456 | 演示读者 |

## 文档

- [部署指南](docs/deploy.md) — 服务器部署、域名 + HTTPS、Nginx 配置
- [数据模型与架构设计](docs/data-model.md)

## License

[MIT](LICENSE)
