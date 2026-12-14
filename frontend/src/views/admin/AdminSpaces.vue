<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'

import {
  addSpaceMember,
  createSpace,
  deleteSpace,
  fetchSpaceDetail,
  fetchSpaces,
  removeSpaceMember,
  updateMemberRole,
  type SpaceData,
  type SpaceDetailData,
} from '@/api/space'
import { useAuthStore } from '@/stores/auth'

const auth = useAuthStore()
const router = useRouter()
const spaces = ref<SpaceData[]>([])
const loading = ref(false)
const showCreate = ref(false)
const createForm = ref({ name: '', description: '' })
const creating = ref(false)

// Member management
const detailVisible = ref(false)
const currentDetail = ref<SpaceDetailData | null>(null)
const showAddMember = ref(false)
const addForm = ref({ username: '', role: 'member' as 'member' | 'admin' })
const adding = ref(false)

onMounted(async () => {
  await auth.restore()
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
  if (!createForm.value.name.trim()) {
    ElMessage.warning('请输入空间名称')
    return
  }
  creating.value = true
  try {
    await createSpace(createForm.value.name.trim(), createForm.value.description.trim() || undefined)
    ElMessage.success('空间创建成功')
    showCreate.value = false
    createForm.value = { name: '', description: '' }
    await load()
  } catch (e: any) {
    ElMessage.error(e?.response?.data?.detail || '创建失败')
  } finally {
    creating.value = false
  }
}

async function handleDelete(sp: SpaceData) {
  try {
    await ElMessageBox.confirm(`确定删除空间「${sp.name}」？空间内文献不会被删除。`, '删除空间', {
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

async function openDetail(sp: SpaceData) {
  try {
    currentDetail.value = await fetchSpaceDetail(sp.id)
    detailVisible.value = true
  } catch {
    ElMessage.error('加载失败')
  }
}

async function handleAddMember() {
  if (!currentDetail.value || !addForm.value.username.trim()) {
    ElMessage.warning('请输入用户名')
    return
  }
  adding.value = true
  try {
    await addSpaceMember(currentDetail.value.id, addForm.value.username.trim(), addForm.value.role)
    ElMessage.success('成员添加成功')
    showAddMember.value = false
    addForm.value = { username: '', role: 'member' }
    currentDetail.value = await fetchSpaceDetail(currentDetail.value.id)
  } catch (e: any) {
    ElMessage.error(e?.response?.data?.detail || '添加失败')
  } finally {
    adding.value = false
  }
}

async function handleRemoveMember(userId: number, username: string) {
  if (!currentDetail.value) return
  try {
    await ElMessageBox.confirm(`确定将「${username}」移出空间？`, '移除成员', {
      type: 'warning',
      confirmButtonText: '移除',
      cancelButtonText: '取消',
    })
    await removeSpaceMember(currentDetail.value.id, userId)
    ElMessage.success('已移除')
    currentDetail.value = await fetchSpaceDetail(currentDetail.value.id)
  } catch (e: any) {
    if (e !== 'cancel' && e?.message !== 'cancel') {
      ElMessage.error(e?.response?.data?.detail || '移除失败')
    }
  }
}

async function handleRoleChange(userId: number, role: 'admin' | 'member') {
  if (!currentDetail.value) return
  try {
    await updateMemberRole(currentDetail.value.id, userId, role)
    ElMessage.success('角色已更新')
    currentDetail.value = await fetchSpaceDetail(currentDetail.value.id)
  } catch (e: any) {
    ElMessage.error(e?.response?.data?.detail || '更新失败')
  }
}
</script>

<template>
  <div class="space-y-4">
    <div class="flex flex-wrap items-center justify-between gap-3">
      <div>
        <h1 class="text-lg font-semibold text-ink">课题空间</h1>
        <p class="mt-0.5 text-xs text-ink-4">管理与查看你加入的课题空间及成员</p>
      </div>
      <button
        class="rounded-lg bg-brand px-4 py-2 text-sm font-medium text-white hover:bg-brand-dark transition"
        @click="showCreate = true"
      >
        + 创建空间
      </button>
    </div>

    <el-table :data="spaces" v-loading="loading" size="small" stripe class="rounded-2xl">
      <el-table-column prop="id" label="ID" width="56" />
      <el-table-column label="空间名称" min-width="200">
        <template #default="{ row }">
          <span class="cursor-pointer font-medium text-brand-700 hover:underline" @click="openDetail(row)">
            {{ row.name }}
          </span>
        </template>
      </el-table-column>
      <el-table-column prop="description" label="描述" min-width="200" show-overflow-tooltip />
      <el-table-column prop="member_count" label="成员数" width="80" />
      <el-table-column prop="paper_count" label="文献数" width="80" />
      <el-table-column prop="note_count" label="笔记数" width="80" />
      <el-table-column label="我的角色" width="90">
        <template #default="{ row }">
          <span
            class="rounded-full px-2 py-0.5 text-[10px]"
            :class="row.my_role === 'admin' ? 'bg-brand/10 text-brand-700' : 'bg-paper-2 text-ink-3'"
          >
            {{ row.my_role === 'admin' ? '管理员' : '成员' }}
          </span>
        </template>
      </el-table-column>
      <el-table-column label="操作" width="140" fixed="right">
        <template #default="{ row }">
          <button class="text-xs text-brand-700 hover:underline mr-2" @click="openDetail(row)">成员管理</button>
          <RouterLink :to="`/spaces/${row.id}`" class="text-xs text-ink-3 hover:text-brand-700 mr-2">详情</RouterLink>
          <button
            v-if="row.owner_id === auth.user?.id"
            class="text-xs text-ink-3 hover:text-rose-600"
            @click="handleDelete(row)"
          >
            删除
          </button>
        </template>
      </el-table-column>
    </el-table>

    <!-- 创建空间对话框 -->
    <el-dialog v-model="showCreate" title="创建课题空间" width="460px" :close-on-click-modal="false">
      <div class="space-y-4">
        <div>
          <label class="block text-sm font-medium text-ink mb-1">空间名称</label>
          <el-input v-model="createForm.name" placeholder="如：大语言模型研究组" maxlength="50" />
        </div>
        <div>
          <label class="block text-sm font-medium text-ink mb-1">描述（选填）</label>
          <el-input v-model="createForm.description" type="textarea" :rows="3" maxlength="200" />
        </div>
      </div>
      <template #footer>
        <el-button @click="showCreate = false">取消</el-button>
        <el-button type="primary" :loading="creating" @click="handleCreate">创建</el-button>
      </template>
    </el-dialog>

    <!-- 成员管理对话框 -->
    <el-dialog
      v-model="detailVisible"
      :title="`成员管理 - ${currentDetail?.name ?? ''}`"
      width="600px"
    >
      <div v-if="currentDetail" class="space-y-3">
        <div class="flex justify-end">
          <button
            v-if="currentDetail.my_role === 'admin'"
            class="rounded-lg bg-brand px-3 py-1.5 text-sm text-white hover:bg-brand-dark"
            @click="showAddMember = true"
          >
            + 添加成员
          </button>
        </div>
        <div
          v-for="m in currentDetail.members"
          :key="m.user_id"
          class="flex items-center justify-between rounded-xl border border-line bg-card p-3"
        >
          <div class="flex items-center gap-3">
            <div class="flex h-9 w-9 items-center justify-center rounded-full bg-ink-1/10 text-sm font-medium text-ink-2">
              {{ (m.nickname || m.username).charAt(0) }}
            </div>
            <div>
              <span class="font-medium text-ink">{{ m.nickname || m.username }}</span>
              <span class="ml-2 text-xs text-ink-4">@{{ m.username }}</span>
            </div>
          </div>
          <div class="flex items-center gap-2">
            <el-select
              v-if="currentDetail.my_role === 'admin' && currentDetail.owner_id !== m.user_id"
              :model-value="m.role"
              size="small"
              style="width: 100px"
              @change="(v: any) => handleRoleChange(m.user_id, v)"
            >
              <el-option label="管理员" value="admin" />
              <el-option label="成员" value="member" />
            </el-select>
            <span v-else class="text-xs px-2 py-0.5 rounded bg-paper-2 text-ink-3">
              {{ m.role === 'admin' ? '管理员' : '成员' }}
            </span>
            <button
              v-if="currentDetail.my_role === 'admin' && currentDetail.owner_id !== m.user_id"
              class="text-xs text-ink-4 hover:text-rose-600"
              @click="handleRemoveMember(m.user_id, m.nickname || m.username)"
            >
              移除
            </button>
          </div>
        </div>
      </div>
    </el-dialog>

    <!-- 添加成员对话框 -->
    <el-dialog v-model="showAddMember" title="添加成员" width="420px" :close-on-click-modal="false">
      <div class="space-y-4">
        <div>
          <label class="block text-sm font-medium text-ink mb-1">用户名</label>
          <el-input v-model="addForm.username" placeholder="输入系统中的用户名" />
        </div>
        <div>
          <label class="block text-sm font-medium text-ink mb-1">角色</label>
          <el-select v-model="addForm.role" style="width: 100%">
            <el-option label="成员" value="member" />
            <el-option label="管理员" value="admin" />
          </el-select>
        </div>
      </div>
      <template #footer>
        <el-button @click="showAddMember = false">取消</el-button>
        <el-button type="primary" :loading="adding" @click="handleAddMember">添加</el-button>
      </template>
    </el-dialog>
  </div>
</template>
