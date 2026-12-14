<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { ElMessage } from 'element-plus'

import { changePassword, updateProfile, uploadAvatar } from '@/api/auth'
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

onMounted(async () => {
  await auth.restore()
  nickname.value = auth.user?.nickname || auth.user?.username || ''
  bio.value = auth.user?.bio || ''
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
    <div>
      <h1 class="text-lg font-semibold text-ink">个人资料</h1>
      <p class="mt-0.5 text-xs text-ink-4">管理你的昵称、头像和密码</p>
    </div>

    <div class="grid gap-5 lg:grid-cols-2">
      <!-- 资料编辑 -->
      <div class="rounded-2xl border border-line bg-card p-5">
        <h2 class="text-sm font-semibold text-ink">基本信息</h2>
        <div class="mt-4 space-y-4">
          <!-- 头像 -->
          <div class="flex items-center gap-4">
            <div class="relative">
              <img
                v-if="auth.user?.avatar_url"
                :src="auth.user.avatar_url"
                class="h-16 w-16 rounded-full object-cover ring-2 ring-line"
                alt="avatar"
              />
              <div
                v-else
                class="flex h-16 w-16 items-center justify-center rounded-full bg-brand text-xl font-bold text-white"
              >
                {{ (auth.user?.nickname || auth.user?.username || '?').charAt(0) }}
              </div>
            </div>
            <button
              class="rounded-lg border border-line bg-card px-3 py-1.5 text-xs text-ink-2 hover:border-brand-300"
              :disabled="uploading"
              @click="pickAvatar"
            >
              {{ uploading ? '上传中…' : '更换头像' }}
            </button>
            <input
              ref="avatarInput"
              type="file"
              accept="image/png,image/jpeg,image/webp"
              class="hidden"
              @change="onAvatarChange"
            />
          </div>

          <!-- 昵称 -->
          <div>
            <label class="block text-xs font-medium text-ink-3 mb-1">昵称</label>
            <el-input v-model="nickname" placeholder="输入昵称" maxlength="30" />
          </div>

          <!-- 个人简介 -->
          <div>
            <label class="block text-xs font-medium text-ink-3 mb-1">个人简介</label>
            <el-input
              v-model="bio"
              type="textarea"
              :rows="3"
              placeholder="介绍一下自己…"
              maxlength="200"
            />
          </div>

          <div class="flex justify-end">
            <button
              class="rounded-lg bg-brand px-4 py-2 text-sm font-medium text-white hover:bg-brand-dark disabled:opacity-50"
              :disabled="savingProfile"
              @click="saveProfile"
            >
              {{ savingProfile ? '保存中…' : '保存资料' }}
            </button>
          </div>
        </div>
      </div>

      <!-- 修改密码 -->
      <div class="rounded-2xl border border-line bg-card p-5">
        <h2 class="text-sm font-semibold text-ink">修改密码</h2>
        <div class="mt-4 space-y-4">
          <div>
            <label class="block text-xs font-medium text-ink-3 mb-1">旧密码</label>
            <el-input v-model="oldPassword" type="password" placeholder="输入当前密码" show-password />
          </div>
          <div>
            <label class="block text-xs font-medium text-ink-3 mb-1">新密码</label>
            <el-input v-model="newPassword" type="password" placeholder="至少 6 位" show-password />
          </div>
          <div>
            <label class="block text-xs font-medium text-ink-3 mb-1">确认新密码</label>
            <el-input v-model="confirmPassword" type="password" placeholder="再次输入新密码" show-password />
          </div>
          <p class="text-[11px] text-ink-4">
            忘记密码？可通过
            <RouterLink to="/forgot-password" class="text-brand-700 hover:underline">找回密码</RouterLink>
            重置
          </p>
          <div class="flex justify-end">
            <button
              class="rounded-lg border border-line bg-card px-4 py-2 text-sm font-medium text-ink-2 hover:border-brand-300 disabled:opacity-50"
              :disabled="savingPassword"
              @click="submitPassword"
            >
              {{ savingPassword ? '提交中…' : '修改密码' }}
            </button>
          </div>
        </div>
      </div>
    </div>
  </div>
</template>
