<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'

import AppIcon from '@/components/AppIcon.vue'
import { useAuthStore } from '@/stores/auth'

const mobileOpen = ref(false)

const navs = [
  { to: '/', label: '首页', icon: 'home' },
  { to: '/chat', label: 'AI 问答', icon: 'chat' },
  { to: '/my-papers', label: '我的文献', icon: 'papers' },
  { to: '/spaces', label: '课题空间', icon: 'spaces' },
  { to: '/compare', label: '文献对比', icon: 'compare' },
  { to: '/notes', label: '文献笔记', icon: 'notes' },
  { to: '/library', label: '上传/管理', icon: 'upload' },
  { to: '/favorites', label: '收藏', icon: 'favorites' },
]

const ACTIVE_CLASS = '!text-brand-700 !font-semibold after:!w-full'

const auth = useAuthStore()
const router = useRouter()

onMounted(() => {
  void auth.restore()
})

async function handleLogout() {
  await auth.logout()
  ElMessage.success('已退出登录')
  router.push('/')
}
</script>

<template>
  <div class="flex min-h-screen flex-col">
    <!-- 顶部科技渐变装饰线 -->
    <div class="h-[3px] w-full bg-gradient-to-r from-brand-900 via-brand-500 to-accent"></div>

    <header class="sticky top-0 z-20 border-b border-line bg-card/90 backdrop-blur-md shadow-card">
      <div class="mx-auto flex h-14 max-w-7xl items-center gap-3 px-4">
        <!-- Logo -->
        <RouterLink to="/" class="flex shrink-0 items-center gap-2">
          <span
            class="flex h-8 w-8 items-center justify-center rounded-lg bg-tech-gradient font-display text-base font-bold text-white shadow-glow"
          >
            溯
          </span>
          <span class="flex flex-col leading-none">
            <span class="font-display text-base font-semibold tracking-[0.08em] text-ink">溯源</span>
            <span class="mt-0.5 text-[9px] uppercase tracking-[0.2em] text-ink-4">
              ScholarTrace
            </span>
          </span>
        </RouterLink>

        <!-- 移动端菜单按钮 -->
        <button
          class="rounded-lg p-2 text-ink-2 hover:bg-paper-2 md:hidden"
          aria-label="打开菜单"
          @click="mobileOpen = !mobileOpen"
        >
          <AppIcon name="settings" class="h-5 w-5" />
        </button>

        <!-- 桌面端导航 -->
        <nav class="hidden shrink-0 items-center gap-1 text-sm md:flex">
          <RouterLink
            v-for="item in navs"
            :key="item.to"
            :to="item.to"
            class="relative flex items-center gap-1.5 whitespace-nowrap px-3 py-1.5 text-ink-3 transition hover:text-brand-600 after:absolute after:bottom-0 after:left-1/2 after:h-[2px] after:w-0 after:-translate-x-1/2 after:bg-brand-500 after:transition-all after:duration-200 hover:after:w-full"
            :active-class="item.to === '/' ? '' : ACTIVE_CLASS"
            :exact-active-class="item.to === '/' ? ACTIVE_CLASS : ''"
          >
            <AppIcon :name="item.icon" class="h-4 w-4" />
            {{ item.label }}
          </RouterLink>
        </nav>

        <!-- 右侧操作区 -->
        <div class="ml-auto flex shrink-0 items-center gap-2 whitespace-nowrap">
          <a
            href="http://459.org/"
            target="_blank"
            rel="noopener"
            title="文献检索"
            class="hidden whitespace-nowrap rounded-lg border border-line bg-card px-3 py-1.5 text-xs text-ink-3 transition hover:border-brand-300 hover:text-brand-700 sm:inline-flex"
          >
            文献检索 ↗
          </a>
          <span
            class="hidden items-center gap-1 whitespace-nowrap rounded-md bg-brand-50 px-2 py-1 text-[11px] font-medium text-brand-700 sm:inline-flex"
          >
            <span class="h-1.5 w-1.5 animate-pulse rounded-full bg-brand-500"></span>
            预览版
          </span>
          <template v-if="auth.isLoggedIn">
            <RouterLink
              to="/admin"
              class="hidden max-w-[140px] items-center gap-1.5 rounded-lg px-1.5 py-1 text-sm text-ink-2 transition hover:bg-paper-2 sm:inline-flex"
              title="管理中心"
            >
              <img
                v-if="auth.user?.avatar_url"
                :src="auth.user.avatar_url"
                alt=""
                class="h-7 w-7 rounded-full object-cover ring-2 ring-brand-100"
              />
              <span
                v-else
                class="flex h-7 w-7 items-center justify-center rounded-full bg-tech-gradient text-[11px] font-medium text-white"
              >
                {{ (auth.user?.nickname || auth.user?.username || '?').slice(0, 1) }}
              </span>
              <span class="truncate">{{ auth.user?.nickname || auth.user?.username }}</span>
            </RouterLink>
            <button
              class="flex items-center gap-1 rounded-lg border border-line bg-card px-3 py-1.5 text-xs font-medium text-ink-3 transition hover:border-rose-300 hover:text-rose-600"
              @click="handleLogout"
            >
              <AppIcon name="logout" class="h-3.5 w-3.5" />
              退出
            </button>
          </template>
          <template v-else>
            <RouterLink
              to="/login?mode=register"
              class="hidden rounded-lg border border-line bg-card px-3 py-1.5 text-sm font-medium text-ink-2 transition hover:border-brand-300 hover:text-brand-700 sm:inline-flex"
            >
              注册
            </RouterLink>
            <RouterLink
              to="/login"
              class="rounded-lg bg-brand px-4 py-1.5 text-sm font-medium text-white transition hover:bg-brand-700"
            >
              登录
            </RouterLink>
          </template>
        </div>
      </div>

      <!-- 移动端展开菜单 -->
      <div
        v-if="mobileOpen"
        class="border-t border-line bg-card px-4 py-3 md:hidden"
      >
        <RouterLink
          v-for="item in navs"
          :key="item.to"
          :to="item.to"
          class="flex items-center gap-2.5 rounded-lg px-3 py-2 text-sm text-ink-2 hover:bg-paper"
          :active-class="item.to === '/' ? '' : '!bg-brand-50 !font-medium !text-brand-700'"
          :exact-active-class="item.to === '/' ? '!bg-brand-50 !font-medium !text-brand-700' : ''"
          @click="mobileOpen = false"
        >
          <AppIcon :name="item.icon" class="h-4 w-4 text-ink-3" />
          {{ item.label }}
        </RouterLink>
        <RouterLink
          v-if="auth.isLoggedIn"
          to="/admin"
          class="flex items-center gap-2.5 rounded-lg px-3 py-2 text-sm text-ink-2 hover:bg-paper"
          active-class="!bg-brand-50 !font-medium !text-brand-700"
          @click="mobileOpen = false"
        >
          <AppIcon name="profile" class="h-4 w-4 text-ink-3" />
          管理中心
        </RouterLink>
        <RouterLink
          v-else
          to="/login?mode=register"
          class="flex items-center gap-2.5 rounded-lg px-3 py-2 text-sm text-ink-2 hover:bg-paper"
          @click="mobileOpen = false"
        >
          <AppIcon name="profile" class="h-4 w-4 text-ink-3" />
          注册
        </RouterLink>
        <a
          href="http://459.org/"
          target="_blank"
          rel="noopener"
          class="flex items-center gap-2.5 rounded-lg px-3 py-2 text-sm text-ink-2 hover:bg-paper"
          @click="mobileOpen = false"
        >
          <AppIcon name="externalSearch" class="h-4 w-4 text-ink-3" />
          文献检索 ↗
        </a>
      </div>
    </header>

    <main class="mx-auto w-full max-w-7xl flex-1 px-4 py-6">
      <RouterView />
    </main>

    <footer class="border-t border-line bg-card">
      <div
        class="mx-auto flex max-w-7xl flex-col gap-2 px-4 py-5 text-xs text-ink-4 sm:flex-row sm:items-center sm:justify-between"
      >
        <p>
          <span class="font-bold text-ink-2">溯源</span>
          <span class="ml-2">AI 文献溯源助手</span>
        </p>
        <p>引用信息仅供参考，请以原文为准。</p>
      </div>
    </footer>
  </div>
</template>
