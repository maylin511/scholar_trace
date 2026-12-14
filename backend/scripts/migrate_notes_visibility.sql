-- 2026-12-12 文献笔记：新增 visibility（私密免审核 / 公开需审核）
-- 新库直接用 init_mysql.sql 即可；已有库执行本脚本一次。
USE scholar_trace;

ALTER TABLE notes
  ADD COLUMN visibility ENUM('private','public') NOT NULL DEFAULT 'private'
  COMMENT '私密=免审核；公开=需审核' AFTER tags;

-- 历史笔记当时都走的是"发布到广场"流程，保留为公开
UPDATE notes SET visibility = 'public' WHERE visibility = 'private';
