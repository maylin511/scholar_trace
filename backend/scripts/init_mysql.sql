-- =============================================================
-- 溯源 ScholarTrace · MySQL 初始化脚本
-- 运行：mysql -u root -p < backend/scripts/init_mysql.sql
-- 说明：MySQL 8.0+；若为 5.7 请将 COLLATE 改为 utf8mb4_unicode_ci
-- =============================================================

CREATE DATABASE IF NOT EXISTS scholar_trace
  DEFAULT CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci;

USE scholar_trace;

-- 1. 用户
CREATE TABLE IF NOT EXISTS users (
  id            BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
  username      VARCHAR(50)  NOT NULL,
  password_hash VARCHAR(255) NOT NULL,
  nickname      VARCHAR(50)  NULL,
  bio           VARCHAR(200) NULL COMMENT '一句话介绍',
  email         VARCHAR(255) NULL COMMENT '选填，用于找回账号',
  avatar_key    VARCHAR(255) NULL COMMENT 'MinIO object key',
  role          ENUM('user','admin') NOT NULL DEFAULT 'user',
  status        TINYINT NOT NULL DEFAULT 1 COMMENT '1=正常 0=禁用',
  created_at    DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at    DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  UNIQUE KEY uk_username (username),
  UNIQUE KEY uk_email (email)
) ENGINE=InnoDB;

-- 2. 分类
CREATE TABLE IF NOT EXISTS categories (
  id    INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
  name  VARCHAR(50) NOT NULL,
  slug  VARCHAR(50) NOT NULL,
  sort  INT NOT NULL DEFAULT 0,
  UNIQUE KEY uk_slug (slug)
) ENGINE=InnoDB;

-- 3. 文献（公共库 owner_id IS NULL；私有库 owner_id = 用户）
CREATE TABLE IF NOT EXISTS papers (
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
CREATE TABLE IF NOT EXISTS paper_chunks (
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
CREATE TABLE IF NOT EXISTS favorites (
  id         BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
  user_id    BIGINT UNSIGNED NOT NULL,
  paper_id   BIGINT UNSIGNED NOT NULL,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  UNIQUE KEY uk_user_paper (user_id, paper_id),
  CONSTRAINT fk_fav_user  FOREIGN KEY (user_id)  REFERENCES users(id)  ON DELETE CASCADE,
  CONSTRAINT fk_fav_paper FOREIGN KEY (paper_id) REFERENCES papers(id) ON DELETE CASCADE
) ENGINE=InnoDB;

-- 6. 公共库投稿
CREATE TABLE IF NOT EXISTS paper_submissions (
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

-- 7. 文献笔记（private=仅自己可见免审核；public=发布到广场需审核）
CREATE TABLE IF NOT EXISTS notes (
  id            BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
  user_id       BIGINT UNSIGNED NOT NULL,
  title         VARCHAR(200) NOT NULL,
  content       MEDIUMTEXT NOT NULL,
  paper_ids     JSON NULL COMMENT '关联文献 id 数组',
  tags          JSON NULL,
  visibility    ENUM('private','public') NOT NULL DEFAULT 'private' COMMENT '私密=免审核；公开=需审核',
  status        ENUM('pending','approved','rejected') NOT NULL DEFAULT 'approved',
  reject_reason VARCHAR(500) NULL,
  reviewer_id   BIGINT UNSIGNED NULL,
  reviewed_at   DATETIME NULL,
  created_at    DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at    DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  KEY idx_status (status),
  CONSTRAINT fk_note_user FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
) ENGINE=InnoDB;

-- 8. 会话（scope 决定检索范围）
CREATE TABLE IF NOT EXISTS chat_sessions (
  id         BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
  user_id    BIGINT UNSIGNED NULL COMMENT 'NULL=游客会话',
  title      VARCHAR(200) NULL,
  scope      ENUM('all','public','private') NOT NULL DEFAULT 'all',
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  KEY idx_user (user_id)
) ENGINE=InnoDB;

-- 9. 消息
CREATE TABLE IF NOT EXISTS chat_messages (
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
CREATE TABLE IF NOT EXISTS parse_jobs (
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
CREATE TABLE IF NOT EXISTS admin_logs (
  id          BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
  admin_id    BIGINT UNSIGNED NOT NULL,
  action      VARCHAR(50) NOT NULL,
  target_type VARCHAR(30) NOT NULL,
  target_id   BIGINT UNSIGNED NULL,
  detail      JSON NULL,
  created_at  DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  KEY idx_admin (admin_id)
) ENGINE=InnoDB;

-- 12. 游客问答配额
CREATE TABLE IF NOT EXISTS guest_quota (
  anon_id    VARCHAR(64) NOT NULL,
  quota_date DATE NOT NULL,
  used       INT NOT NULL DEFAULT 0,
  PRIMARY KEY (anon_id, quota_date)
) ENGINE=InnoDB;

-- 13. 系统配置
CREATE TABLE IF NOT EXISTS settings (
  k          VARCHAR(100) PRIMARY KEY,
  v          JSON NOT NULL,
  updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP
) ENGINE=InnoDB;

-- 14. 密码重置令牌
CREATE TABLE IF NOT EXISTS password_resets (
  id          BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
  user_id     BIGINT UNSIGNED NOT NULL,
  token       VARCHAR(64) NOT NULL,
  expires_at  DATETIME NOT NULL,
  used        TINYINT NOT NULL DEFAULT 0,
  created_at  DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  UNIQUE KEY uk_token (token),
  INDEX idx_user (user_id)
) ENGINE=InnoDB;

-- 15. 用户自定义标签
CREATE TABLE IF NOT EXISTS user_tags (
  id          BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
  user_id     BIGINT UNSIGNED NOT NULL,
  name        VARCHAR(50) NOT NULL,
  color       VARCHAR(20) NOT NULL DEFAULT 'brand',
  sort        INT NOT NULL DEFAULT 0,
  created_at  DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  UNIQUE KEY uk_user_tag_name (user_id, name),
  INDEX idx_user (user_id)
) ENGINE=InnoDB;

-- 16. 文献-标签多对多关联
CREATE TABLE IF NOT EXISTS paper_tags (
  id          BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
  paper_id    BIGINT UNSIGNED NOT NULL,
  tag_id      BIGINT UNSIGNED NOT NULL,
  created_at  DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  UNIQUE KEY uk_paper_tag (paper_id, tag_id),
  INDEX idx_paper (paper_id),
  INDEX idx_tag (tag_id),
  FOREIGN KEY (paper_id) REFERENCES papers(id) ON DELETE CASCADE,
  FOREIGN KEY (tag_id) REFERENCES user_tags(id) ON DELETE CASCADE
) ENGINE=InnoDB;

-- 17. 课题空间
CREATE TABLE IF NOT EXISTS spaces (
  id          BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
  name        VARCHAR(100) NOT NULL,
  description TEXT,
  owner_id    BIGINT UNSIGNED NOT NULL,
  avatar_key  VARCHAR(255),
  created_at  DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at  DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  FOREIGN KEY (owner_id) REFERENCES users(id)
) ENGINE=InnoDB;

-- 18. 课题空间成员
CREATE TABLE IF NOT EXISTS space_members (
  id          BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
  space_id    BIGINT UNSIGNED NOT NULL,
  user_id     BIGINT UNSIGNED NOT NULL,
  role        ENUM('admin','member') NOT NULL DEFAULT 'member',
  joined_at   DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  UNIQUE KEY uq_space_user (space_id, user_id),
  INDEX idx_space (space_id),
  INDEX idx_user (user_id),
  FOREIGN KEY (space_id) REFERENCES spaces(id) ON DELETE CASCADE,
  FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
) ENGINE=InnoDB;
