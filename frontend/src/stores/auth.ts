import { computed, ref } from 'vue'
import { defineStore } from 'pinia'

import {
  fetchMe,
  login as apiLogin,
  logout as apiLogout,
  register as apiRegister,
  type UserInfo,
} from '@/api/auth'

export const useAuthStore = defineStore('auth', () => {
  // 登录态保存在 HttpOnly Cookie 中，前端只缓存用户信息
  const user = ref<UserInfo | null>(null)
  const loading = ref(false)

  const isLoggedIn = computed(() => Boolean(user.value))

  async function login(username: string, password: string) {
    user.value = await apiLogin(username, password)
    const me = await fetchMe()
    if (me) user.value = me
  }

  async function register(
    username: string,
    password: string,
    nickname?: string,
    email?: string,
  ) {
    user.value = await apiRegister(username, password, nickname, email)
    const me = await fetchMe()
    if (me) user.value = me
  }

  function applyUser(next: UserInfo) {
    user.value = next
  }

  async function logout() {
    try {
      await apiLogout()
    } finally {
      user.value = null
    }
  }

  /** 应用启动时恢复登录态（Cookie 有效则自动登录）。 */
  async function restore() {
    if (user.value) return
    loading.value = true
    try {
      user.value = await fetchMe()
    } finally {
      loading.value = false
    }
  }

  return { user, loading, isLoggedIn, login, register, logout, restore, applyUser }
})
