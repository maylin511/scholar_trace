<script setup lang="ts">
import { computed, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import type { AxiosError } from 'axios'

import { useAuthStore } from '@/stores/auth'

const mode = ref<'login' | 'register'>('login')
const username = ref('')
const nickname = ref('')
const email = ref('')
const password = ref('')
const confirmPassword = ref('')
const submitting = ref(false)
const demoOpen = ref(false)

const auth = useAuthStore()
const router = useRouter()
const route = useRoute()

// 支持从顶部导航「注册」按钮直接进入注册标签
if (route.query.mode === 'register') {
  mode.value = 'register'
}

const headline = computed(() =>
  mode.value === 'login'
    ? ['把遗忘的出处，', '找回来。']
    : ['把读过的文献，', '变成你的积累。'],
)
const subline = computed(() =>
  mode.value === 'login'
    ? '写论文时想起一句话，却记不清出自哪篇文献哪一页？让 AI 沿着记忆的痕迹，把原文和页码递到你手里。'
    : '注册后可以收藏文献、上传个人文献库、发布阅读笔记，AI 问答与检索记录也会保存到你的账号。',
)

function switchMode(next: 'login' | 'register') {
  mode.value = next
  password.value = ''
  confirmPassword.value = ''
}

/** 「使用演示账号体验」：展开后点击自动填入。 */
function fillDemo(user = 'demo', pass = 'demo123456') {
  mode.value = 'login'
  username.value = user
  password.value = pass
  confirmPassword.value = ''
  ElMessage.info('已填入演示账号，点击「登录」即可体验')
}

function errorMessage(err: unknown): string {
  const detail = (err as AxiosError<{ detail?: unknown }>).response?.data?.detail
  if (typeof detail === 'string') return detail
  if (Array.isArray(detail) && detail[0] && typeof detail[0] === 'object') {
    const first = detail[0] as { msg?: string }
    if (first.msg) return String(first.msg).replace(/^Value error,\s*/i, '')
  }
  return '请求失败，请确认后端已启动'
}

async function submit() {
  if (!username.value.trim() || !password.value) {
    ElMessage.warning('请输入用户名和密码')
    return
  }
  if (mode.value === 'register') {
    if (nickname.value.trim().length > 50) {
      ElMessage.warning('昵称最多 50 个字')
      return
    }
    if (password.value.length < 6) {
      ElMessage.warning('密码至少 6 位')
      return
    }
    if (password.value !== confirmPassword.value) {
      ElMessage.warning('两次输入的密码不一致')
      return
    }
  }

  submitting.value = true
  try {
    const name = username.value.trim()
    if (mode.value === 'login') {
      await auth.login(name, password.value)
      ElMessage.success('登录成功')
    } else {
      await auth.register(name, password.value, nickname.value.trim() || undefined, email.value.trim() || undefined)
      ElMessage.success('注册成功，已自动登录')
    }
    router.push('/')
  } catch (err) {
    ElMessage.error(errorMessage(err))
  } finally {
    submitting.value = false
  }
}

const features = [
  '页码级出处卡片，不用再翻遍整篇 PDF',
  '中英双语跨语言检索，中文提问也能召回英文原文',
  '双文献五维对比，写 Related Work 更省时',
]
</script>

<template>
  <div class="relative min-h-screen bg-paper">
    <RouterLink
      to="/"
      class="absolute right-5 top-5 z-10 rounded-full px-3 py-1.5 text-xs text-ink-3 transition hover:bg-paper-2 hover:text-brand-800 sm:right-8 sm:top-6"
    >
      返回首页 →
    </RouterLink>

    <div class="grid min-h-screen lg:grid-cols-[1.02fr_0.98fr]">
      <!-- 左：品牌叙述 + 产品演示 -->
      <aside
        class="relative hidden overflow-hidden bg-gradient-to-br from-brand-900 via-[#26405f] to-[#1c2e45] px-12 py-12 text-white lg:flex lg:flex-col lg:justify-between"
      >
        <div class="pointer-events-none absolute -right-24 -top-24 h-80 w-80 rounded-full bg-white/5"></div>
        <div class="pointer-events-none absolute -bottom-32 -left-20 h-96 w-96 rounded-full bg-accent/10"></div>
        <div
          class="pointer-events-none absolute right-8 top-4 select-none font-display text-[180px] leading-none text-white/5"
        >
          “
        </div>

        <div class="relative">
          <RouterLink to="/" class="inline-flex items-center gap-2.5">
            <span
              class="flex h-10 w-10 items-center justify-center rounded-xl bg-white/10 font-display text-xl font-bold ring-1 ring-white/20"
            >
              溯
            </span>
            <span class="flex flex-col leading-none">
              <span class="font-display text-lg font-semibold tracking-[0.1em]">溯源</span>
              <span class="mt-1 text-[9px] uppercase tracking-[0.3em] text-white/50">ScholarTrace</span>
            </span>
          </RouterLink>

          <h1 class="mt-12 max-w-md font-display text-[34px] font-semibold leading-snug tracking-wide">
            <template v-for="(line, index) in headline" :key="line">
              {{ line }}<br v-if="index === 0" />
            </template>
          </h1>
          <p class="mt-4 max-w-md text-sm leading-7 text-white/65">{{ subline }}</p>

          <!-- 问答效果示意 -->
          <div class="mt-9 max-w-md rounded-2xl border border-white/10 bg-white/[0.06] p-4 backdrop-blur">
            <div class="flex justify-end">
              <p class="max-w-[85%] rounded-2xl rounded-tr-md bg-white/90 px-3.5 py-2 text-[12px] leading-5 text-ink">
                我记得有一篇讲 RAG 降低幻觉的论文，大概在第 3 页？
              </p>
            </div>
            <div class="mt-3 flex items-start gap-2.5">
              <span
                class="mt-0.5 flex h-7 w-7 shrink-0 items-center justify-center rounded-lg bg-accent font-display text-xs font-bold text-white"
              >
                溯
              </span>
              <div class="min-w-0 flex-1">
                <p class="text-[11px] text-white/60">找到 1 处最匹配的原文：</p>
                <div class="mt-2 rounded-xl bg-card p-3 text-ink shadow-card">
                  <div class="flex items-center justify-between text-[10px]">
                    <span class="flex items-center gap-1 font-medium text-emerald-600">
                      <span class="h-1.5 w-1.5 rounded-full bg-emerald-500"></span>已定位
                    </span>
                    <span class="text-ink-4">p.3 · §2.1</span>
                  </div>
                  <p class="mt-1.5 line-clamp-2 font-display text-[12px] font-semibold leading-5">
                    Retrieval-Augmented Generation for Knowledge-Intensive NLP Tasks
                  </p>
                  <p class="mt-1 text-[10px] leading-4 text-ink-3">
                    …<span class="rounded bg-amber-100 px-0.5 text-ink">retrieval-augmented generation</span>
                    grounds generation in retrieved passages and reduces hallucination…
                  </p>
                  <p class="mt-2 text-right text-[10px] text-brand-700">查看原文 ↗</p>
                </div>
              </div>
            </div>
          </div>
        </div>

        <div class="relative mt-10 space-y-2.5 border-t border-white/10 pt-5 text-xs text-white/55">
          <p v-for="item in features" :key="item" class="flex items-center gap-2.5">
            <span class="h-1 w-1 shrink-0 rounded-full bg-accent-100"></span>{{ item }}
          </p>
        </div>
      </aside>

      <!-- 右：登录 / 注册 -->
      <section class="flex items-center justify-center px-5 py-12 sm:px-10">
        <div class="w-full max-w-[400px]">
          <!-- 移动端品牌 -->
          <div class="mb-8 flex items-center justify-center gap-2.5 lg:hidden">
            <span
              class="flex h-10 w-10 items-center justify-center rounded-xl bg-gradient-to-br from-brand-900 to-brand font-display text-lg font-bold text-white"
            >
              溯
            </span>
            <span class="flex flex-col leading-none">
              <span class="font-display text-lg font-semibold tracking-[0.08em] text-ink">溯源</span>
              <span class="mt-1 text-[9px] uppercase tracking-[0.28em] text-ink-4">ScholarTrace</span>
            </span>
          </div>

          <div>
            <h2 class="font-display text-2xl font-semibold text-ink">
              {{ mode === 'login' ? '欢迎回来' : '创建账号' }}
            </h2>
            <p class="mt-1.5 text-sm text-ink-3">
              {{
                mode === 'login'
                  ? '登录后继续你的文献工作台'
                  : '注册即可收藏文献、上传个人库、发布笔记'
              }}
            </p>
          </div>

          <div class="mt-7">
            <div class="mb-6 flex rounded-2xl bg-paper-2 p-1 text-sm">
              <button
                class="flex-1 rounded-xl py-2 transition"
                :class="
                  mode === 'login'
                    ? 'bg-card font-medium text-ink shadow-sm ring-1 ring-line-soft'
                    : 'text-ink-3 hover:text-ink-2'
                "
                @click="switchMode('login')"
              >
                登录
              </button>
              <button
                class="flex-1 rounded-xl py-2 transition"
                :class="
                  mode === 'register'
                    ? 'bg-card font-medium text-ink shadow-sm ring-1 ring-line-soft'
                    : 'text-ink-3 hover:text-ink-2'
                "
                @click="switchMode('register')"
              >
                注册
              </button>
            </div>

            <form class="space-y-4" @submit.prevent="submit">
              <div>
                <label class="mb-1.5 block text-xs font-medium text-ink-2">
                  用户名 <span class="text-accent">*</span>
                </label>
                <input
                  v-model="username"
                  autocomplete="username"
                  autofocus
                  placeholder="3-50 位，字母 / 数字 / 下划线 / 中文"
                  class="w-full rounded-xl border border-line bg-paper px-3.5 py-2.5 text-sm text-ink outline-none transition placeholder:text-ink-4 focus:border-brand-400 focus:bg-card focus:ring-2 focus:ring-brand-100"
                />
              </div>

              <div v-if="mode === 'register'">
                <label class="mb-1.5 block text-xs font-medium text-ink-2">
                  昵称 <span class="font-normal text-ink-4">（选填）</span>
                </label>
                <input
                  v-model="nickname"
                  placeholder="怎么称呼你，留空则同用户名"
                  class="w-full rounded-xl border border-line bg-paper px-3.5 py-2.5 text-sm text-ink outline-none transition placeholder:text-ink-4 focus:border-brand-400 focus:bg-card focus:ring-2 focus:ring-brand-100"
                />
              </div>

              <div v-if="mode === 'register'">
                <label class="mb-1.5 block text-xs font-medium text-ink-2">
                  邮箱 <span class="font-normal text-ink-4">（选填，用于找回账号）</span>
                </label>
                <input
                  v-model="email"
                  type="email"
                  autocomplete="email"
                  placeholder="填写后可通过邮箱找回账号"
                  class="w-full rounded-xl border border-line bg-paper px-3.5 py-2.5 text-sm text-ink outline-none transition placeholder:text-ink-4 focus:border-brand-400 focus:bg-card focus:ring-2 focus:ring-brand-100"
                />
              </div>

              <div>
                <div class="mb-1.5 flex items-center justify-between">
                  <label class="block text-xs font-medium text-ink-2">
                    密码 <span class="text-accent">*</span>
                  </label>
                  <RouterLink
                    v-if="mode === 'login'"
                    to="/forgot-password"
                    class="text-xs text-ink-4 transition hover:text-brand-700"
                  >
                    忘记密码？
                  </RouterLink>
                </div>
                <input
                  v-model="password"
                  type="password"
                  :autocomplete="mode === 'login' ? 'current-password' : 'new-password'"
                  placeholder="至少 6 位"
                  class="w-full rounded-xl border border-line bg-paper px-3.5 py-2.5 text-sm text-ink outline-none transition placeholder:text-ink-4 focus:border-brand-400 focus:bg-card focus:ring-2 focus:ring-brand-100"
                />
              </div>

              <div v-if="mode === 'register'">
                <label class="mb-1.5 block text-xs font-medium text-ink-2">
                  确认密码 <span class="text-accent">*</span>
                </label>
                <input
                  v-model="confirmPassword"
                  type="password"
                  autocomplete="new-password"
                  placeholder="再输一次密码"
                  class="w-full rounded-xl border border-line bg-paper px-3.5 py-2.5 text-sm text-ink outline-none transition placeholder:text-ink-4 focus:border-brand-400 focus:bg-card focus:ring-2 focus:ring-brand-100"
                />
              </div>

              <button
                type="submit"
                :disabled="submitting"
                class="w-full rounded-xl bg-brand py-2.5 text-sm font-medium text-white shadow-card transition hover:bg-brand-800 disabled:opacity-50"
              >
                {{
                  submitting ? '提交中…' : mode === 'login' ? '登录' : '注册并登录'
                }}
              </button>
            </form>

            <p v-if="mode === 'login'" class="mt-3 text-center text-xs text-ink-4">
              还没有账号？
              <button class="font-medium text-brand-700 hover:underline" @click="switchMode('register')">
                免费注册
              </button>
            </p>
            <p v-else class="mt-3 text-center text-xs text-ink-4">
              已有账号？
              <button class="font-medium text-brand-700 hover:underline" @click="switchMode('login')">
                去登录
              </button>
            </p>

            <!-- 演示账号 -->
            <div v-if="mode === 'login'" class="mt-6 border-t border-line-soft pt-4">
              <button
                class="flex w-full items-center justify-between text-xs text-ink-3 transition hover:text-ink-2"
                @click="demoOpen = !demoOpen"
              >
                <span>使用演示账号体验</span>
                <span class="text-[10px] text-ink-4">{{ demoOpen ? '收起 ⌃' : '展开 ⌄' }}</span>
              </button>
              <div v-if="demoOpen" class="mt-2.5 space-y-1.5">
                <button
                  class="flex w-full items-center gap-2 rounded-xl border border-line bg-paper px-3 py-2 text-left text-xs transition hover:border-brand-200 hover:bg-brand-50/40"
                  @click="fillDemo('admin', 'admin123456')"
                >
                  <span class="rounded-md bg-accent-50 px-1.5 py-0.5 text-[10px] font-medium text-accent-800">
                    管理员
                  </span>
                  <span class="text-ink-2">admin / admin123456</span>
                  <span class="ml-auto text-[10px] text-ink-4">点击填充 ›</span>
                </button>
                <button
                  class="flex w-full items-center gap-2 rounded-xl border border-line bg-paper px-3 py-2 text-left text-xs transition hover:border-brand-200 hover:bg-brand-50/40"
                  @click="fillDemo('demo', 'demo123456')"
                >
                  <span class="rounded-md bg-brand-50 px-1.5 py-0.5 text-[10px] font-medium text-brand-800">
                    演示账号
                  </span>
                  <span class="text-ink-2">demo / demo123456</span>
                  <span class="ml-auto text-[10px] text-ink-4">点击填充 ›</span>
                </button>
                <p class="text-[10px] leading-5 text-ink-4">
                  管理员账号可体验管理中心全部功能；演示账号已预置个人笔记，可体验收藏、上传与笔记功能。
                </p>
              </div>
            </div>

            <p class="mt-6 text-center text-[11px] leading-5 text-ink-4">
              登录后解锁个人文献库、收藏、上传与笔记功能。
            </p>
          </div>
        </div>
      </section>
    </div>
  </div>
</template>
