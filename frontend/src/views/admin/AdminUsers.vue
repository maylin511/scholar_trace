<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'

import { fetchUsers, resetUserPassword, setUserStatus } from '@/api/admin'

const items = ref<Record<string, any>[]>([])
const total = ref(0)
const page = ref(1)
const size = 20
const keyword = ref('')
const loading = ref(false)

async function load() {
  loading.value = true
  try {
    const res = await fetchUsers({
      keyword: keyword.value.trim() || undefined,
      page: page.value,
      size,
    })
    items.value = res.items
    total.value = res.total
  } catch {
    ElMessage.error('加载失败')
  } finally {
    loading.value = false
  }
}

async function toggleStatus(row: Record<string, any>) {
  const next = row.status === 1 ? 0 : 1
  try {
    await ElMessageBox.confirm(
      next === 0 ? `确定禁用用户「${row.username}」？禁用后将无法登录与问答。` : `确定启用「${row.username}」？`,
      '修改用户状态',
      { type: 'warning' },
    )
    await setUserStatus(row.id, next)
    ElMessage.success('已更新')
    await load()
  } catch (err) {
    if (err !== 'cancel') ElMessage.error('操作失败')
  }
}

async function resetPassword(row: Record<string, any>) {
  try {
    const { value } = await ElMessageBox.prompt(`为「${row.username}」设置新密码（至少 6 位）`, '重置密码', {
      inputValidator: (v) => (v && v.length >= 6 ? true : '至少 6 位'),
    })
    await resetUserPassword(row.id, value)
    ElMessage.success('密码已重置')
  } catch (err) {
    if (err !== 'cancel') ElMessage.error('操作失败')
  }
}

onMounted(load)
</script>

<template>
  <div class="space-y-4">
    <div class="flex flex-wrap items-center justify-between gap-3">
      <h1 class="text-lg font-semibold text-ink">用户管理</h1>
      <div class="flex items-center gap-2">
        <input
          v-model="keyword"
          placeholder="搜索用户名"
          class="w-44 rounded-lg border border-line bg-card px-3 py-1.5 text-sm outline-none focus:border-brand-400"
          @keydown.enter="page = 1; load()"
        />
        <button class="rounded-lg bg-brand px-3.5 py-1.5 text-sm text-white" @click="page = 1; load()">
          查询
        </button>
      </div>
    </div>

    <el-table :data="items" v-loading="loading" size="small" stripe>
      <el-table-column prop="id" label="ID" width="64" />
      <el-table-column prop="username" label="用户名" min-width="140" />
      <el-table-column prop="nickname" label="昵称" min-width="120" />
      <el-table-column prop="role" label="角色" width="90">
        <template #default="{ row }">
          <el-tag size="small" :type="row.role === 'admin' ? 'warning' : 'info'">{{ row.role }}</el-tag>
        </template>
      </el-table-column>
      <el-table-column prop="status" label="状态" width="80">
        <template #default="{ row }">
          <el-tag size="small" :type="row.status === 1 ? 'success' : 'danger'">
            {{ row.status === 1 ? '正常' : '禁用' }}
          </el-tag>
        </template>
      </el-table-column>
      <el-table-column prop="created_at" label="注册时间" width="170" />
      <el-table-column label="操作" width="190" fixed="right">
        <template #default="{ row }">
          <el-button size="small" @click="toggleStatus(row)">
            {{ row.status === 1 ? '禁用' : '启用' }}
          </el-button>
          <el-button size="small" @click="resetPassword(row)">重置密码</el-button>
        </template>
      </el-table-column>
    </el-table>

    <div class="flex justify-end">
      <el-pagination
        v-model:current-page="page"
        :page-size="size"
        :total="total"
        layout="total, prev, pager, next"
        @current-change="load"
      />
    </div>
  </div>
</template>
