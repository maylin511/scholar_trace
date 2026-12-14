-- 2026-12-12 用户资料：新增一句话介绍 bio
-- 新库直接用 init_mysql.sql 即可；已有库执行本脚本一次。
USE scholar_trace;

ALTER TABLE users
  ADD COLUMN bio VARCHAR(200) NULL COMMENT '一句话介绍' AFTER nickname;
