<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'

import { createSpace, deleteSpace, fetchSpaces, type SpaceData } from '@/api/space'
import { useAuthStore } from '@/stores/auth'

const auth = useAuthStore()
const router = useRouter()
const spaces = ref<SpaceData[]>([])
const loading = ref(false)
const showCreate = ref(false)
const form = ref({ name: '', description: '' })
const creating = ref(false)

onMounted(async () => {
  await auth.restore()
  if (!auth.isLoggedIn) return
  await load()
})

async function load() {
  loading.value = true
  try {
    spaces.value = await fetchSpaces()
  } catch {
    spaces.value = []
  } finally {
    loading.value = false
  }
}

async function handleCreate() {
  if (!form.value.name.trim()) {
    ElMessage.warning('请输入空间名称')
    return
  }
  creating.value = true
  try {
    const sp = await createSpace(form.value.name.trim(), form.value.description.trim() || undefined)
    ElMessage.success('空间创建成功')
    showCreate.value = false
    form.value = { name: '', description: '' }
    router.push(`/spaces/${sp.id}`)
  } catch (e: any) {
    ElMessage.error(e?.response?.data?.detail || '创建失败')
  } finally {
    creating.value = false
  }
}

async function handleDelete(sp: SpaceData) {
  try {
    await ElMessageBox.confirm(`确定删除空间「${sp.name}」？空间内文献不会被删除，但将解除关联。`, '删除空间', {
      type: 'warning',
      confirmButtonText: '删除',
      cancelButtonText: '取消',
    })
    await deleteSpace(sp.id)
    ElMessage.success('空间已删除')
    await load()
  } catch (e: any) {
    if (e !== 'cancel' && e?.message !== 'cancel') {
      ElMessage.error(e?.response?.data?.detail || '删除失败')
    }
  }
}
</script>

<template>
  <div class="space-y-5">
    <div class="flex items-center justify-between">
      <div>
        <h1 class="text-lg font-semibold text-ink">课题空间</h1>
        <p class="text-xs text-ink-4 mt-0.5">与课题组成员共享文献、笔记和 AI 问答</p>
      </div>
      <button
        class="rounded-lg bg-brand px-4 py-2 text-sm font-medium text-white hover:bg-brand-dark transition"
        @click="showCreate = true"
      >
        + 创建空间
      </button>
    </div>

    <!-- Not logged in -->
    <div
      v-if="!auth.loading && !auth.isLoggedIn"
      class="flex flex-col items-center gap-3 rounded-2xl border border-dashed border-line-strong bg-card py-16 text-center"
    >
      <p class="text-sm text-ink-3">登录后即可使用课题空间</p>
      <RouterLink to="/login" class="rounded-lg bg-brand px-4 py-2 text-sm text-white">去登录</RouterLink>
    </div>

    <!-- Loading -->
    <div v-else-if="loading" class="grid grid-cols-1 gap-5 sm:grid-cols-2 lg:grid-cols-3">
      <div v-for="i in 3" :key="i" class="h-48 animate-pulse rounded-2xl border border-line bg-card"></div>
    </div>

    <!-- Empty -->
    <div
      v-else-if="!spaces.length"
      class="flex flex-col items-center gap-3 rounded-2xl border border-dashed border-line-strong bg-card py-16 text-center"
    >
      <p class="text-sm text-ink-3">还没有加入任何课题空间</p>
      <p class="text-xs text-ink-4">创建一个空间，邀请课题组成员加入</p>
    </div>

    <!-- Space cards -->
    <div v-else class="grid grid-cols-1 gap-5 sm:grid-cols-2 lg:grid-cols-3">
      <div
        v-for="sp in spaces"
        :key="sp.id"
        class="group rounded-2xl border border-line bg-card p-5 hover:border-brand hover:shadow-md transition cursor-pointer"
        @click="router.push(`/spaces/${sp.id}`)"
      >
        <div class="flex items-start justify-between">
          <div class="flex items-center gap-3">
            <div class="flex h-10 w-10 items-center justify-center rounded-xl bg-brand/10 text-brand font-semibold">
              {{ sp.name.charAt(0) }}
            </div>
            <div>
              <h3 class="font-medium text-ink">{{ sp.name }}</h3>
              <span
                class="text-[10px] font-medium px-1.5 py-0.5 rounded"
                :class="sp.my_role === 'admin' ? 'bg-brand/10 text-brand' : 'bg-ink-1/10 text-ink-3'"
              >
                {{ sp.my_role === 'admin' ? '管理员' : '成员' }}
              </span>
            </div>
          </div>
          <button
            v-if="sp.owner_id === auth.user?.id"
            class="text-ink-4 hover:text-danger opacity-0 group-hover:opacity-100 transition text-xs"
            @click.stop="handleDelete(sp)"
          >
            删除
          </button>
        </div>
        <p class="text-sm text-ink-3 mt-3 line-clamp-2">{{ sp.description || '暂无描述' }}</p>
        <div class="flex items-center gap-4 mt-4 text-xs text-ink-4">
          <span>{{ sp.member_count }} 成员</span>
          <span>{{ sp.paper_count }} 文献</span>
          <span>{{ sp.note_count }} 笔记</span>
        </div>
      </div>
    </div>

    <!-- Create dialog -->
    <ElDialog v-model="showCreate" title="创建课题空间" width="460px" :close-on-click-modal="false">
      <div class="space-y-4">
        <div>
          <label class="block text-sm font-medium text-ink mb-1">空间名称</label>
          <ElInput v-model="form.name" placeholder="如：大语言模型研究组" maxlength="50" />
        </div>
        <div>
          <label class="block text-sm font-medium text-ink mb-1">描述（选填）</label>
          <ElInput
            v-model="form.description"
            type="textarea"
            :rows="3"
            placeholder="课题组共享文献与笔记"
            maxlength="200"
          />
        </div>
      </div>
      <template #footer>
        <ElButton @click="showCreate = false">取消</ElButton>
        <ElButton type="primary" :loading="creating" @click="handleCreate">创建</ElButton>
      </template>
    </ElDialog>
  </div>
</template>
