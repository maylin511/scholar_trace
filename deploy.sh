#!/usr/bin/env bash
# ============================================================
# ScholarTrace 一键部署脚本（Ubuntu 24.04 · 2核2GB · 域名+HTTPS）
#
# 用法：
#   1. 把项目代码上传到服务器（scp / git clone）
#   2. cp .env.production .env
#   3. 编辑 .env：填写 API Key、密码、域名（DOMAIN）
#   4. 确保 DNS A 记录已指向服务器 IP（用 DOMAIN 的域名）
#   5. bash deploy.sh
#
# 本脚本自动完成：
#   1. 安装 Docker + Nginx + certbot
#   2. 创建 4GB swap
#   3. 配置 UFW 防火墙（只开放 80/443/22）
#   4. 构建前端 + 后端镜像
#   5. 启动数据服务（MySQL/Milvus/ES/Mongo/MinIO）
#   6. 初始化索引和集合
#   7. 创建管理员和演示账号
#   8. 启动后端 + Worker
#   9. 配置 Nginx 反向代理（含 SSE 流式支持）
#  10. 签 HTTPS 证书（Let's Encrypt，需要 DNS 已生效）
#  11. 健康检查
# ============================================================
set -euo pipefail

# 颜色
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
RED='\033[0;31m'
CYAN='\033[0;36m'
NC='\033[0m'

info()  { echo -e "${GREEN}✓${NC} $1"; }
warn()  { echo -e "${YELLOW}⚠${NC} $1"; }
error() { echo -e "${RED}✗${NC} $1"; }
step()  { echo -e "\n${CYAN}===== $1 =====${NC}"; }

# 定位项目根目录
SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
cd "$SCRIPT_DIR"
PROJECT_ROOT="$(pwd)"

echo "============================================================"
echo "  ScholarTrace 生产部署脚本"
echo "  $(hostname) · $(uname -m) · $(free -h | awk '/^Mem:/{print $2}') RAM"
echo "============================================================"

# ─── 0. 检查 .env ──────────────────────────────────────────
step "0/11 检查配置文件"
if [ ! -f .env ]; then
  error "未找到 .env 文件。请先运行：cp .env.production .env"
  error "然后编辑 .env 填入 API Key、密码和域名。"
  exit 1
fi

if grep -v '^\s*#' .env | grep -q '★必填★'; then
  error ".env 中有未填写的配置项（★必填★）："
  grep '★必填★' .env | sed 's/^/  /'
  exit 1
fi
info ".env 配置文件已就绪"

# 读取域名
DOMAIN=$(grep -E '^DOMAIN=' .env | cut -d'=' -f2- | tr -d '[:space:]' || true)
if [ -z "$DOMAIN" ]; then
  warn "未设置 DOMAIN，将使用 IP 访问（HTTP，无 HTTPS）"
  USE_HTTPS=false
else
  info "域名: $DOMAIN"
  USE_HTTPS=true
fi

# ─── 1. 安装 Docker + Nginx + certbot ──────────────────────
step "1/11 安装系统依赖"

# Docker
if command -v docker &>/dev/null && docker compose version &>/dev/null 2>&1; then
  info "Docker 已安装: $(docker --version | cut -d' ' -f3 | tr -d ',')"
else
  echo "安装 Docker..."
  curl -fsSL https://get.docker.com | sh
  systemctl enable docker
  systemctl start docker
  info "Docker 安装完成"
fi

# Nginx + certbot
if ! command -v nginx &>/dev/null; then
  echo "安装 Nginx..."
  apt-get update -qq && apt-get install -y -qq nginx certbot python3-certbot-nginx >/dev/null 2>&1
  info "Nginx + certbot 安装完成"
else
  info "Nginx 已安装"
  # 确保 certbot 也在
  command -v certbot &>/dev/null || apt-get install -y -qq certbot python3-certbot-nginx >/dev/null 2>&1
fi

# ─── 2. 配置 Swap ──────────────────────────────────────────
step "2/11 配置 Swap"
SWAP_SIZE="4G"
CURRENT_SWAP=$(swapon --show --bytes --output=SIZE 2>/dev/null | tail -1 | awk '{print $1}')
if [ -n "$CURRENT_SWAP" ] && [ "$CURRENT_SWAP" -gt 0 ] 2>/dev/null; then
  info "已有 Swap: $(free -h | awk '/^Swap:/{print $2}')"
else
  echo "创建 ${SWAP_SIZE} Swap..."
  fallocate -l ${SWAP_SIZE} /swapfile || dd if=/dev/zero of=/swapfile bs=1M count=4096
  chmod 600 /swapfile
  mkswap /swapfile
  swapon /swapfile
  grep -q '/swapfile' /etc/fstab || echo '/swapfile none swap sw 0 0' >> /etc/fstab
  sysctl -w vm.swappiness=20
  grep -q 'vm.swappiness' /etc/sysctl.conf || echo 'vm.swappiness=20' >> /etc/sysctl.conf
  info "Swap 创建完成: $(free -h | awk '/^Swap:/{print $2}')"
fi

# ─── 3. 配置 UFW 防火墙 ────────────────────────────────────
step "3/11 配置防火墙"
if command -v ufw &>/dev/null; then
  ufw allow 22/tcp     >/dev/null 2>&1 || true
  ufw allow 80/tcp     >/dev/null 2>&1 || true
  ufw allow 443/tcp    >/dev/null 2>&1 || true
  # 8000 绝对不开放（只给本机 Nginx 调用）
  echo "y" | ufw enable >/dev/null 2>&1 || true
  info "UFW 已启用，仅开放 22/80/443"
else
  warn "UFW 未安装，跳过防火墙配置（建议在云控制台安全组中只放行 22/80/443）"
fi

# ─── 4. 构建前端 ───────────────────────────────────────────
step "4/11 构建前端"
cd "$PROJECT_ROOT/frontend"
if [ ! -d node_modules ]; then
  echo "安装前端依赖..."
  npm install 2>&1 | tail -3
fi
npm run build 2>&1 | tail -5
cd "$PROJECT_ROOT"
info "前端构建完成: $(du -sh frontend/dist | awk '{print $1}')"

# ─── 5. 构建后端镜像 ───────────────────────────────────────
step "5/11 构建后端镜像"
cd "$PROJECT_ROOT/docker"
COMPOSE="docker compose -f docker-compose.prod.yml --env-file ../.env"
$COMPOSE build backend 2>&1 | tail -5
info "后端镜像构建完成"

# ─── 6. 启动数据服务 ───────────────────────────────────────
step "6/11 启动数据服务（约 2-3 分钟）"
$COMPOSE up -d mysql etcd milvus-minio-internal milvus elasticsearch mongodb minio

# 等待 ES（最慢，含 IK 插件安装）
echo -n "等待 Elasticsearch 就绪"
for i in $(seq 1 90); do
  if $COMPOSE exec -T elasticsearch curl -sf http://localhost:9200/_cluster/health >/dev/null 2>&1; then
    echo ""
    info "Elasticsearch 已就绪"
    break
  fi
  [ "$i" -eq 90 ] && { error "Elasticsearch 启动超时"; exit 1; }
  sleep 3
  printf "."
done

# 验证 IK 插件
if $COMPOSE exec -T elasticsearch curl -sf "http://localhost:9200/_cat/plugins" 2>&1 | grep -q analysis-ik; then
  info "IK 分词插件已安装"
else
  warn "未检测到 IK 插件，中文搜索可能不可用"
fi

# ─── 7. 初始化索引和集合 ───────────────────────────────────
step "7/11 初始化索引和集合"
$COMPOSE run --rm -T --no-deps backend python scripts/init_es.py \
  || warn "ES 初始化提示（索引可能已存在）"
$COMPOSE run --rm -T --no-deps backend python scripts/init_milvus.py \
  || warn "Milvus 初始化提示（集合可能已存在）"
info "索引初始化完成"

# ─── 8. 创建账号 ───────────────────────────────────────────
step "8/11 创建账号"
$COMPOSE run --rm -T --no-deps backend python scripts/seed_admin.py \
  --username admin --password admin123456 --force \
  2>&1 | tail -3 || warn "管理员账号提示（可能已存在）"

$COMPOSE run --rm -T --no-deps backend python scripts/seed_demo.py --force \
  2>&1 | tail -3 || warn "演示账号提示（可能已存在）"

info "账号就绪: admin/admin123456 · demo/demo123456"

# ─── 9. 启动后端 + Worker ──────────────────────────────────
step "9/11 启动后端 + Worker"
$COMPOSE up -d backend worker

echo -n "等待后端就绪"
for i in $(seq 1 40); do
  if curl -sf http://127.0.0.1:8000/api/health/deps >/dev/null 2>&1; then
    echo ""
    info "后端已就绪"
    break
  fi
  [ "$i" -eq 40 ] && { error "后端启动超时"; $COMPOSE logs --tail 20 backend; exit 1; }
  sleep 3
  printf "."
done

# ─── 10. 配置 Nginx 反向代理 ───────────────────────────────
step "10/11 配置 Nginx"

NGINX_CONF="$PROJECT_ROOT/docker/nginx/scholartrace.conf"
SITE_CONF="/etc/nginx/sites-available/scholartrace"

# 如果有域名，把 server_name 占位符替换
if [ "$USE_HTTPS" = true ]; then
  sed "s/# server_name scholartrace.com;/server_name ${DOMAIN};/" "$NGINX_CONF" > /tmp/scholartrace_nginx.conf
else
  # 无域名，用 _ 通配
  sed 's/# server_name scholartrace.com;/server_name _;/' "$NGINX_CONF" > /tmp/scholartrace_nginx.conf
fi

cp /tmp/scholartrace_nginx.conf "$SITE_CONF"
ln -sf "$SITE_CONF" /etc/nginx/sites-enabled/scholartrace
rm -f /etc/nginx/sites-enabled/default

if nginx -t >/dev/null 2>&1; then
  systemctl daemon-reload
  systemctl reload nginx
  info "Nginx 配置完成并已重载"
else
  error "Nginx 配置语法错误"
  nginx -t
  exit 1
fi

# ─── 11. HTTPS 证书 ────────────────────────────────────────
step "11/11 HTTPS 证书"

if [ "$USE_HTTPS" = true ]; then
  # 检查 DNS 是否已指向本机
  SERVER_IP=$(curl -sf ifconfig.me 2>/dev/null || curl -sf icanhazip.com 2>/dev/null || echo "")
  DNS_IP=$(dig +short "$DOMAIN" 2>/dev/null | head -1 || nslookup "$DOMAIN" 2>/dev/null | awk '/^Address: /{print $2}' | tail -1 || echo "")

  if [ -n "$SERVER_IP" ] && [ -n "$DNS_IP" ] && [ "$SERVER_IP" = "$DNS_IP" ]; then
    info "DNS 已指向本机 ($DOMAIN → $DNS_IP)，开始签证书..."
    if certbot --nginx -d "$DOMAIN" --non-interactive --agree-tos --register-unsafely-without-email --redirect; then
      info "HTTPS 证书签发成功！"
      ACCESS_URL="https://${DOMAIN}"
    else
      warn "证书签发失败，请稍后手动运行："
      warn "  sudo certbot --nginx -d $DOMAIN"
      ACCESS_URL="http://${DOMAIN}"
    fi
  else
    warn "DNS 尚未指向本机（服务器=$SERVER_IP，DNS=$DNS_IP）"
    warn "请确认 A 记录已配好并等待生效（通常几分钟~几小时）"
    warn "生效后手动运行：sudo certbot --nginx -d $DOMAIN"
    ACCESS_URL="http://${DOMAIN}"
  fi
else
  ACCESS_URL="http://$(curl -sf ifconfig.me 2>/dev/null || echo 'YOUR_SERVER_IP')"
  warn "未配置域名，使用 HTTP 访问"
  warn "购买域名后，在 .env 中设置 DOMAIN 并重新运行本脚本"
fi

# ─── 完成 ──────────────────────────────────────────────────
echo ""
echo "============================================================"
echo "  ✅ 部署完成！"
echo ""
echo "  访问地址: ${ACCESS_URL}"
echo "  管理员:   admin / admin123456"
echo "  演示账号: demo / demo123456"
echo ""
echo "  常用命令（在项目根目录）:"
echo "    查看状态:   cd docker && $COMPOSE ps"
echo "    查看日志:   cd docker && $COMPOSE logs -f backend"
echo "    重启应用:   cd docker && $COMPOSE restart backend worker"
echo "    停止全部:   cd docker && $COMPOSE down"
echo "    重载 Nginx: sudo systemctl reload nginx"
echo "    续签证书:   sudo certbot renew（已配自动续签定时任务）"
echo ""
echo "  ⚠ 2GB 内存提示:"
echo "    - 首次解析论文可能较慢（swap 生效），建议同时只解析 1 篇"
echo "    - 如频繁 OOM，考虑升级到 4GB 内存"
echo "============================================================"
