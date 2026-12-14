# 后端（FastAPI）

## 快速开始

1. Python 3.11+，创建虚拟环境：

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

2. 复制配置并填写（在项目根目录）：

```bash
cp ../.env.example ../.env
# 编辑 ../.env：MySQL 连接信息必填；MinIO / ES / Milvus 账号视你的部署而定
```

3. 初始化存储（按顺序）：

```bash
# 3.1 MySQL 建库建表
mysql -u root -p < scripts/init_mysql.sql

# 3.2 Elasticsearch 建索引（前置：ES 已安装 analysis-ik 插件，版本与 ES 一致）
python scripts/init_es.py

# 3.3 Milvus 建集合
python scripts/init_milvus.py

# 3.4 MinIO 建桶（复用 milvus-minio，只建独立桶）
python scripts/init_minio.py
```

4. 启动：

```bash
uvicorn app.main:app --reload --port 8000
```

5. 自检（返回各依赖连通状态）：

```
GET http://localhost:8000/api/health/deps
```

## 初始管理员（可选）

```bash
python scripts/seed_admin.py --username admin --password '你的密码'
# 不传 --password 会生成随机密码并打印；--force 可重置已存在账号
```

## 演示账号（登录页「使用演示账号体验」用）

```bash
python scripts/seed_demo.py --force
# 默认 demo / demo123456，昵称「演示读者」；会补一条私密演示笔记
```

## 账号接口

| 方法 | 路径 | 说明 |
|---|---|---|
| POST | /api/auth/register | 注册并自动登录（可选 `nickname`；写 HttpOnly Cookie） |
| POST | /api/auth/login | 登录 |
| POST | /api/auth/logout | 登出（清除 Cookie） |
| POST | /api/auth/change-password | 修改密码（校验旧密码） |
| GET | /api/me | 当前登录用户（昵称/一句话介绍/头像预签名地址） |
| PATCH | /api/me/profile | 修改昵称与一句话介绍 `{nickname?, bio?}` |
| POST | /api/me/avatar | 上传头像（≤2MB，PNG/JPG/WEBP） |

## 种子数据（英文篇）

```bash
python scripts/seed_categories.py   # 初始化分类
python scripts/fetch_arxiv.py       # 约 60 篇英文（arXiv，内置限速）
python scripts/import_papers.py     # PDF/封面 → MinIO，写 papers + parse_jobs
```

## 文献接口

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | /api/categories | 分类列表 |
| GET | /api/papers | 列表（scope=public\|mine / category / chunk_status / year_from / year_to / lang / keyword / page / size / sort；mine 需登录） |
| GET | /api/papers/{id} | 详情（浏览数 +1；登录时返回 is_favorited） |
| GET | /api/papers/{id}/similar | 相似文献（摘要向量 Top-N，默认 4） |
| GET | /api/papers/{id}/pdf-url | PDF 短时效预签名 URL |
| POST/DELETE | /api/favorites/{id} | 收藏 / 取消收藏（需登录） |
| GET | /api/favorites | 我的收藏列表 |
| POST | /api/compare | 双文献五维对比 {paper_ids:[a,b]} |

## 解析流水线（worker）

> ⚠️ worker 需要**常驻运行**，否则新上传/导入的文献会一直停在「排队中」。
> 建议单独开一个终端：

```bash
bash scripts/run_worker.sh                   # 常驻（Ctrl+C 停止）
python -m app.worker.parse_worker --limit 1  # 单篇测试
```

流程：MinIO 取 PDF → MinerU 解析 → 按页码/章节切片（MySQL）→ bge-m3 向量（Milvus）
→ 全文索引（ES，IK+英文双字段）→ LLM 结构化摘要 → `chunk_status=ready`。
另：元数据缺失时自动从正文**按块**提取「摘要 / Abstract」段落（兼容 Abstract 标题单独成块），
并从首页版面启发式提取**作者 / 单位**；按切片内容识别语言（zh / en / mixed）。
历史文献可用脚本回填：`backfill_abstracts.py`、`backfill_front_matter.py`。

> 投稿审核规则：管理员通过后，文献**保留作者归属**（`owner_id` 不变），同时
> `visibility=public` —— 私人库和公共库共存；检索索引转为公共（owner_id=0）；
> 投稿文献统一归入「用户投稿」(user_submission) 专属分类（管理员可再手动调整）。
> 管理员上传的公共资料保持所选分类（如「写作与投稿」）。
>
> 公共资料：分类中的「写作与投稿」(writing) 用于论文写作格式、期刊投稿模板等共享文档，
> 可通过管理后台「文献管理 → 上传文献」直接上传（可选分类），或放进
> `data/seed_zh/pdfs/` 并在 metadata 中指定 `category_slug: "writing"` 批量导入。

## AI 问答接口（SSE 流式）

```
POST /api/chat/stream
body: { "session_id": 1, "message": "…", "scope": "all|public|private", "paper_id": 可选 }

事件：session → status → intent → cards → delta → (clarify | table) → done / error
```

流程：意图识别（locate_passage / recommend_paper / paper_qa / compare_papers / knowledge_qa / unknown）
→ 混合检索（ES BM25 ∥ Milvus 向量 → RRF → 重排；**原文照抄场景跳过重排**，按 ES 精确分排序）
→ 页码级出处卡片 → 流式回答。

- **knowledge_qa**：不粘贴原文、不指定论文的通用学术问题（如“核心专利是什么”），
  从文献库（含登录用户的私有库）检索片段并给出带出处的回答。
- 历史对话只用于理解“这篇/它”等代词；新问题按新问题判断意图，不会被历史论文带偏。

会话与反馈：

```
GET  /api/chat/sessions                     # 我的历史会话（按最近消息排序）
GET  /api/chat/sessions/{id}/messages       # 会话回放（含 refs，前端用于恢复溯源卡片）
POST /api/chat/messages/{id}/feedback       # 👍/👎 反馈（{value: 1|-1}）
POST /api/chat/hydrate                      # 历史回放：按 chunk_id/paper_id 补全卡片
```

游客配额：未登录用户每日 `GUEST_DAILY_QUOTA`（默认 5）次，按 HttpOnly cookie
`st_anon` 识别，超出后提示登录；登录用户不限。

## 管理后台接口（均需管理员权限，按需登录 /api/auth/login）

```
GET    /api/admin/dashboard                          # 看板指标
GET    /api/admin/papers                             # 文献列表（含 offline）
POST   /api/admin/papers/upload                      # 管理员上传公共文献（支持多选批量，PDF + 标题 + 分类）
PATCH  /api/admin/papers/{id}                        # 编辑元数据（含分类调整）
POST   /api/admin/papers/{id}/reparse                # 重新解析（清 Mongo 缓存→入队）
POST   /api/admin/papers/{id}/regenerate-summary     # 重新生成 AI 摘要
DELETE /api/admin/papers/{id}                        # 下架并从索引移除
GET/POST/PATCH/DELETE /api/admin/categories...       # 分类 CRUD（有文献时禁止删除）
GET    /api/admin/submissions | /api/admin/notes     # 审核列表
POST   /api/admin/submissions/{id}/approve|reject    # 投稿审核
POST   /api/admin/notes/{id}/approve|reject          # 笔记审核
GET    /api/admin/jobs   POST /api/admin/jobs/{id}/retry
GET    /api/admin/users  PATCH /api/admin/users/{id}/status
POST   /api/admin/users/{id}/reset-password
GET    /api/admin/chat-logs | /api/admin/chat-logs/{sid}
GET    /api/admin/chat-logs/export                   # 导出问答日志 CSV（含 badcase 列）
POST   /api/admin/chat-logs/messages/{id}/badcase    # 标记/取消 badcase（{badcase: true|false}）
GET    /api/admin/index/overview                     # 三处索引一致性 + 切片抽查
POST   /api/admin/index/rebuild-es                   # 按 MySQL 全量重建 ES 索引
POST   /api/admin/index/rebuild-milvus               # 重建 Milvus 向量（可选 ?paper_id=N 单篇）
GET/PUT /api/admin/settings                          # 检索参数/游客配额（保存后 30s 内热生效）
```

限流（单进程内存实现）：问答 20 次/分钟（按用户或 IP），上传 10 个/小时（按用户），
超限返回 429「请求过于频繁」。

## 私有库接口（需登录）

```
POST   /api/uploads                 # multipart PDF（≤50MB）→ 私有库 + 解析队列（前端支持多选逐个上传）
POST   /api/uploads/public          # 普通用户直传公共库（declaration=true）→ 自动创建待审核投稿
GET    /api/uploads/my              # 我的文献（解析状态 / 封面 / 投稿状态）
PATCH  /api/uploads/{id}            # 修改标题
DELETE /api/uploads/{id}            # 删除（切片/向量/文件/解析产物一并清理）
POST   /api/uploads/{id}/submit     # 对已有私有文献投稿公共库 {declaration: true} → 管理员审核
```

检索隔离：私有文献以 `owner_id=user_id` 写入 Milvus/ES，AI 问答 `scope=private`
时按 `owner_id` 过滤；管理员在后台也看不到私有内容。

## 中文种子数据（自有 PDF）

把中文 PDF 放进 `data/seed_zh/pdfs/`，可在 `data/seed_zh/metadata.json` 中按 `pdf_file`
指定元数据（模板见 `scripts/zh_metadata.example.json`；缺省则从 PDF 首页自动提取
标题/摘要/关键词/年份），然后：

```bash
python scripts/import_zh_papers.py     # 扫描导入（自动建解析任务、语言/分类启发式判定）
python -m app.worker.parse_worker      # 解析（切片后自动识别 zh/en/mixed 并回写）
```

## 文献笔记（私密免审核 / 发布到广场需审核）

```
POST   /api/notes                     # 创建笔记 {visibility: private|public}
                                      #   private：仅自己可见、免审核（status=approved）
                                      #   public ：进入待审核（status=pending）
GET    /api/notes                     # 笔记广场（仅 public 且 approved，支持 keyword/page）
GET    /api/notes/my                  # 我的笔记（含 visibility / status / 驳回原因）
GET    /api/notes/{id}                # 详情（私密/待审核/驳回仅作者可见）
PATCH  /api/notes/{id}                # 编辑（私密随时可改；公开未通过可改并重新审核；已通过需先撤回）
POST   /api/notes/{id}/publish        # 私密 → 发布到广场（pending）
POST   /api/notes/{id}/unpublish      # 公开（含已通过）→ 撤回为私密
DELETE /api/notes/{id}                # 删除自己的笔记
```

管理员审核入口沿用 `/api/admin/notes`（审核中心「文献笔记」Tab），
**只列出 visibility=public 的笔记，私密笔记管理员不可见**。

## 目录说明

```
backend/
├── app/
│   ├── main.py              # FastAPI 入口（CORS / lifespan / 路由挂载）
│   ├── core/
│   │   ├── config.py        # 配置（从项目根 .env 读取）
│   │   ├── security.py      # scrypt 密码哈希 + JWT
│   │   └── deps.py          # 数据库会话 / 当前用户 / 管理员依赖
│   ├── api/                 # health / auth 路由
│   ├── models/user.py       # ORM 模型
│   ├── schemas/auth.py      # Pydantic 模型
│   ├── db/base.py           # ORM 基类
│   └── integrations/        # MySQL / Milvus / ES / Mongo / MinIO 客户端
├── scripts/
│   ├── init_mysql.sql       # 建库建表（13 张表）
│   ├── init_es.py           # 创建 paper_chunks / papers 索引（IK 分词）
│   ├── init_milvus.py       # 创建 chunk_vectors / paper_summary_vectors 集合
│   ├── init_minio.py        # 创建 scholar-* 桶
│   ├── seed_admin.py        # 创建/重置管理员
│   ├── seed_categories.py   # 初始化分类
│   ├── fetch_arxiv.py       # 抓取 arXiv 英文种子论文（元数据 + PDF）
│   ├── import_papers.py     # 导入：PDF/封面 → MinIO、写 papers、建 parse_jobs
│   ├── import_zh_papers.py  # 导入中文种子（data/seed_zh/pdfs + 可选 metadata.json）
│   ├── backfill_abstracts.py # 回填论文自身摘要（--paper ID [--force]）
│   ├── backfill_front_matter.py # 回填作者/单位 + 修复评审归属（--paper ID [--force]）
│   ├── backfill_categories.py # 按关键词回填公共文献分类
│   └── smoke_models.py      # 模型 API 连通性测试
└── requirements.txt
```
