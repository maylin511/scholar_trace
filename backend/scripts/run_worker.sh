#!/usr/bin/env bash
# 后台常驻解析 worker：轮询 parse_jobs，处理完剩余任务后保持空闲轮询。
# 用法：bash scripts/run_worker.sh        （Ctrl+C 停止）
# 依赖：backend 目录下已创建 .venv 并安装 requirements.txt
set -euo pipefail
cd "$(dirname "$0")/.."
export PYTHONUNBUFFERED=1
exec .venv/bin/python -m app.worker.parse_worker "$@"
