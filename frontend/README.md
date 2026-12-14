# 前端（Vue3 + Vite + TypeScript）

## 快速开始

```bash
cd frontend
npm install
npm run dev        # http://localhost:5173
```

开发服务器已配置代理：`/api/*` → `http://127.0.0.1:8000`（FastAPI）。

## 目录说明

```
frontend/
├── src/
│   ├── main.ts               # 入口（Pinia / Router / Element Plus 按需引入）
│   ├── App.vue               # 根组件（Element Plus 中文 locale）
│   ├── style.css             # Tailwind 指令 + 「纸墨」主题变量 + 全局重置
│   ├── router/index.ts       # 路由（前台 + /admin 管理端）
│   ├── api/                  # axios 封装与各模块接口
│   ├── stores/auth.ts        # 登录态
│   ├── types/                # 共享类型
│   ├── layouts/              # MainLayout（前台壳）/ AdminLayout（管理端）
│   └── views/
│       ├── HomeView.vue          # 公共文献库（Hero / 分类 / 筛选 / 分页）
│       ├── ChatView.vue          # AI 问答（SSE 流式、出处卡片、历史会话）
│       ├── PaperDetailView.vue   # 文献详情（PDF 预览、AI 摘要、相似推荐）
│       ├── CompareView.vue       # 双文献五维对比
│       ├── MyPapersView.vue      # 我的文献（私有库，按解析状态筛选）
│       ├── MyLibraryView.vue     # 上传/管理（私有库 / 直传公共库 / 投稿状态）
│       ├── NotesView.vue         # 文献笔记（广场 / 我的笔记）
│       ├── NoteEditorView.vue    # 写笔记（私密 / 发布到广场）
│       ├── NoteDetailView.vue    # 笔记详情
│       ├── FavoritesView.vue     # 我的收藏
│       ├── ProfileView.vue       # 个人中心（昵称/密码/头像）
│       ├── LoginView.vue         # 登录 / 注册（分栏品牌页）
│       └── admin/                # 管理端：看板/文献/审核/分类/任务/用户/日志/索引/设置
├── tailwind.config.js        # 「纸 · 墨 · 朱」主题（颜色/字体/阴影）
└── vite.config.ts
```

## 说明

- 前端已完整对接后端接口（列表、详情、SSE 问答、上传、对比、笔记、管理端）；
- 主题：暖纸底 + 墨蓝主色 + 朱砂点缀；标题使用衬线字体（Songti / Noto Serif SC）；
- 开发服务器已配置代理：`/api/*` → `http://127.0.0.1:8000`。
