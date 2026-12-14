#!/usr/bin/env bash
# ScholarTrace 一键启动（Docker 已安装并运行后执行）
# 用法：bash docker/start.sh
#
# 流程：
#   0. 构建前端（npm run build → frontend/dist/）
#   1. 构建后端镜像（含前端 dist）
#   2. 拉起 5 个依赖服务（MySQL/Milvus/ES/Mongo/MinIO），等全部就绪
#   3. 跑初始化：MySQL 表（容器首启自动建）、ES 索引、Milvus 集合（MinIO 桶由后端启动自动建）
#   4. 启动后端 + worker
#   5. 健康检查 /api/health/deps
set -euo pipefail

cd "$(dirname "$0")/.."
PROJECT_ROOT="$(pwd)"

echo "===== 0/6 构建前端 ====="
cd "$PROJECT_ROOT/frontend"
if [ ! -d node_modules ]; then
  echo "安装前端依赖..."
  npm install
fi
npm run build
cd "$PROJECT_ROOT"

echo ""
echo "===== 1/6 构建后端镜像（含前端 dist） ====="
cd "$PROJECT_ROOT/docker"
COMPOSE="docker compose --env-file ../.env"
$COMPOSE build backend

echo ""
echo "===== 2/6 启动依赖服务（等待就绪，约 1-2 分钟）====="
$COMPOSE up -d mysql etcd milvus-minio-internal milvus elasticsearch mongodb minio
$COMPOSE ps

# 轮询等待 ES（IK 插件安装 + 启动最慢）
echo "等待 Elasticsearch 就绪（含 IK 插件安装）..."
es_ready=0
for i in $(seq 1 60); do
  if curl -sf http://127.0.0.1:9200/_cluster/health >/dev/null 2>&1; then
    es_ready=1
    break
  fi
  sleep 3
done
if [ "$es_ready" -ne 1 ]; then
  echo "ES 启动超时，请查看日志：$COMPOSE logs elasticsearch"
  exit 1
fi
echo "ES 已就绪"

# 验证 IK 插件
echo "验证 IK 分词插件..."
if curl -sf "http://127.0.0.1:9200/_cat/plugins" 2>&1 | grep -q analysis-ik; then
  echo "IK 插件已安装 ✓"
else
  echo "⚠ 未检测到 IK 插件，ES 索引创建会失败；查看：$COMPOSE logs elasticsearch"
fi

echo ""
echo "===== 3/6 初始化 ES 索引 & Milvus 集合 ====="
# -T 禁用 TTY 分配（非交互安全）；--no-deps 不重复拉起依赖（已在前一步启动）
# init 脚本幂等：索引/集合已存在则跳过
$COMPOSE run --rm -T --no-deps backend python scripts/init_es.py \
  || echo "⚠ ES init 提示（索引可能已存在，或 IK 未装）"
$COMPOSE run --rm -T --no-deps backend python scripts/init_milvus.py \
  || echo "⚠ Milvus init 提示（集合可能已存在）"

echo ""
echo "===== 4/6 启动后端 + worker ====="
$COMPOSE up -d backend worker
echo "等待后端就绪..."
be_ready=0
for i in $(seq 1 40); do
  if curl -sf http://127.0.0.1:8000/api/health/deps >/dev/null 2>&1; then
    be_ready=1
    break
  fi
  sleep 3
done
if [ "$be_ready" -ne 1 ]; then
  echo "后端启动超时，查看日志：$COMPOSE logs backend"
  exit 1
fi
echo "后端已就绪"

echo ""
echo "===== 5/6 健康检查 ====="
curl -s http://127.0.0.1:8000/api/health/deps \
  | python3 -m json.tool 2>/dev/null \
  || curl -s http://127.0.0.1:8000/api/health/deps

echo ""
echo "===== 6/6 完成 ====="
echo "访问 http://<服务器IP>:8000"
echo "后端同时托管前端 SPA，无需单独的前端服务器。"
