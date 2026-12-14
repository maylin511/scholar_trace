<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'

import { fetchPapers } from '@/api/papers'
import {
  addSpaceMember,
  fetchSpaceDetail,
  removeSpaceMember,
  updateMemberRole,
  updateSpace,
  type SpaceDetailData,
  type SpaceMemberData,
} from '@/api/space'
import { fetchNotes } from '@/api/notes'
import PaperCard from '@/components/PaperCard.vue'
import { useAuthStore } from '@/stores/auth'
import type { PaperCardData } from '@/types'

const route = useRoute()
const router = useRouter()
const auth = useAuthStore()

const space = ref<SpaceDetailData | null>(null)
const loading = ref(true)
const activeTab = ref<'papers' | 'notes' | 'members'>('papers')

// Papers
const papers = ref<PaperCardData[]>([])
const papersLoading = ref(false)

// Notes
const notes = ref<any[]>([])
const notesLoading = ref(false)

// Members
const showAddMember = ref(false)
const addForm = ref({ username: '', role: 'member' as 'member' | 'admin' })
const adding = ref(false)
const editing = ref(false)
const editForm = ref({ name: '', description: '' })

const spaceId = computed(() => Number(route.params.id))
const isAdmin = computed(() => space.value?.my_role === 'admin')

onMounted(async () => {
  await auth.restore()
  if (!auth.isLoggedIn) {
    router.push('/login')
    return
  }
  await loadSpace()
})

async function loadSpace() {
  loading.value = true
  try {
    space.value = await fetchSpaceDetail(spaceId.value)
    editForm.value = { name: space.value.name, description: space.value.description || '' }
    await loadPapers()
  } catch (e: any) {
    if (e?.response?.status === 403) {
      ElMessage.error('你不是该空间成员')
      router.push('/spaces')
    } else if (e?.response?.status === 404) {
      ElMessage.error('空间不存在')
      router.push('/spaces')
    }
  } finally {
    loading.value = false
  }
}

async function loadPapers() {
  papersLoading.value = true
  try {
    const res = await fetchPapers({ scope: 'space', space_id: spaceId.value, size: 50 })
    papers.value = res.items
  } catch {
    papers.value = []
  } finally {
    papersLoading.value = false
  }
}

async function loadNotes() {
  notesLoading.value = true
  try {
    const res = await fetchNotes({ space_id: spaceId.value, size: 50 })
    notes.value = res.items
  } catch {
    notes.value = []
  } finally {
    notesLoading.value = false
  }
}

async function onTabChange(tab: string) {
  activeTab.value = tab as any
  if (tab === 'notes' && !notes.value.length) {
    await loadNotes()
  }
}

async function handleAddMember() {
  if (!addForm.value.username.trim()) {
    ElMessage.warning('请输入用户名')
    return
  }
  adding.value = true
  try {
    await addSpaceMember(spaceId.value, addForm.value.username.trim(), addForm.value.role)
    ElMessage.success('成员添加成功')
    showAddMember.value = false
    addForm.value = { username: '', role: 'member' }
    await loadSpace()
  } catch (e: any) {
    ElMessage.error(e?.response?.data?.detail || '添加失败')
  } finally {
    adding.value = false
  }
}

async function handleRemoveMember(m: SpaceMemberData) {
  try {
    await ElMessageBox.confirm(`确定将「${m.nickname || m.username}」移出空间？`, '移除成员', {
      type: 'warning',
      confirmButtonText: '移除',
      cancelButtonText: '取消',
    })
    await removeSpaceMember(spaceId.value, m.user_id)
    ElMessage.success('已移除')
    await loadSpace()
  } catch (e: any) {
    if (e !== 'cancel' && e?.message !== 'cancel') {
      ElMessage.error(e?.response?.data?.detail || '移除失败')
    }
  }
}

async function handleRoleChange(m: SpaceMemberData, role: 'admin' | 'member') {
  try {
    await updateMemberRole(spaceId.value, m.user_id, role)
    ElMessage.success('角色已更新')
    await loadSpace()
  } catch (e: any) {
    ElMessage.error(e?.response?.data?.detail || '更新失败')
  }
}

async function handleEditSpace() {
  if (!editForm.value.name.trim()) {
    ElMessage.warning('空间名称不能为空')
    return
  }
  try {
    await updateSpace(spaceId.value, {
      name: editForm.value.name.trim(),
      description: editForm.value.description.trim() || undefined,
    })
    ElMessage.success('空间信息已更新')
    editing.value = false
    await loadSpace()
  } catch (e: any) {
    ElMessage.error(e?.response?.data?.detail || '更新失败')
  }
}

function goChat() {
  // Navigate to chat with space scope via query param
  router.push({ path: '/chat', query: { space: spaceId.value } })
}
</script>

<template>
  <div class="space-y-5">
    <!-- Loading -->
    <div v-if="loading" class="h-64 animate-pulse rounded-2xl border border-line bg-card"></div>

    <template v-else-if="space">
      <!-- Header -->
      <div class="rounded-2xl border border-line bg-card p-6">
        <div class="flex items-start justify-between">
          <div class="flex items-center gap-4">
            <div class="flex h-14 w-14 items-center justify-center rounded-2xl bg-brand/10 text-brand text-xl font-semibold">
              {{ space.name.charAt(0) }}
            </div>
            <div>
              <div class="flex items-center gap-2">
                <h1 class="text-xl font-semibold text-ink">{{ space.name }}</h1>
                <span
                  class="text-[10px] font-medium px-1.5 py-0.5 rounded"
                  :class="isAdmin ? 'bg-brand/10 text-brand' : 'bg-ink-1/10 text-ink-3'"
                >
                  {{ isAdmin ? '管理员' : '成员' }}
                </span>
              </div>
              <p class="text-sm text-ink-3 mt-1">{{ space.description || '暂无描述' }}</p>
            </div>
          </div>
          <div class="flex items-center gap-2">
            <button
              class="rounded-lg border border-line-strong px-3 py-1.5 text-sm text-ink-2 hover:bg-ink-1/5 transition"
              @click="goChat"
            >
              💬 空间问答
            </button>
            <button
              v-if="isAdmin"
              class="rounded-lg border border-line-strong px-3 py-1.5 text-sm text-ink-2 hover:bg-ink-1/5 transition"
              @click="editing = true"
            >
              编辑
            </button>
          </div>
        </div>
        <div class="flex items-center gap-6 mt-4 text-sm text-ink-4">
          <span>{{ space.member_count }} 成员</span>
          <span>{{ space.paper_count }} 文献</span>
          <span>{{ space.note_count }} 笔记</span>
        </div>
      </div>

      <!-- Tabs -->
      <div class="flex items-center gap-1 border-b border-line">
        <button
          v-for="tab in [
            { key: 'papers', label: '共享文献' },
            { key: 'notes', label: '共享笔记' },
            { key: 'members', label: '成员管理' },
          ]"
          :key="tab.key"
          class="px-4 py-2 text-sm font-medium border-b-2 transition"
          :class="activeTab === tab.key
            ? 'border-brand text-brand'
            : 'border-transparent text-ink-3 hover:text-ink'"
          @click="onTabChange(tab.key)"
        >
          {{ tab.label }}
        </button>
      </div>

      <!-- Papers tab -->
      <div v-if="activeTab === 'papers'">
        <div v-if="papersLoading" class="grid grid-cols-1 gap-5 sm:grid-cols-2 lg:grid-cols-3">
          <div v-for="i in 3" :key="i" class="h-72 animate-pulse rounded-2xl border border-line bg-card"></div>
        </div>
        <div v-else-if="papers.length" class="grid grid-cols-1 gap-5 sm:grid-cols-2 lg:grid-cols-3">
          <PaperCard v-for="paper in papers" :key="paper.id" :paper="paper" />
        </div>
        <div v-else class="rounded-2xl border border-dashed border-line-strong bg-card py-16 text-center">
          <p class="text-sm text-ink-3">空间还没有共享文献</p>
          <p class="text-xs text-ink-4 mt-1">上传文献时选择此空间即可共享</p>
        </div>
      </div>

      <!-- Notes tab -->
      <div v-if="activeTab === 'notes'">
        <div v-if="notesLoading" class="space-y-3">
          <div v-for="i in 3" :key="i" class="h-24 animate-pulse rounded-xl border border-line bg-card"></div>
        </div>
        <div v-else-if="notes.length" class="space-y-3">
          <div class="flex justify-end">
            <RouterLink
              :to="`/notes/new?space=${spaceId}`"
              class="rounded-lg bg-brand px-4 py-2 text-sm font-medium text-white hover:bg-brand-dark transition"
            >
              + 写空间笔记
            </RouterLink>
          </div>
          <RouterLink
            v-for="note in notes"
            :key="note.id"
            :to="`/notes/${note.id}`"
            class="block rounded-xl border border-line bg-card p-4 hover:border-brand transition"
          >
            <div class="flex items-center justify-between">
              <h3 class="font-medium text-ink">{{ note.title }}</h3>
              <span class="text-xs text-ink-4">{{ note.username }}</span>
            </div>
            <p class="text-sm text-ink-3 mt-1 line-clamp-2">{{ note.excerpt }}</p>
          </RouterLink>
        </div>
        <div v-else class="rounded-2xl border border-dashed border-line-strong bg-card py-16 text-center">
          <p class="text-sm text-ink-3">空间还没有共享笔记</p>
          <RouterLink
            :to="`/notes/new?space=${spaceId}`"
            class="mt-3 inline-block rounded-lg bg-brand px-4 py-2 text-sm font-medium text-white hover:bg-brand-dark transition"
          >
            写第一篇空间笔记
          </RouterLink>
        </div>
      </div>

      <!-- Members tab -->
      <div v-if="activeTab === 'members'" class="space-y-3">
        <div v-if="isAdmin" class="flex justify-end">
          <button
            class="rounded-lg bg-brand px-4 py-2 text-sm font-medium text-white hover:bg-brand-dark transition"
            @click="showAddMember = true"
          >
            + 添加成员
          </button>
        </div>
        <div
          v-for="m in space.members"
          :key="m.user_id"
          class="flex items-center justify-between rounded-xl border border-line bg-card p-4"
        >
          <div class="flex items-center gap-3">
            <div class="flex h-10 w-10 items-center justify-center rounded-full bg-ink-1/10 text-ink-2 font-medium">
              {{ (m.nickname || m.username).charAt(0) }}
            </div>
            <div>
              <div class="flex items-center gap-2">
                <span class="font-medium text-ink">{{ m.nickname || m.username }}</span>
                <span class="text-xs text-ink-4">@{{ m.username }}</span>
              </div>
              <span class="text-xs text-ink-4">{{ m.joined_at?.slice(0, 10) }} 加入</span>
            </div>
          </div>
          <div class="flex items-center gap-2">
            <ElSelect
              v-if="isAdmin && space.owner_id !== m.user_id"
              :model-value="m.role"
              size="small"
              style="width: 100px"
              @change="(v: any) => handleRoleChange(m, v)"
            >
              <ElOption label="管理员" value="admin" />
              <ElOption label="成员" value="member" />
            </ElSelect>
            <span v-else class="text-xs font-medium px-2 py-1 rounded bg-ink-1/10 text-ink-3">
              {{ m.role === 'admin' ? '管理员' : '成员' }}
            </span>
            <button
              v-if="isAdmin && space.owner_id !== m.user_id"
              class="text-xs text-ink-4 hover:text-danger transition"
              @click="handleRemoveMember(m)"
            >
              移除
            </button>
          </div>
        </div>
      </div>
    </template>

    <!-- Add member dialog -->
    <ElDialog v-model="showAddMember" title="添加成员" width="420px" :close-on-click-modal="false">
      <div class="space-y-4">
        <div>
          <label class="block text-sm font-medium text-ink mb-1">用户名</label>
          <ElInput v-model="addForm.username" placeholder="输入系统中的用户名" />
        </div>
        <div>
          <label class="block text-sm font-medium text-ink mb-1">角色</label>
          <ElSelect v-model="addForm.role" style="width: 100%">
            <ElOption label="成员" value="member" />
            <ElOption label="管理员" value="admin" />
          </ElSelect>
        </div>
      </div>
      <template #footer>
        <ElButton @click="showAddMember = false">取消</ElButton>
        <ElButton type="primary" :loading="adding" @click="handleAddMember">添加</ElButton>
      </template>
    </ElDialog>

    <!-- Edit space dialog -->
    <ElDialog v-model="editing" title="编辑空间" width="460px" :close-on-click-modal="false">
      <div class="space-y-4">
        <div>
          <label class="block text-sm font-medium text-ink mb-1">空间名称</label>
          <ElInput v-model="editForm.name" maxlength="50" />
        </div>
        <div>
          <label class="block text-sm font-medium text-ink mb-1">描述</label>
          <ElInput v-model="editForm.description" type="textarea" :rows="3" maxlength="200" />
        </div>
      </div>
      <template #footer>
        <ElButton @click="editing = false">取消</ElButton>
        <ElButton type="primary" @click="handleEditSpace">保存</ElButton>
      </template>
    </ElDialog>
  </div>
</template>
