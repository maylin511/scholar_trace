<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'

import { fetchIndexOverview, rebuildEsIndex, rebuildMilvusIndex, type IndexOverview } from '@/api/admin'

const data = ref<IndexOverview | null>(null)
const loading = ref(false)
const rebuilding = ref(false)
const rebuildingMilvus = ref(false)

const consistent = computed(
  () =>
    data.value !== null &&
    data.value.es_chunks === data.value.mysql_chunks &&
    data.value.milvus_chunk_vectors === data.value.mysql_chunks,
)

const cards = computed(() => {
  if (!data.value) return []
  return [
    { label: 'MySQL 切片', value: data.value.mysql_chunks },
    { label: 'ES 切片索引', value: data.value.es_chunks },
    { label: 'Milvus 切片向量', value: data.value.milvus_chunk_vectors },
    { label: 'ES 文献元数据', value: data.value.es_papers },
    { label: 'Milvus 摘要向量', value: data.value.milvus_summary_vectors },
    { label: '已解析文献', value: data.value.papers_ready },
  ]
})

async function load() {
  loading.value = true
  try {
    data.value = await fetchIndexOverview()
  } catch {
    ElMessage.error('加载索引概览失败')
  } finally {
    loading.value = false
  }
}

async function rebuild() {
  try {
    await ElMessageBox.confirm(
      '将按 MySQL 数据全量重建 ES 索引（paper_chunks + papers）。重建期间检索可能短暂不完整，确定继续？',
      '重建 ES 索引',
      { type: 'warning', confirmButtonText: '开始重建' },
    )
  } catch {
    return
  }
  rebuilding.value = true
  try {
    const result = await rebuildEsIndex()
    ElMessage.success(`重建完成：chunks ${result.chunks}，papers ${result.papers}`)
    await load()
  } catch {
    ElMessage.error('重建失败')
  } finally {
    rebuilding.value = false
  }
}

async function rebuildMilvus() {
  try {
    await ElMessageBox.confirm(
      '将按 MySQL 数据重建 Milvus 切片向量与摘要向量（需要重新调用 Embedding，约 1-3 分钟，期间检索可能不完整）。确定继续？',
      '重建 Milvus 向量',
      { type: 'warning', confirmButtonText: '开始重建' },
    )
  } catch {
    return
  }
  rebuildingMilvus.value = true
  try {
    const result = await rebuildMilvusIndex()
    ElMessage.success(
      `重建完成：${result.papers} 篇切片向量，${result.summaries} 条摘要向量`,
    )
    await load()
  } catch {
    ElMessage.error('重建失败')
  } finally {
    rebuildingMilvus.value = false
  }
}

onMounted(load)
</script>

<template>
  <div class="space-y-4">
    <div class="flex flex-wrap items-center justify-between gap-3">
      <div>
        <h1 class="text-lg font-semibold text-ink">索引管理</h1>
        <p class="mt-0.5 text-xs text-ink-4">
          查看 MySQL / ES / Milvus 三处数据一致性，抽查切片质量，或按事实源重建 ES 索引。
        </p>
      </div>
      <div class="flex items-center gap-2">
        <button class="rounded-lg border border-line bg-card px-3 py-1.5 text-sm" @click="load">
          刷新
        </button>
        <el-button :loading="rebuildingMilvus" @click="rebuildMilvus">重建 Milvus 向量</el-button>
        <el-button type="primary" :loading="rebuilding" @click="rebuild">重建 ES 索引</el-button>
      </div>
    </div>

    <div
      v-if="data && !consistent"
      class="rounded-xl border border-amber-200 bg-amber-50 px-4 py-3 text-xs text-amber-700"
    >
      ⚠️ 三处数量不一致（MySQL {{ data.mysql_chunks }} / ES {{ data.es_chunks }} / Milvus
      {{ data.milvus_chunk_vectors }}），建议执行「重建 ES 索引」。
    </div>
    <div
      v-else-if="data"
      class="rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-3 text-xs text-emerald-700"
    >
      ✅ 三处数据一致（{{ data.mysql_chunks }} 个切片）。
    </div>

    <div v-loading="loading" class="grid grid-cols-2 gap-3 lg:grid-cols-3">
      <div v-for="card in cards" :key="card.label" class="rounded-2xl bg-card p-4 ring-1 ring-line">
        <p class="text-xs text-ink-4">{{ card.label }}</p>
        <p class="mt-1 text-2xl font-semibold text-ink">{{ card.value }}</p>
      </div>
    </div>

    <div class="overflow-hidden rounded-2xl bg-card ring-1 ring-line">
      <div class="border-b border-line-soft px-4 py-3 text-sm font-medium text-ink-2">
        切片质量抽查（随机 10 条）
      </div>
      <el-table :data="data?.sample_chunks ?? []" size="small" stripe>
        <el-table-column prop="id" label="ID" width="70" />
        <el-table-column prop="paper_title" label="来源论文" min-width="180" show-overflow-tooltip />
        <el-table-column prop="section_title" label="章节" width="150" show-overflow-tooltip />
        <el-table-column label="页码" width="80">
          <template #default="{ row }">p.{{ row.page_from }}-{{ row.page_to }}</template>
        </el-table-column>
        <el-table-column prop="content" label="切片内容" min-width="320" show-overflow-tooltip />
      </el-table>
    </div>
  </div>
</template>
