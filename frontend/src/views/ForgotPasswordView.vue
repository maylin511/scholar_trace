<script setup lang="ts">
import { ref } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'

import { forgotPassword } from '@/api/auth'

const router = useRouter()
const identifier = ref('')
const submitting = ref(false)
const result = ref<{ message: string; link?: string } | null>(null)

async function submit() {
  if (!identifier.value.trim()) {
    ElMessage.warning('请输入用户名或邮箱')
    return
  }
  submitting.value = true
  result.value = null
  try {
    const res = await forgotPassword(identifier.value.trim())
    result.value = { message: res.message, link: res.dev_reset_link }
  } catch {
    ElMessage.error('请求失败，请稍后重试')
  } finally {
    submitting.value = false
  }
}
</script>

<template>
  <div class="relative flex min-h-screen items-center justify-center bg-paper px-4">
    <RouterLink
      to="/login"
      class="absolute left-5 top-5 z-10 rounded-full px-3 py-1.5 text-xs text-ink-3 transition hover:bg-paper-2 hover:text-brand-800"
    >
      ← 返回登录
    </RouterLink>

    <div class="w-full max-w-md">
      <div class="rounded-3xl border border-line bg-card p-8 shadow-card">
        <div class="mb-6 text-center">
          <span
            class="mx-auto flex h-12 w-12 items-center justify-center rounded-2xl bg-brand-100 font-display text-xl font-bold text-brand-800"
          >
            溯
          </span>
          <h1 class="mt-4 font-display text-2xl font-semibold text-ink">找回密码</h1>
          <p class="mt-1.5 text-sm text-ink-3">
            输入你的用户名或注册邮箱，我们将生成密码重置链接
          </p>
        </div>

        <form v-if="!result" class="space-y-4" @submit.prevent="submit">
          <div>
            <label class="mb-1.5 block text-xs font-medium text-ink-2">
              用户名 / 邮箱 <span class="text-accent">*</span>
            </label>
            <input
              v-model="identifier"
              autofocus
              placeholder="输入用户名或绑定的邮箱"
              class="w-full rounded-xl border border-line bg-paper px-3.5 py-2.5 text-sm text-ink outline-none transition placeholder:text-ink-4 focus:border-brand-400 focus:bg-card focus:ring-2 focus:ring-brand-100"
            />
          </div>
          <button
            type="submit"
            :disabled="submitting"
            class="w-full rounded-xl bg-brand py-2.5 text-sm font-medium text-white shadow-card transition hover:bg-brand-800 disabled:opacity-50"
          >
            {{ submitting ? '提交中…' : '获取重置链接' }}
          </button>
        </form>

        <div v-else class="space-y-4">
          <div class="rounded-xl border border-brand-200 bg-brand-50 px-4 py-3 text-sm text-brand-800">
            {{ result.message }}
          </div>
          <div v-if="result.link" class="space-y-2">
            <p class="text-xs text-ink-4">重置链接（邮件服务未配置时显示）：</p>
            <div class="break-all rounded-xl border border-line bg-paper px-3.5 py-2.5 text-xs text-brand-700">
              {{ result.link }}
            </div>
            <RouterLink
              :to="{ path: '/reset-password', query: { token: result.link.split('token=')[1] } }"
              class="block w-full rounded-xl bg-brand py-2.5 text-center text-sm font-medium text-white transition hover:bg-brand-800"
            >
              前往重置密码 →
            </RouterLink>
          </div>
          <button
            class="w-full rounded-xl border border-line bg-card py-2.5 text-sm font-medium text-ink-2 transition hover:border-brand-300 hover:text-brand-800"
            @click="result = null"
          >
            重新输入
          </button>
        </div>

        <p class="mt-6 text-center text-xs text-ink-4">
          想起密码了？
          <RouterLink to="/login" class="font-medium text-brand-700 hover:underline">
            返回登录
          </RouterLink>
        </p>
      </div>
    </div>
  </div>
</template>
