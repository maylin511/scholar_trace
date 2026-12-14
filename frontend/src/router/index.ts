import { createRouter, createWebHistory } from 'vue-router'

import MainLayout from '@/layouts/MainLayout.vue'

const router = createRouter({
  history: createWebHistory(),
  routes: [
    {
      // 登录/注册使用独立全屏布局（不套站点导航）
      path: '/login',
      name: 'login',
      component: () => import('@/views/LoginView.vue'),
      meta: { title: '登录' },
    },
    {
      path: '/forgot-password',
      name: 'forgot-password',
      component: () => import('@/views/ForgotPasswordView.vue'),
      meta: { title: '找回密码' },
    },
    {
      path: '/reset-password',
      name: 'reset-password',
      component: () => import('@/views/ResetPasswordView.vue'),
      meta: { title: '重置密码' },
    },
    {
      path: '/',
      component: MainLayout,
      children: [
        {
          path: '',
          name: 'home',
          component: () => import('@/views/HomeView.vue'),
          meta: { title: '文献库' },
        },
        {
          path: 'chat',
          name: 'chat',
          component: () => import('@/views/ChatView.vue'),
          meta: { title: 'AI 问答' },
        },
        {
          path: 'papers/:id',
          name: 'paper-detail',
          component: () => import('@/views/PaperDetailView.vue'),
          meta: { title: '文献详情' },
        },
        {
          path: 'compare',
          name: 'compare',
          component: () => import('@/views/CompareView.vue'),
          meta: { title: '文献对比' },
        },
        {
          path: 'notes',
          name: 'notes',
          component: () => import('@/views/NotesView.vue'),
          meta: { title: '文献笔记' },
        },
        {
          path: 'notes/new',
          name: 'note-new',
          component: () => import('@/views/NoteEditorView.vue'),
          meta: { title: '写笔记' },
        },
        {
          path: 'notes/:id',
          name: 'note-detail',
          component: () => import('@/views/NoteDetailView.vue'),
          meta: { title: '笔记详情' },
        },
        {
          path: 'notes/:id/edit',
          name: 'note-edit',
          component: () => import('@/views/NoteEditorView.vue'),
          meta: { title: '编辑笔记' },
        },
        {
          path: 'my-papers',
          name: 'my-papers',
          component: () => import('@/views/MyPapersView.vue'),
          meta: { title: '我的文献' },
        },
        {
          path: 'library',
          name: 'library',
          component: () => import('@/views/MyLibraryView.vue'),
          meta: { title: '上传/管理' },
        },
        {
          path: 'favorites',
          name: 'favorites',
          component: () => import('@/views/FavoritesView.vue'),
          meta: { title: '我的收藏' },
        },
        {
          path: 'spaces',
          name: 'spaces',
          component: () => import('@/views/SpaceListView.vue'),
          meta: { title: '课题空间' },
        },
        {
          path: 'spaces/:id',
          name: 'space-detail',
          component: () => import('@/views/SpaceDetailView.vue'),
          meta: { title: '空间详情' },
        },
        {
          path: 'profile',
          redirect: '/admin/profile',
        },
      ],
    },
    {
      path: '/admin',
      component: () => import('@/layouts/AdminLayout.vue'),
      children: [
        {
          path: '',
          name: 'admin-dashboard',
          component: () => import('@/views/admin/AdminDashboard.vue'),
          meta: { title: '管理后台' },
        },
        {
          path: 'papers',
          name: 'admin-papers',
          component: () => import('@/views/admin/AdminPapers.vue'),
          meta: { title: '文献管理' },
        },
        {
          path: 'categories',
          name: 'admin-categories',
          component: () => import('@/views/admin/AdminCategories.vue'),
          meta: { title: '分类管理' },
        },
        {
          path: 'jobs',
          name: 'admin-jobs',
          component: () => import('@/views/admin/AdminJobs.vue'),
          meta: { title: '解析任务' },
        },
        {
          path: 'users',
          name: 'admin-users',
          component: () => import('@/views/admin/AdminUsers.vue'),
          meta: { title: '用户管理' },
        },
        {
          path: 'logs',
          name: 'admin-logs',
          component: () => import('@/views/admin/AdminLogs.vue'),
          meta: { title: '问答日志' },
        },
        {
          path: 'chat-logs',
          name: 'admin-chat-logs',
          component: () => import('@/views/admin/AdminLogs.vue'),
          meta: { title: '问答记录' },
        },
        {
          path: 'spaces',
          name: 'admin-spaces',
          component: () => import('@/views/admin/AdminSpaces.vue'),
          meta: { title: '课题空间' },
        },
        {
          path: 'profile',
          name: 'admin-profile',
          component: () => import('@/views/admin/AdminProfile.vue'),
          meta: { title: '个人资料' },
        },
        {
          path: 'index',
          name: 'admin-index',
          component: () => import('@/views/admin/AdminIndex.vue'),
          meta: { title: '索引管理' },
        },
        {
          path: 'settings',
          name: 'admin-settings',
          component: () => import('@/views/admin/AdminSettings.vue'),
          meta: { title: '系统设置' },
        },
      ],
    },
    {
      path: '/:pathMatch(.*)*',
      name: 'not-found',
      component: () => import('@/views/NotFoundView.vue'),
      meta: { title: '页面不存在' },
    },
  ],
  scrollBehavior: () => ({ top: 0 }),
})

router.afterEach((to) => {
  const title = to.meta.title as string | undefined
  document.title = title ? `${title} · 溯源 ScholarTrace` : '溯源 ScholarTrace'
})

export default router
