<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { ElMessage } from 'element-plus'

import { fetchMyJobs, reparseMyPaper, type MyJob } from '@/api/me'
import { useAuthStore } from '@/stores/auth'

const auth = useAuthStore()
const items = ref<MyJob[]>([])
const total = ref(0)
const page = ref(1)
const size = 20
const status = ref('')
const loading = ref(false)

const STATUS_LABELS: Record<string, string> = {
  queued: '排队中',
  parsing: '解析中',
  indexing: '入库中',
  done: '已完成',
  failed: '失败',
}

async function load() {
  loading.value = true
  try {
    const res = await fetchMyJobs({ status: status.value || undefined, page: page.value, size })
    items.value = res.items
    total.value = res.total
  } catch {
    ElMessage.error('加载失败')
  } finally {
    loading.value = false
  }
}

async function retry(row: MyJob) {
  try {
    await reparseMyPaper(row.paper_id)
    ElMessage.success('已重新排队')
    await load()
  } catch (e: any) {
    ElMessage.error(e?.response?.data?.detail || '操作失败')
  }
}

onMounted(async () => {
  await auth.restore()
  await load()
})
</script>

<template>
  <div class="space-y-4">
    <div class="flex flex-wrap items-center justify-between gap-3">
      <div>
        <h1 class="text-lg font-semibold text-ink">解析任务</h1>
        <p class="mt-0.5 text-xs text-ink-4">查看你上传和空间共享文献的解析进度</p>
      </div>
      <div class="flex items-center gap-2">
        <select v-model="status" class="rounded-lg border border-line bg-card px-2.5 py-1.5 text-sm" @change="page = 1; load()">
          <option value="">全部状态</option>
          <option value="queued">排队中</option>
          <option value="parsing">解析中</option>
          <option value="indexing">入库中</option>
          <option value="done">已完成</option>
          <option value="failed">失败</option>
        </select>
        <button class="rounded-lg border border-line bg-card px-3 py-1.5 text-sm" @click="load">刷新</button>
      </div>
    </div>

    <el-table :data="items" v-loading="loading" size="small" stripe class="rounded-2xl">
      <el-table-column prop="id" label="ID" width="56" />
      <el-table-column label="文献标题" min-width="280" show-overflow-tooltip>
        <template #default="{ row }">
          <RouterLink :to="`/papers/${row.paper_id}`" class="text-brand-700 hover:underline">
            {{ row.paper_title || `#${row.paper_id}` }}
          </RouterLink>
        </template>
      </el-table-column>
      <el-table-column label="状态" width="90">
        <template #default="{ row }">
          <span
            class="rounded-full px-2 py-0.5 text-[10px]"
            :class="
              row.status === 'done'
                ? 'bg-emerald-50 text-emerald-700'
                : row.status === 'failed'
                  ? 'bg-rose-50 text-rose-600'
                  : 'bg-amber-50 text-amber-700'
            "
          >
            {{ STATUS_LABELS[row.status] ?? row.status }}
          </span>
        </template>
      </el-table-column>
      <el-table-column prop="attempts" label="尝试次数" width="80" />
      <el-table-column prop="error" label="错误信息" min-width="200" show-overflow-tooltip />
      <el-table-column prop="created_at" label="创建时间" width="170" />
      <el-table-column prop="finished_at" label="完成时间" width="170" />
      <el-table-column label="操作" width="90" fixed="right">
        <template #default="{ row }">
          <button
            v-if="row.status === 'failed'"
            class="text-xs text-brand-700 hover:underline"
            @click="retry(row)"
          >
            重试
          </button>
        </template>
      </el-table-column>
    </el-table>

    <div v-if="total > size" class="flex items-center justify-center gap-2">
      <button
        v-for="p in Math.ceil(total / size)"
        :key="p"
        class="rounded-lg px-3 py-1 text-sm"
        :class="page === p ? 'bg-brand text-white' : 'bg-card text-ink-3 ring-1 ring-line'"
        @click="page = p; load()"
      >
        {{ p }}
      </button>
    </div>
  </div>
</template>
