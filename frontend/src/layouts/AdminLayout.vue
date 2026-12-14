<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useRoute } from 'vue-router'

import AppIcon from '@/components/AppIcon.vue'
import { useAuthStore } from '@/stores/auth'

const auth = useAuthStore()
const route = useRoute()
const ready = ref(false)
const sidebarOpen = ref(false)

// 所有用户可见的管理页面
const userNavs = [
  { to: '/admin', label: '数据概览', icon: 'dashboard' },
  { to: '/admin/papers', label: '文献管理', icon: 'papers' },
  { to: '/admin/categories', label: '分类与标签', icon: 'categories' },
  { to: '/admin/jobs', label: '解析任务', icon: 'jobs' },
  { to: '/admin/chat-logs', label: '问答记录', icon: 'chatLogs' },
  { to: '/admin/spaces', label: '课题空间', icon: 'spaces' },
  { to: '/admin/profile', label: '个人资料', icon: 'profile' },
]

// 仅管理员可见的系统管理页面
const adminNavs = [
  { to: '/admin/index', label: '索引管理', icon: 'index' },
  { to: '/admin/users', label: '用户管理', icon: 'users' },
  { to: '/admin/settings', label: '系统设置', icon: 'settings' },
]

const isAdmin = computed(() => auth.user?.role === 'admin')

function isActive(to: string) {
  if (to === '/admin') return route.path === '/admin'
  return route.path.startsWith(to)
}

onMounted(async () => {
  await auth.restore()
  ready.value = true
})
</script>

<template>
  <div v-if="!ready" class="flex min-h-screen items-center justify-center bg-paper text-sm text-ink-4">
    加载中…
  </div>

  <div
    v-else-if="!auth.isLoggedIn"
    class="flex min-h-screen flex-col items-center justify-center gap-3 bg-paper"
  >
    <p class="text-sm text-ink-3">请先登录</p>
    <RouterLink to="/login" class="rounded-lg bg-brand px-4 py-2 text-sm font-medium text-white">
      去登录
    </RouterLink>
    <RouterLink to="/" class="text-xs text-brand-700 hover:underline">返回前台</RouterLink>
  </div>

  <div v-else class="flex min-h-screen bg-paper">
    <!-- 移动端遮罩 -->
    <div
      v-if="sidebarOpen"
      class="fixed inset-0 z-30 bg-black/30 md:hidden"
      @click="sidebarOpen = false"
    ></div>

    <!-- 侧边栏 -->
    <aside
      class="fixed left-0 top-0 z-40 flex h-screen w-60 shrink-0 flex-col border-r border-line bg-card transition-transform md:sticky md:translate-x-0"
      :class="sidebarOpen ? 'translate-x-0' : '-translate-x-full'"
    >
      <!-- Logo 区 -->
      <div class="flex h-14 items-center gap-2 border-b border-line px-5">
        <span class="flex h-7 w-7 items-center justify-center rounded-lg bg-tech-gradient font-display text-sm font-bold text-white shadow-glow">溯</span>
        <div>
          <p class="font-display text-sm font-semibold tracking-[0.06em] text-ink">溯源</p>
          <p class="text-[10px] text-ink-4">管理中心</p>
        </div>
      </div>

      <nav class="flex-1 space-y-0.5 overflow-y-auto px-3 py-3">
        <p class="px-3 py-1 text-[10px] font-semibold uppercase tracking-wider text-ink-4">个人数据</p>
        <RouterLink
          v-for="item in userNavs"
          :key="item.to"
          :to="item.to"
          class="flex items-center gap-2.5 rounded-lg px-3 py-2 text-sm transition"
          :class="
            isActive(item.to)
              ? 'bg-brand-50 font-medium text-brand-700 ring-1 ring-brand-100'
              : 'text-ink-2 hover:bg-paper-2 hover:text-ink'
          "
          @click="sidebarOpen = false"
        >
          <AppIcon :name="item.icon" class="h-4 w-4" />{{ item.label }}
        </RouterLink>

        <template v-if="isAdmin">
          <p class="mt-4 px-3 py-1 text-[10px] font-semibold uppercase tracking-wider text-ink-4">系统管理</p>
          <RouterLink
            v-for="item in adminNavs"
            :key="item.to"
            :to="item.to"
            class="flex items-center gap-2.5 rounded-lg px-3 py-2 text-sm transition"
            :class="
              isActive(item.to)
                ? 'bg-brand-50 font-medium text-brand-700 ring-1 ring-brand-100'
                : 'text-ink-2 hover:bg-paper-2 hover:text-ink'
            "
            @click="sidebarOpen = false"
          >
            <AppIcon :name="item.icon" class="h-4 w-4" />{{ item.label }}
          </RouterLink>
        </template>
      </nav>

      <!-- 底部用户信息 -->
      <div class="border-t border-line p-4">
        <div class="flex items-center gap-2">
          <img
            v-if="auth.user?.avatar_url"
            :src="auth.user.avatar_url"
            class="h-8 w-8 rounded-full object-cover"
            alt=""
          />
          <span
            v-else
            class="flex h-8 w-8 items-center justify-center rounded-full bg-tech-gradient text-xs font-bold text-white"
          >
            {{ (auth.user?.nickname || auth.user?.username || '?').slice(0, 1) }}
          </span>
          <div class="min-w-0 flex-1">
            <p class="truncate text-xs font-medium text-ink-2">{{ auth.user?.nickname || auth.user?.username }}</p>
            <p v-if="isAdmin" class="text-[10px] text-brand-700">管理员</p>
            <p v-else class="text-[10px] text-ink-4">普通用户</p>
          </div>
        </div>
        <RouterLink
          to="/"
          class="mt-2 flex items-center gap-1 text-xs text-brand-700 hover:underline"
        >
          ← 返回前台
        </RouterLink>
      </div>
    </aside>

    <!-- 主内容区 -->
    <main class="min-w-0 flex-1 overflow-x-auto">
      <!-- 移动端顶部栏 -->
      <div class="flex items-center justify-between border-b border-line bg-card px-4 py-3 md:hidden">
        <button
          class="rounded-lg p-2 text-ink-2 hover:bg-paper-2"
          @click="sidebarOpen = true"
        >
          ☰ 菜单
        </button>
        <span class="font-display text-sm font-semibold text-ink">管理中心</span>
        <RouterLink to="/" class="text-xs text-brand-700">前台</RouterLink>
      </div>

      <div class="mx-auto max-w-6xl p-4 sm:p-6">
        <RouterView />
      </div>
    </main>
  </div>
</template>
