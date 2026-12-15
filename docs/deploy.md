# 部署指南

> 目标：在云服务器（Ubuntu 24.04，2核 2GB）上部署 ScholarTrace，通过域名 + HTTPS 访问。

## 架构

```
浏览器 → https://你的域名 → DNS → 服务器:443 → Nginx → 127.0.0.1:8000 → 后端(含前端SPA)
                                                              ↓
                                              MySQL / Milvus / ES / Mongo / MinIO（Docker 内部网络）
```

对外只暴露 80/443 端口；后端 8000 端口只绑定 127.0.0.1，不直接对公网开放。

## 前置准备

### 1. 买域名

在 [Spaceship](https://www.spaceship.com) 或任意域名商购买域名（约 ¥70-100/年）。

### 2. 开服务器

阿里云 / 腾讯云轻量服务器，Ubuntu 24.04，2核 2GB。绑定固定公网 IP。

### 3. 配 DNS

在域名商后台添加 A 记录：

| 类型 | 主机记录 | 记录值 |
|------|---------|--------|
| A | @ | 你的服务器公网 IP |
| A | www | 你的服务器公网 IP |

保存后等待生效（通常几分钟，最长 48 小时）。验证：

```bash
dig +short 你的域名.com
# 返回你的服务器 IP 即生效
```

### 4. 安全组

在云控制台安全组中放行：

| 端口 | 用途 |
|------|------|
| 22 | SSH |
| 80 | HTTP（证书签发 + 跳转） |
| 443 | HTTPS |

**不要**放行 8000、3306、9200 等内部端口。

## 部署步骤

### 1. 上传代码到服务器

```bash
# 方式一：scp 上传
scp -r scholar-trace/ root@你的IP:/root/

# 方式二：git clone（如果已推到 GitHub）
ssh root@你的IP
git clone https://github.com/你的用户名/scholar-trace.git
```

### 2. 配置环境变量

```bash
cd scholar-trace
cp .env.production .env
nano .env
```

需要填写的项（标注 ★必填★）：

```
DOMAIN=你的域名.com
JWT_SECRET=（运行 openssl rand -hex 32 生成）
FRONTEND_BASE_URL=https://你的域名.com
MYSQL_PASSWORD=设一个强密码
MINIO_SECRET_KEY=设一个强密码
MINERU_API_KEY=你的MinerU密钥
LLM_BASE_URL=你的LLM接口地址
LLM_API_KEY=你的LLM密钥
EMBEDDING_BASE_URL=你的Embedding接口地址
EMBEDDING_API_KEY=你的Embedding密钥
RERANK_BASE_URL=你的Rerank接口地址
RERANK_API_KEY=你的Rerank密钥
```

### 3. 一键部署

```bash
# 一建部署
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

脚本会自动完成全部 11 个步骤（约 5-10 分钟）：

| 步骤 | 内容 |
|------|------|
| 1 | 安装 Docker + Nginx + certbot |
| 2 | 创建 4GB Swap |
| 3 | 配置 UFW 防火墙（只开放 22/80/443） |
| 4 | 构建前端（npm run build） |
| 5 | 构建后端 Docker 镜像 |
| 6 | 启动数据服务（MySQL/Milvus/ES/Mongo/MinIO） |
| 7 | 初始化 ES 索引 + Milvus 集合 |
| 8 | 创建 admin + demo 账号 |
| 9 | 启动后端 + Worker |
| 10 | 配置 Nginx 反向代理（含 SSE 流式支持） |
| 11 | 签 Let's Encrypt HTTPS 证书 |

### 4. 访问

```
https://你的域名.com
```

- 管理员：admin / admin123456
- 演示账号：demo / demo123456

## 如果 HTTPS 签证书失败

deploy.sh 第 11 步需要 DNS 已指向服务器。如果 DNS 还没生效，会跳过证书签发。

等 DNS 生效后手动补签：

```bash
sudo certbot --nginx -d 你的域名.com
```

certbot 会自动：
- 签发证书
- 修改 Nginx 配置（加 443 监听）
- 设置 HTTP → HTTPS 自动跳转
- 创建自动续签定时任务

## 日常运维

```bash
cd /root/scholar-trace/docker

# 查看所有容器状态
docker compose -f docker-compose.prod.yml ps

# 查看后端日志
docker compose -f docker-compose.prod.yml logs -f backend

# 重启后端和 Worker
docker compose -f docker-compose.prod.yml restart backend worker

# 停止全部服务
docker compose -f docker-compose.prod.yml down

# 启动全部服务（不重新构建）
docker compose -f docker-compose.prod.yml up -d
```

Nginx 操作：

```bash
sudo nginx -t                    # 检查配置语法
sudo systemctl reload nginx      # 重载配置
sudo systemctl restart nginx     # 重启
```

证书续签（certbot 已配自动续签，手动检查）：

```bash
sudo certbot renew --dry-run     # 测试续签
```

## 更新代码后重新部署

```bash
cd /root/scholar-trace

# 拉取最新代码（如果是 git 管理的）
git pull

# 重新构建并启动
bash deploy.sh
```

deploy.sh 是幂等的——已存在的数据不会被删除，索引和账号会跳过。

## 内存优化说明

2GB 内存服务器已做极限压缩：

| 服务 | 内存上限 |
|------|---------|
| MySQL | 300MB（innodb_buffer_pool 128MB） |
| Milvus | 600MB |
| Elasticsearch | 450MB（Java 堆 256MB） |
| 后端 | 400MB |
| Worker | 300MB |
| MongoDB | 150MB |
| etcd | 200MB |
| MinIO ×2 | 160MB |
| **合计** | **~2560MB** |

物理内存 2048MB + 4GB Swap 兜底。适合演示和低并发使用，高并发建议升级到 4GB+。

## 排错

| 症状 | 检查 |
|------|------|
| 打不开网站 | `sudo nginx -t` + `sudo journalctl -u nginx -f` |
| 502 Bad Gateway | 后端没起来：`docker compose logs backend` |
| AI 问答不流式 | Nginx 缺 `proxy_buffering off`，检查配置 |
| 中文搜索不工作 | ES 的 IK 插件没装上：`docker exec st-elasticsearch bin/elasticsearch-plugin list` |
| 上传 PDF 报 413 | Nginx 的 `client_max_body_size` 不够大 |
| DNS 不生效 | `dig 你的域名` 看返回的 IP 对不对 |
