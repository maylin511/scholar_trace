<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { ElMessage } from 'element-plus'

import { changePassword, fetchMyStats, updateProfile, uploadAvatar, type MyStats } from '@/api/auth'
import { useAuthStore } from '@/stores/auth'

const auth = useAuthStore()

const nickname = ref('')
const bio = ref('')
const oldPassword = ref('')
const newPassword = ref('')
const confirmPassword = ref('')
const savingProfile = ref(false)
const savingPassword = ref(false)
const uploading = ref(false)
const avatarInput = ref<HTMLInputElement | null>(null)
const stats = ref<MyStats | null>(null)

const sidebar = [
  { to: '/profile', icon: '◎', label: '个人资料' },
  { to: '/favorites', icon: '♡', label: '我的收藏' },
  { to: '/my-papers', icon: '▤', label: '我的文献' },
  { to: '/notes', icon: '✎', label: '文献笔记' },
  { to: '/library', icon: '↑', label: '上传/管理' },
]

onMounted(async () => {
  await auth.restore()
  nickname.value = auth.user?.nickname || auth.user?.username || ''
  bio.value = auth.user?.bio || ''
  try {
    stats.value = await fetchMyStats()
  } catch {
    /* ignore */
  }
})

async function saveProfile() {
  if (!nickname.value.trim()) {
    ElMessage.warning('昵称不能为空')
    return
  }
  savingProfile.value = true
  try {
    const user = await updateProfile({
      nickname: nickname.value.trim(),
      bio: bio.value.trim(),
    })
    auth.applyUser(user)
    ElMessage.success('资料已更新')
  } catch {
    ElMessage.error('保存失败')
  } finally {
    savingProfile.value = false
  }
}

async function submitPassword() {
  if (!oldPassword.value || !newPassword.value) {
    ElMessage.warning('请填写旧密码和新密码')
    return
  }
  if (newPassword.value.length < 6) {
    ElMessage.warning('新密码至少 6 位')
    return
  }
  if (newPassword.value !== confirmPassword.value) {
    ElMessage.warning('两次输入的新密码不一致')
    return
  }
  savingPassword.value = true
  try {
    await changePassword(oldPassword.value, newPassword.value)
    ElMessage.success('密码已修改，下次登录请使用新密码')
    oldPassword.value = ''
    newPassword.value = ''
    confirmPassword.value = ''
  } catch (error) {
    const err = error as { response?: { data?: { detail?: string } } }
    ElMessage.error(err.response?.data?.detail ?? '修改失败')
  } finally {
    savingPassword.value = false
  }
}

function pickAvatar() {
  avatarInput.value?.click()
}

async function onAvatarChange(event: Event) {
  const input = event.target as HTMLInputElement
  const file = input.files?.[0]
  input.value = ''
  if (!file) return
  if (!/\.(png|jpe?g|webp)$/i.test(file.name)) {
    ElMessage.warning('仅支持 PNG / JPG / WEBP 图片')
    return
  }
  if (file.size > 2 * 1024 * 1024) {
    ElMessage.warning('头像不能超过 2MB')
    return
  }
  uploading.value = true
  try {
    const result = await uploadAvatar(file)
    if (auth.user) {
      auth.applyUser({ ...auth.user, avatar_url: result.avatar_url })
    }
    ElMessage.success('头像已更新')
  } catch {
    ElMessage.error('上传失败')
  } finally {
    uploading.value = false
  }
}
</script>

<template>
  <div class="space-y-5">
    <div
      v-if="!auth.loading && !auth.isLoggedIn"
      class="flex flex-col items-center gap-3 rounded-2xl border border-dashed border-line-strong bg-card py-16 text-center"
    >
      <p class="text-sm text-ink-3">登录后管理你的资料与密码</p>
      <RouterLink to="/login" class="rounded-lg bg-brand px-4 py-2 text-sm text-white">去登录</RouterLink>
    </div>

    <template v-else-if="auth.user">
      <!-- 资料头卡 -->
      <section class="rounded-3xl border border-line bg-card p-5 shadow-card sm:p-6">
        <div class="flex flex-wrap items-center gap-5">
          <div class="relative shrink-0">
            <img
              v-if="auth.user.avatar_url"
              :src="auth.user.avatar_url"
              alt="头像"
              class="h-20 w-20 rounded-full object-cover ring-2 ring-line-soft"
            />
            <span
              v-else
              class="flex h-20 w-20 items-center justify-center rounded-full bg-brand-100 font-display text-2xl font-semibold text-brand-800 ring-2 ring-brand-50"
            >
              {{ (auth.user.nickname || auth.user.username).slice(0, 1) }}
            </span>
            <button
              class="absolute -bottom-1 -right-1 flex h-7 w-7 items-center justify-center rounded-full border border-line bg-card text-[11px] text-ink-3 shadow-sm transition hover:border-brand-300 hover:text-brand-800 disabled:opacity-50"
              :disabled="uploading"
              title="更换头像"
              @click="pickAvatar"
            >
              {{ uploading ? '…' : '✎' }}
            </button>
            <input
              ref="avatarInput"
              type="file"
              accept="image/png,image/jpeg,image/webp"
              class="hidden"
              @change="onAvatarChange"
            />
          </div>

          <div class="min-w-0 flex-1">
            <div class="flex flex-wrap items-center gap-2">
              <p class="font-display text-xl font-semibold text-ink">
                {{ auth.user.nickname || auth.user.username }}
              </p>
              <span
                class="rounded-full bg-brand-50 px-2 py-0.5 text-[10px] font-medium text-brand-800 ring-1 ring-brand-100"
              >
                {{ auth.user.role === 'admin' ? '管理员' : '普通用户' }}
              </span>
            </div>
            <p class="mt-0.5 text-xs text-ink-4">@{{ auth.user.username }}</p>
            <p v-if="auth.user.bio" class="mt-1.5 line-clamp-2 text-xs leading-5 text-ink-3">
              {{ auth.user.bio }}
            </p>
          </div>

          <div class="flex gap-2">
            <div
              v-for="item in [
                { label: '文献', value: stats?.paper_count ?? '—' },
                { label: '笔记', value: stats?.note_count ?? '—' },
                { label: '问答', value: stats?.chat_count ?? '—' },
                { label: '收藏', value: stats?.favorite_count ?? '—' },
              ]"
              :key="item.label"
              class="rounded-2xl border border-line-soft bg-paper px-3 py-2 text-center"
            >
              <p class="text-[10px] text-ink-4">{{ item.label }}</p>
              <p class="mt-0.5 text-sm font-semibold text-brand-800">{{ item.value }}</p>
            </div>
          </div>
        </div>
      </section>

      <div class="grid gap-5 lg:grid-cols-[210px_1fr] lg:items-start">
        <!-- 二级导航 -->
        <aside
          class="grid grid-cols-2 gap-1 rounded-2xl border border-line bg-card p-2 shadow-card sm:grid-cols-3 lg:sticky lg:top-24 lg:block"
        >
          <RouterLink
            v-for="item in sidebar"
            :key="item.to"
            :to="item.to"
            class="flex items-center gap-2 rounded-xl px-3 py-2 text-sm text-ink-2 transition hover:bg-paper"
            active-class="!bg-brand-50 !font-medium !text-brand-800"
            :exact-active-class="item.to === '/profile' ? '!bg-brand-50 !font-medium !text-brand-800' : ''"
          >
            <span class="text-[13px]">{{ item.icon }}</span>{{ item.label }}
          </RouterLink>
          <div class="col-span-2 my-1.5 h-px bg-line-soft sm:col-span-3 lg:col-span-1"></div>
          <RouterLink
            to="/chat"
            class="flex items-center gap-2 rounded-xl px-3 py-2 text-sm text-ink-2 transition hover:bg-paper"
          >
            <span class="text-[13px]">✦</span>去问 AI
          </RouterLink>
        </aside>

        <div class="space-y-5">
          <!-- 个人资料 -->
          <section class="rounded-2xl border border-line bg-card p-5 shadow-card sm:p-6">
            <h2 class="font-display text-base font-semibold text-ink">个人资料</h2>
            <div class="mt-4 grid max-w-md gap-4">
              <div>
                <label class="mb-1.5 block text-xs font-medium text-ink-2">昵称</label>
                <input
                  v-model="nickname"
                  placeholder="怎么称呼你"
                  class="w-full rounded-xl border border-line bg-paper px-3.5 py-2.5 text-sm text-ink outline-none transition placeholder:text-ink-4 focus:border-brand-400 focus:bg-card focus:ring-2 focus:ring-brand-100"
                />
              </div>
              <div>
                <label class="mb-1.5 block text-xs font-medium text-ink-2">
                  一句话介绍 <span class="font-normal text-ink-4">（选填）</span>
                </label>
                <input
                  v-model="bio"
                  maxlength="200"
                  placeholder="比如：爱读综述的研一学生"
                  class="w-full rounded-xl border border-line bg-paper px-3.5 py-2.5 text-sm text-ink outline-none transition placeholder:text-ink-4 focus:border-brand-400 focus:bg-card focus:ring-2 focus:ring-brand-100"
                />
              </div>
              <p class="text-[11px] text-ink-4">
                用户名 @{{ auth.user.username }} 不可修改 · 头像点击左上角 ✎ 更换
              </p>
              <div class="flex justify-end border-t border-line-soft pt-4">
                <button
                  class="rounded-xl bg-brand px-4 py-2 text-sm font-medium text-white transition hover:bg-brand-800 disabled:opacity-50"
                  :disabled="savingProfile"
                  @click="saveProfile"
                >
                  {{ savingProfile ? '保存中…' : '保存资料' }}
                </button>
              </div>
            </div>
          </section>

          <!-- 修改密码 -->
          <section class="rounded-2xl border border-line bg-card p-5 shadow-card sm:p-6">
            <h2 class="font-display text-base font-semibold text-ink">修改密码</h2>
            <div class="mt-4 grid max-w-md gap-4">
              <div>
                <label class="mb-1.5 block text-xs font-medium text-ink-2">原密码</label>
                <input
                  v-model="oldPassword"
                  type="password"
                  autocomplete="current-password"
                  class="w-full rounded-xl border border-line bg-paper px-3.5 py-2.5 text-sm text-ink outline-none transition focus:border-brand-400 focus:bg-card focus:ring-2 focus:ring-brand-100"
                />
              </div>
              <div>
                <label class="mb-1.5 block text-xs font-medium text-ink-2">新密码</label>
                <input
                  v-model="newPassword"
                  type="password"
                  autocomplete="new-password"
                  placeholder="至少 6 位"
                  class="w-full rounded-xl border border-line bg-paper px-3.5 py-2.5 text-sm text-ink outline-none transition placeholder:text-ink-4 focus:border-brand-400 focus:bg-card focus:ring-2 focus:ring-brand-100"
                />
              </div>
              <div>
                <label class="mb-1.5 block text-xs font-medium text-ink-2">确认新密码</label>
                <input
                  v-model="confirmPassword"
                  type="password"
                  autocomplete="new-password"
                  placeholder="再输一次"
                  class="w-full rounded-xl border border-line bg-paper px-3.5 py-2.5 text-sm text-ink outline-none transition placeholder:text-ink-4 focus:border-brand-400 focus:bg-card focus:ring-2 focus:ring-brand-100"
                />
              </div>
              <p class="text-[11px] text-ink-4">
                忘记密码？可通过
                <RouterLink to="/forgot-password" class="text-brand-700 hover:underline">找回密码</RouterLink>
                重置
              </p>
              <div class="flex justify-end border-t border-line-soft pt-4">
                <button
                  class="rounded-xl border border-line bg-card px-4 py-2 text-sm font-medium text-ink-2 transition hover:border-brand-300 hover:text-brand-800 disabled:opacity-50"
                  :disabled="savingPassword"
                  @click="submitPassword"
                >
                  {{ savingPassword ? '提交中…' : '修改密码' }}
                </button>
              </div>
            </div>
          </section>
        </div>
      </div>
    </template>
  </div>
</template>
