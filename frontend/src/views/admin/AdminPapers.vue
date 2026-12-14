<script setup lang="ts">
import { onMounted, reactive, ref } from 'vue'
import { ElMessage } from 'element-plus'

import {
  fetchMyPapers,
  regenerateMySummary,
  reparseMyPaper,
  type MyPaper,
} from '@/api/me'
import { deleteUpload, updatePaperMeta } from '@/api/uploads'

const items = ref<MyPaper[]>([])
const total = ref(0)
const page = ref(1)
const size = 20
const keyword = ref('')
const chunkStatus = ref('')
const loading = ref(false)

const dialogVisible = ref(false)
const editing = ref<MyPaper | null>(null)
const form = reactive({
  title: '',
  venue: '',
  year: null as number | null,
  lang: 'en',
  abstract: '',
  keywordsText: '',
  doi: '',
})

async function load() {
  loading.value = true
  try {
    const res = await fetchMyPapers({
      keyword: keyword.value.trim() || undefined,
      chunk_status: chunkStatus.value || undefined,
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

function openEdit(row: MyPaper) {
  editing.value = row
  form.title = row.title
  form.venue = row.venue ?? ''
  form.year = row.year
  form.lang = row.lang
  form.doi = row.doi ?? ''
  const kws = row.keywords
  form.keywordsText = Array.isArray(kws) ? kws.join(', ') : ''
  form.abstract = ''
  dialogVisible.value = true
}

async function save() {
  if (!editing.value) return
  try {
    const keywords = form.keywordsText
      .split(/[,，;；]/)
      .map((s) => s.trim())
      .filter(Boolean)
    await updatePaperMeta(editing.value.id, {
      title: form.title,
      venue: form.venue || undefined,
      year: form.year || undefined,
      lang: form.lang as 'zh' | 'en' | 'mixed',
      keywords: keywords.length ? keywords : undefined,
      doi: form.doi || undefined,
    })
    ElMessage.success('已保存')
    dialogVisible.value = false
    await load()
  } catch (e: any) {
    ElMessage.error(e?.response?.data?.detail || '保存失败')
  }
}

async function handleReparse(row: MyPaper) {
  if (row.owner_id !== getMyId()) {
    ElMessage.warning('仅可重解析自己上传的文献')
    return
  }
  try {
    await reparseMyPaper(row.id)
    ElMessage.success('已加入解析队列')
    await load()
  } catch (e: any) {
    ElMessage.error(e?.response?.data?.detail || '操作失败')
  }
}

async function handleRegen(row: MyPaper) {
  if (row.owner_id !== getMyId()) {
    ElMessage.warning('仅可重新生成自己文献的摘要')
    return
  }
  try {
    ElMessage.info('正在重新生成摘要（可能需要 10~30 秒）…')
    await regenerateMySummary(row.id)
    ElMessage.success('摘要已更新')
  } catch (e: any) {
    ElMessage.error(e?.response?.data?.detail || '生成失败')
  }
}

async function handleDelete(row: MyPaper) {
  if (row.owner_id !== getMyId()) {
    ElMessage.warning('仅可删除自己上传的文献')
    return
  }
  try {
    await deleteUpload(row.id)
    ElMessage.success('文献已删除')
    await load()
  } catch (e: any) {
    ElMessage.error(e?.response?.data?.detail || '删除失败')
  }
}

import { useAuthStore } from '@/stores/auth'
const auth = useAuthStore()
function getMyId() {
  return auth.user?.id ?? 0
}

const CHUNK_STATUS_LABELS: Record<string, string> = {
  pending: '待解析',
  parsing: '解析中',
  indexing: '入库中',
  ready: '已就绪',
  failed: '失败',
}

onMounted(async () => {
  await auth.restore()
  await load()
})
</script>

<template>
  <div class="space-y-4">
    <div class="flex flex-wrap items-center justify-between gap-3">
      <h1 class="text-lg font-semibold text-ink">文献管理</h1>
      <div class="flex flex-wrap items-center gap-2">
        <input
          v-model="keyword"
          placeholder="搜索标题/期刊"
          class="w-48 rounded-lg border border-line bg-card px-3 py-1.5 text-sm outline-none focus:border-brand-400"
          @keydown.enter="page = 1; load()"
        />
        <select v-model="chunkStatus" class="rounded-lg border border-line bg-card px-2.5 py-1.5 text-sm">
          <option value="">全部状态</option>
          <option value="ready">已就绪</option>
          <option value="pending">待解析</option>
          <option value="parsing">解析中</option>
          <option value="indexing">入库中</option>
          <option value="failed">失败</option>
        </select>
        <button class="rounded-lg bg-brand px-3.5 py-1.5 text-sm text-white" @click="page = 1; load()">
          查询
        </button>
        <RouterLink
          to="/library"
          class="rounded-lg border border-brand-300 bg-brand-50 px-3.5 py-1.5 text-sm text-brand-800 hover:bg-brand-100"
        >
          上传文献
        </RouterLink>
      </div>
    </div>

    <el-table :data="items" v-loading="loading" size="small" stripe class="rounded-2xl">
      <el-table-column prop="id" label="ID" width="56" />
      <el-table-column label="标题" min-width="280" show-overflow-tooltip>
        <template #default="{ row }">
          <RouterLink :to="`/papers/${row.id}`" class="text-brand-700 hover:underline">
            {{ row.title }}
          </RouterLink>
        </template>
      </el-table-column>
      <el-table-column prop="year" label="年份" width="64" />
      <el-table-column prop="lang" label="语言" width="56" />
      <el-table-column prop="category" label="分类" width="100" />
      <el-table-column label="解析状态" width="90">
        <template #default="{ row }">
          <span
            class="rounded-full px-2 py-0.5 text-[10px]"
            :class="
              row.chunk_status === 'ready'
                ? 'bg-emerald-50 text-emerald-700'
                : row.chunk_status === 'failed'
                  ? 'bg-rose-50 text-rose-600'
                  : 'bg-amber-50 text-amber-700'
            "
          >
            {{ CHUNK_STATUS_LABELS[row.chunk_status] ?? row.chunk_status }}
          </span>
        </template>
      </el-table-column>
      <el-table-column label="来源" width="80">
        <template #default="{ row }">
          <span v-if="row.space_id" class="text-[10px] text-brand-700">空间共享</span>
          <span v-else class="text-[10px] text-ink-4">个人</span>
        </template>
      </el-table-column>
      <el-table-column label="操作" width="200" fixed="right">
        <template #default="{ row }">
          <button class="text-xs text-brand-700 hover:underline mr-2" @click="openEdit(row)">编辑</button>
          <button
            v-if="row.owner_id === getMyId()"
            class="text-xs text-ink-3 hover:text-brand-700 mr-2"
            @click="handleReparse(row)"
          >
            重解析
          </button>
          <button
            v-if="row.owner_id === getMyId()"
            class="text-xs text-ink-3 hover:text-brand-700 mr-2"
            @click="handleRegen(row)"
          >
            重摘要
          </button>
          <button
            v-if="row.owner_id === getMyId()"
            class="text-xs text-ink-3 hover:text-rose-600"
            @click="handleDelete(row)"
          >
            删除
          </button>
        </template>
      </el-table-column>
    </el-table>

    <!-- 分页 -->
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

    <!-- 编辑弹窗 -->
    <el-dialog v-model="dialogVisible" title="编辑文献元数据" width="560px" :close-on-click-modal="false">
      <el-form label-width="80px" label-position="left">
        <el-form-item label="标题">
          <el-input v-model="form.title" />
        </el-form-item>
        <el-form-item label="期刊">
          <el-input v-model="form.venue" placeholder="如：ACL 2024" />
        </el-form-item>
        <el-form-item label="年份">
          <el-input v-model.number="form.year" type="number" placeholder="如：2024" />
        </el-form-item>
        <el-form-item label="DOI">
          <el-input v-model="form.doi" placeholder="如：10.3969/j.issn..." />
        </el-form-item>
        <el-form-item label="关键词">
          <el-input v-model="form.keywordsText" placeholder="逗号分隔，如：RAG, 检索增强, 大语言模型" />
        </el-form-item>
        <el-form-item label="语言">
          <el-select v-model="form.lang" style="width: 160px">
            <el-option label="英文" value="en" />
            <el-option label="中文" value="zh" />
            <el-option label="中英混合" value="mixed" />
          </el-select>
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="dialogVisible = false">取消</el-button>
        <el-button type="primary" @click="save">保存</el-button>
      </template>
    </el-dialog>
  </div>
</template>
