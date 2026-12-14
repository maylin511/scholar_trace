<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'

import { resetPassword, verifyResetToken } from '@/api/auth'

const route = useRoute()
const router = useRouter()

const token = ref(String(route.query.token || ''))
const status = ref<'verifying' | 'valid' | 'invalid' | 'success'>('verifying')
const username = ref('')
const newPassword = ref('')
const confirmPassword = ref('')
const submitting = ref(false)

onMounted(async () => {
  if (!token.value) {
    status.value = 'invalid'
    return
  }
  try {
    const res = await verifyResetToken(token.value)
    username.value = res.username
    status.value = 'valid'
  } catch {
    status.value = 'invalid'
  }
})

async function submit() {
  if (!newPassword.value || newPassword.value.length < 6) {
    ElMessage.warning('密码至少 6 位')
    return
  }
  if (newPassword.value !== confirmPassword.value) {
    ElMessage.warning('两次输入的密码不一致')
    return
  }
  submitting.value = true
  try {
    await resetPassword(token.value, newPassword.value)
    status.value = 'success'
    ElMessage.success('密码已重置')
    setTimeout(() => router.push('/login'), 2000)
  } catch {
    ElMessage.error('重置失败，链接可能已过期')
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
        <!-- 验证中 -->
        <div v-if="status === 'verifying'" class="py-12 text-center">
          <div class="mx-auto h-8 w-8 animate-spin rounded-full border-2 border-brand-200 border-t-brand"></div>
          <p class="mt-4 text-sm text-ink-3">正在验证重置链接…</p>
        </div>

        <!-- 无效/过期 -->
        <div v-else-if="status === 'invalid'" class="py-8 text-center">
          <p class="text-3xl">⚠️</p>
          <h1 class="mt-4 font-display text-xl font-semibold text-ink">链接无效或已过期</h1>
          <p class="mt-2 text-sm text-ink-3">重置链接可能已使用或超过 30 分钟有效期</p>
          <RouterLink
            to="/forgot-password"
            class="mt-6 inline-block rounded-xl bg-brand px-5 py-2.5 text-sm font-medium text-white transition hover:bg-brand-800"
          >
            重新申请重置链接
          </RouterLink>
        </div>

        <!-- 成功 -->
        <div v-else-if="status === 'success'" class="py-8 text-center">
          <p class="text-3xl">✓</p>
          <h1 class="mt-4 font-display text-xl font-semibold text-ink">密码已重置</h1>
          <p class="mt-2 text-sm text-ink-3">即将跳转到登录页…</p>
        </div>

        <!-- 有效：输入新密码 -->
        <div v-else>
          <div class="mb-6 text-center">
            <span
              class="mx-auto flex h-12 w-12 items-center justify-center rounded-2xl bg-brand-100 font-display text-xl font-bold text-brand-800"
            >
              溯
            </span>
            <h1 class="mt-4 font-display text-2xl font-semibold text-ink">重置密码</h1>
            <p class="mt-1.5 text-sm text-ink-3">
              正在为 <span class="font-medium text-ink-2">@{{ username }}</span> 重置密码
            </p>
          </div>

          <form class="space-y-4" @submit.prevent="submit">
            <div>
              <label class="mb-1.5 block text-xs font-medium text-ink-2">
                新密码 <span class="text-accent">*</span>
              </label>
              <input
                v-model="newPassword"
                type="password"
                autocomplete="new-password"
                placeholder="至少 6 位"
                class="w-full rounded-xl border border-line bg-paper px-3.5 py-2.5 text-sm text-ink outline-none transition placeholder:text-ink-4 focus:border-brand-400 focus:bg-card focus:ring-2 focus:ring-brand-100"
              />
            </div>
            <div>
              <label class="mb-1.5 block text-xs font-medium text-ink-2">
                确认新密码 <span class="text-accent">*</span>
              </label>
              <input
                v-model="confirmPassword"
                type="password"
                autocomplete="new-password"
                placeholder="再输一次"
                class="w-full rounded-xl border border-line bg-paper px-3.5 py-2.5 text-sm text-ink outline-none transition placeholder:text-ink-4 focus:border-brand-400 focus:bg-card focus:ring-2 focus:ring-brand-100"
              />
            </div>
            <button
              type="submit"
              :disabled="submitting"
              class="w-full rounded-xl bg-brand py-2.5 text-sm font-medium text-white shadow-card transition hover:bg-brand-800 disabled:opacity-50"
            >
              {{ submitting ? '重置中…' : '重置密码' }}
            </button>
          </form>
        </div>
      </div>
    </div>
  </div>
</template>
