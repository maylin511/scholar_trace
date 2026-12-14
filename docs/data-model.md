# 溯源 ScholarTrace · 数据模型

> 原则：**MySQL 是唯一事实源**；Milvus / Elasticsearch 是索引副本；MongoDB 存解析产物与问答明细；MinIO 存文件对象。

---

## 1. 实体关系

```
users ──1:n── papers(owner_id，私有库)      users ──1:n── favorites ──n:1── papers
categories ──1:n── papers                    users ──1:n── notes
papers ──1:n── paper_chunks                  users ──1:n── chat_sessions ──1:n── chat_messages
papers ──1:n── paper_submissions(投稿)       papers ──1:1── parse_jobs(当前任务)
```

---

## 2. MySQL 8（库名 `scholar_trace`，utf8mb4）

### 2.1 完整 DDL

```sql
CREATE DATABASE IF NOT EXISTS scholar_trace
  DEFAULT CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci;
-- 若 MySQL 为 5.7：COLLATE 改为 utf8mb4_unicode_ci

-- 1. 用户
CREATE TABLE users (
  id            BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
  username      VARCHAR(50)  NOT NULL,
  password_hash VARCHAR(255) NOT NULL,
  nickname      VARCHAR(50)  NULL,
  avatar_key    VARCHAR(255) NULL COMMENT 'MinIO object key',
  role          ENUM('user','admin') NOT NULL DEFAULT 'user',
  status        TINYINT NOT NULL DEFAULT 1 COMMENT '1=正常 0=禁用',
  created_at    DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at    DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  UNIQUE KEY uk_username (username)
) ENGINE=InnoDB;

-- 2. 分类
CREATE TABLE categories (
  id    INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
  name  VARCHAR(50) NOT NULL,
  slug  VARCHAR(50) NOT NULL,
  sort  INT NOT NULL DEFAULT 0,
  UNIQUE KEY uk_slug (slug)
) ENGINE=InnoDB;

-- 3. 文献（公共库 owner_id IS NULL；私有库 owner_id = 用户）
CREATE TABLE papers (
  id           BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
  title        VARCHAR(500)  NOT NULL,
  authors      JSON          NOT NULL COMMENT '[{"name":"","affiliation":""}]',
  venue        VARCHAR(200)  NULL,
  year         SMALLINT      NULL,
  arxiv_id     VARCHAR(50)   NULL,
  doi          VARCHAR(100)  NULL,
  lang         ENUM('zh','en','mixed') NOT NULL DEFAULT 'mixed' COMMENT '文献主要语言',
  abstract     MEDIUMTEXT    NULL,
  keywords     JSON          NULL,
  category_id  INT UNSIGNED  NULL,
  pdf_key      VARCHAR(255)  NOT NULL COMMENT 'MinIO: scholar-pdfs',
  cover_key    VARCHAR(255)  NULL     COMMENT 'MinIO: scholar-covers',
  ai_summary   JSON          NULL COMMENT '{research_question,method,contribution,conclusion,limitation}',
  owner_id     BIGINT UNSIGNED NULL COMMENT 'NULL=公共库',
  visibility   ENUM('public','private') NOT NULL DEFAULT 'public',
  status       ENUM('online','offline') NOT NULL DEFAULT 'online',
  chunk_status ENUM('pending','parsing','indexing','ready','failed') NOT NULL DEFAULT 'pending',
  view_count   INT NOT NULL DEFAULT 0,
  favorite_count INT NOT NULL DEFAULT 0,
  hit_count    INT NOT NULL DEFAULT 0 COMMENT '被溯源命中次数',
  created_at   DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at   DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  KEY idx_owner_vis (owner_id, visibility, status),
  KEY idx_category (category_id),
  KEY idx_year (year),
  KEY idx_lang (lang),
  KEY idx_arxiv (arxiv_id),
  CONSTRAINT fk_paper_category FOREIGN KEY (category_id) REFERENCES categories(id) ON DELETE SET NULL,
  CONSTRAINT fk_paper_owner    FOREIGN KEY (owner_id)    REFERENCES users(id)
) ENGINE=InnoDB;

-- 4. 切片（事实源；Milvus/ES 均为其索引副本）
CREATE TABLE paper_chunks (
  id            BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
  paper_id      BIGINT UNSIGNED NOT NULL,
  seq           INT NOT NULL COMMENT '论文内顺序号',
  content       TEXT NOT NULL,
  page_from     SMALLINT NOT NULL,
  page_to       SMALLINT NOT NULL,
  section_title VARCHAR(300) NULL,
  token_len     INT NULL,
  UNIQUE KEY uk_paper_seq (paper_id, seq),
  CONSTRAINT fk_chunk_paper FOREIGN KEY (paper_id) REFERENCES papers(id) ON DELETE CASCADE
) ENGINE=InnoDB;

-- 5. 收藏
CREATE TABLE favorites (
  id         BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
  user_id    BIGINT UNSIGNED NOT NULL,
  paper_id   BIGINT UNSIGNED NOT NULL,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  UNIQUE KEY uk_user_paper (user_id, paper_id),
  CONSTRAINT fk_fav_user  FOREIGN KEY (user_id)  REFERENCES users(id)  ON DELETE CASCADE,
  CONSTRAINT fk_fav_paper FOREIGN KEY (paper_id) REFERENCES papers(id) ON DELETE CASCADE
) ENGINE=InnoDB;

-- 6. 公共库投稿（私有文献 → 审核 → 公共）
CREATE TABLE paper_submissions (
  id            BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
  paper_id      BIGINT UNSIGNED NOT NULL,
  user_id       BIGINT UNSIGNED NOT NULL,
  declaration   TINYINT NOT NULL DEFAULT 0 COMMENT '授权声明已勾选',
  status        ENUM('pending','approved','rejected') NOT NULL DEFAULT 'pending',
  reject_reason VARCHAR(500) NULL,
  reviewer_id   BIGINT UNSIGNED NULL,
  reviewed_at   DATETIME NULL,
  created_at    DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  KEY idx_status (status),
  CONSTRAINT fk_sub_paper FOREIGN KEY (paper_id) REFERENCES papers(id) ON DELETE CASCADE,
  CONSTRAINT fk_sub_user  FOREIGN KEY (user_id)  REFERENCES users(id)  ON DELETE CASCADE
) ENGINE=InnoDB;

-- 7. 文献笔记（UGC，需审核发布）
CREATE TABLE notes (
  id            BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
  user_id       BIGINT UNSIGNED NOT NULL,
  title         VARCHAR(200) NOT NULL,
  content       MEDIUMTEXT NOT NULL,
  paper_ids     JSON NULL COMMENT '关联文献 id 数组',
  tags          JSON NULL,
  status        ENUM('pending','approved','rejected') NOT NULL DEFAULT 'pending',
  reject_reason VARCHAR(500) NULL,
  reviewer_id   BIGINT UNSIGNED NULL,
  reviewed_at   DATETIME NULL,
  created_at    DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at    DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  KEY idx_status (status),
  CONSTRAINT fk_note_user FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
) ENGINE=InnoDB;

-- 8. 会话（scope 决定检索范围）
CREATE TABLE chat_sessions (
  id         BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
  user_id    BIGINT UNSIGNED NULL COMMENT 'NULL=游客会话',
  title      VARCHAR(200) NULL,
  scope      ENUM('all','public','private') NOT NULL DEFAULT 'all',
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  KEY idx_user (user_id)
) ENGINE=InnoDB;

-- 9. 消息（含意图/槽位/召回引用，供回放与 badcase）
CREATE TABLE chat_messages (
  id         BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
  session_id BIGINT UNSIGNED NOT NULL,
  role       ENUM('user','assistant') NOT NULL,
  content    MEDIUMTEXT NOT NULL,
  intent     VARCHAR(30) NULL,
  slots      JSON NULL,
  refs       JSON NULL COMMENT '召回引用 [{chunk_id,paper_id,page,score}]',
  latency_ms INT NULL,
  feedback   TINYINT NULL COMMENT '1=👍 -1=👎',
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  KEY idx_session (session_id),
  CONSTRAINT fk_msg_session FOREIGN KEY (session_id) REFERENCES chat_sessions(id) ON DELETE CASCADE
) ENGINE=InnoDB;

-- 10. 解析任务（worker 轮询）
CREATE TABLE parse_jobs (
  id             BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
  paper_id       BIGINT UNSIGNED NOT NULL,
  status         ENUM('queued','parsing','chunking','indexing','done','failed') NOT NULL DEFAULT 'queued',
  attempts       TINYINT NOT NULL DEFAULT 0,
  error          VARCHAR(1000) NULL,
  mineru_task_id VARCHAR(100) NULL,
  started_at     DATETIME NULL,
  finished_at    DATETIME NULL,
  created_at     DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  KEY idx_status (status),
  CONSTRAINT fk_job_paper FOREIGN KEY (paper_id) REFERENCES papers(id) ON DELETE CASCADE
) ENGINE=InnoDB;

-- 11. 管理员操作日志
CREATE TABLE admin_logs (
  id          BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
  admin_id    BIGINT UNSIGNED NOT NULL,
  action      VARCHAR(50) NOT NULL,
  target_type VARCHAR(30) NOT NULL,
  target_id   BIGINT UNSIGNED NULL,
  detail      JSON NULL,
  created_at  DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  KEY idx_admin (admin_id)
) ENGINE=InnoDB;

-- 12. 游客问答配额（匿名标识 + 日期）
CREATE TABLE guest_quota (
  anon_id    VARCHAR(64) NOT NULL,
  quota_date DATE NOT NULL,
  used       INT NOT NULL DEFAULT 0,
  PRIMARY KEY (anon_id, quota_date)
) ENGINE=InnoDB;

-- 13. 系统配置（检索/模型参数；API Key 放 .env，不入库）
CREATE TABLE settings (
  k          VARCHAR(100) PRIMARY KEY,
  v          JSON NOT NULL,
  updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP
) ENGINE=InnoDB;
```

---

## 3. Milvus（两集合；`owner_id=0` 表示公共库）

```python
from pymilvus import CollectionSchema, FieldSchema, DataType

DIM = 1024  # bge-m3，向量已归一化 → IP 度量

# 集合 1：全文切片向量
chunk_schema = CollectionSchema(fields=[
    FieldSchema("chunk_id", DataType.INT64, is_primary=True),  # = paper_chunks.id
    FieldSchema("paper_id", DataType.INT64),
    FieldSchema("owner_id", DataType.INT64),                   # 0 = 公共库
    FieldSchema("vector",   DataType.FLOAT_VECTOR, dim=DIM),
], description="paper chunk embeddings")

# 集合 2：文献摘要向量（语义推荐）
summary_schema = CollectionSchema(fields=[
    FieldSchema("paper_id", DataType.INT64, is_primary=True),
    FieldSchema("owner_id", DataType.INT64),                   # 0 = 公共库
    FieldSchema("vector",   DataType.FLOAT_VECTOR, dim=DIM),
], description="paper abstract embeddings")
```

索引与检索参数：

- 索引：`HNSW`（`M=16, efConstruction=200`），度量 `IP`（向量归一化后等价余弦）；
- 检索：`ef=64`；`owner_id` 建 `INVERTED` 标量索引；
- 隐私过滤表达式：

```python
expr = f"owner_id in [0, {user_id}]"   # 游客: "owner_id == 0"
expr += f" and paper_id in {paper_ids}"  # 全文问答/对比时限定论文
```

- 重建：按 `paper_id` 删除后重新 insert（`chunk_id` 随切片重建变化，以 MySQL 为准）；摘要集合可按 `paper_id` upsert。

---

## 4. Elasticsearch（8.x，需安装 IK 插件，版本与 ES 一致）

### 4.1 索引 `paper_chunks`（溯源精确匹配）

```json
{
  "settings": { "number_of_shards": 1, "number_of_replicas": 0 },
  "mappings": {
    "properties": {
      "chunk_id":      { "type": "long" },
      "paper_id":      { "type": "long" },
      "owner_id":      { "type": "long" },
      "visibility":    { "type": "keyword" },
      "lang":          { "type": "keyword" },
      "section_title": { "type": "text", "analyzer": "ik_max_word", "search_analyzer": "ik_smart" },
      "content": {
        "type": "text",
        "analyzer": "ik_max_word",
        "search_analyzer": "ik_smart",
        "fields": {
          "en": { "type": "text", "analyzer": "standard" }
        }
      }
    }
  }
}
```

溯源"原文照抄"查询（与 Milvus 并行）：

```json
{
  "query": {
    "bool": {
      "should": [
        { "match_phrase": { "content":    { "query": "<粘贴的原文>", "slop": 10 } } },
        { "match_phrase": { "content.en": { "query": "<pasted text>", "slop": 10 } } }
      ],
      "minimum_should_match": 1,
      "filter": [
        { "bool": {
            "should": [
              { "term": { "visibility": "public" } },
              { "term": { "owner_id": 3 } }
            ],
            "minimum_should_match": 1
        }}
      ]
    }
  },
  "size": 30
}
```

> 中文极短片段（几个字）ES 未命中时，兜底用 MySQL `paper_chunks.content LIKE '%…%'` 精确子串匹配（文献量百级，性能足够）。

### 4.2 索引 `papers`（列表搜索 + 推荐候选过滤）

```json
{
  "settings": { "number_of_shards": 1, "number_of_replicas": 0 },
  "mappings": {
    "properties": {
      "paper_id":  { "type": "long" },
      "title": {
        "type": "text",
        "analyzer": "ik_max_word",
        "search_analyzer": "ik_smart",
        "fields": {
          "en":  { "type": "text", "analyzer": "standard" },
          "raw": { "type": "keyword", "ignore_above": 512 }
        }
      },
      "abstract":  { "type": "text", "analyzer": "ik_max_word", "search_analyzer": "ik_smart" },
      "authors":   { "type": "text", "fields": { "raw": { "type": "keyword" } } },
      "venue":     { "type": "keyword" },
      "year":      { "type": "integer" },
      "lang":      { "type": "keyword" },
      "category":  { "type": "keyword" },
      "keywords":  { "type": "text", "analyzer": "ik_max_word", "search_analyzer": "ik_smart" },
      "owner_id":  { "type": "long" },
      "visibility":{ "type": "keyword" }
    }
  }
}
```

列表搜索用 `multi_match`（title^3 / title.en^3 / authors^1.5 / abstract / keywords），过滤同 4.1。

---

## 5. MongoDB（库 `scholar_trace`）

### 5.1 集合 `parse_results`（MinerU 解析产物）

```js
{
  _id: ObjectId,
  paper_id: Number,          // 唯一索引
  mineru_task_id: String,
  raw: { /* content_list.json 原样（含 page_idx、块类型、标题层级） */ },
  markdown: String,
  meta: { pages: Number, blocks: Number, parsed_at: ISODate },
}
// 索引：{ paper_id: 1 } unique
```

> 重新切片只读此集合，不再调用 MinerU。

### 5.2 集合 `qa_logs`（每轮问答检索明细）

```js
{
  _id: ObjectId,
  session_id: Number,
  message_id: Number,
  user_id: Number | null,
  intent: "locate_passage",
  slots: { /* ... */ },
  retrieval: {
    es_hits:     [{ chunk_id, score }],     // BM25 召回
    milvus_hits: [{ chunk_id, score }],     // 向量召回
    rrf:         [{ chunk_id, paper_id, score }],
    rerank:      [{ chunk_id, paper_id, score }],
  },
  llm: { model: String, prompt_tokens: Number, completion_tokens: Number, latency_ms: Number },
  answer: String,
  error: null,
  created_at: ISODate,
}
// 索引：{ created_at: -1 }, { intent: 1 }, { session_id: 1 }
```

---

## 6. MinIO（私有桶，走预签名 URL）

| 桶 | 对象路径 | 说明 |
|---|---|---|
| `scholar-pdfs` | `papers/{paper_id}/{uuid}.pdf` | PDF 原文 |
| `scholar-covers` | `papers/{paper_id}.jpg` | 首页 4:3 缩略图（PyMuPDF 渲染） |
| `scholar-avatars` | `users/{user_id}.{ext}` | 头像 |

- 桶全部私有；访问通过后端签发**短时效预签名 URL**（如 10 分钟），接口 `GET /api/papers/:id/pdf-url`；
- 注意：与 Milvus standalone 内部使用的 MinIO 实例/桶隔离，不要混用。

---

## 7. 一致性策略

| 事件 | MySQL | Milvus / ES / Mongo / MinIO |
|---|---|---|
| 新文献解析 | 事务写 chunks → 批量 embed（32 条/批） | 写 Milvus → bulk 写 ES → 写 Mongo parse_results → 封面入 MinIO；全部成功才置 `chunk_status=ready`，失败置 `failed` 可重试 |
| 重建索引 | 不改 | 按 `paper_id` 删 Milvus/ES 旧数据 → 重新 insert/bulk；chunk_id 以 MySQL 为准 |
| 上下架 | 更新 `status` | 下架：从 ES/Milvus 移除；上架：重新索引 |
| 投稿通过 | `owner_id=NULL, visibility='public'` | ES `update_by_query` 改 owner_id/visibility；Milvus delete + insert（或 upsert） |
| 删除文献 | 软删 → 异步清理 | Milvus `delete(paper_id==x)` → ES `delete_by_query` → Mongo 删 parse_results → MinIO 删对象 |
| 用户删除私有文献 | 同上 | 同上（仅影响该用户数据） |

---

## 8. 功能 → 存储对照

| 功能 | 主查询 | 辅助 |
|---|---|---|
| 文献列表/搜索 | MySQL 分页 + 分类/年份/语言过滤 | ES `papers` multi_match |
| 文献详情 | MySQL + MinIO 预签名 URL | |
| 溯源·原文照抄 | **ES `paper_chunks` match_phrase** | MySQL 回表 chunk（短片段 LIKE 兜底） |
| 溯源·模糊记忆 | **Milvus `chunk_vectors`** | MySQL 回表 |
| 语义推荐 | Milvus `paper_summary_vectors` | ES `papers` 元数据过滤 |
| 全文问答/对比 | Milvus `chunk_vectors`（`paper_id in` 限定） | bge-reranker-v2-m3 精排 |
| 解析流水线 | MinIO + MySQL `parse_jobs` | Mongo `parse_results` |
| 问答回放/badcase | MySQL `chat_messages` | Mongo `qa_logs` 明细 |
