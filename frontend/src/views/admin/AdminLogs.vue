<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { ElMessage } from 'element-plus'

import { fetchMyChatLogs, fetchMyChatMessages, exportMyChatLogsUrl, type MyChatLog } from '@/api/me'
import { useAuthStore } from '@/stores/auth'

const auth = useAuthStore()
const items = ref<MyChatLog[]>([])
const total = ref(0)
const page = ref(1)
const size = 20
const loading = ref(false)
const dialogVisible = ref(false)
const messages = ref<Record<string, any>[]>([])
const currentSession = ref<MyChatLog | null>(null)

const INTENT_LABELS: Record<string, string> = {
  locate_passage: '溯源定位',
  recommend_paper: '文献推荐',
  paper_qa: '全文问答',
  compare_papers: '文献对比',
  knowledge_qa: '文献问答',
  unknown: '意图澄清',
}

const SCOPE_LABELS: Record<string, string> = {
  private: '个人库',
  space: '空间',
  all: '全部',
}

async function load() {
  loading.value = true
  try {
    const res = await fetchMyChatLogs({ page: page.value, size })
    items.value = res.items
    total.value = res.total
  } catch {
    ElMessage.error('加载失败')
  } finally {
    loading.value = false
  }
}

async function openSession(row: MyChatLog) {
  currentSession.value = row
  try {
    messages.value = await fetchMyChatMessages(row.id)
    dialogVisible.value = true
  } catch {
    ElMessage.error('加载会话失败')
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
        <h1 class="text-lg font-semibold text-ink">问答记录</h1>
        <p class="mt-0.5 text-xs text-ink-4">查看你的所有 AI 问答会话</p>
      </div>
      <div class="flex items-center gap-2">
        <a
          :href="exportMyChatLogsUrl()"
          target="_blank"
          rel="noopener"
          class="rounded-lg border border-line bg-card px-3 py-1.5 text-sm hover:border-brand-300 hover:text-brand-800"
        >
          导出 CSV
        </a>
        <button class="rounded-lg border border-line bg-card px-3 py-1.5 text-sm" @click="load">刷新</button>
      </div>
    </div>

    <el-table :data="items" v-loading="loading" size="small" stripe class="rounded-2xl">
      <el-table-column prop="id" label="会话" width="64" />
      <el-table-column label="标题" min-width="280" show-overflow-tooltip>
        <template #default="{ row }">
          <span class="cursor-pointer text-brand-700 hover:underline" @click="openSession(row)">
            {{ row.title || '（无标题）' }}
          </span>
        </template>
      </el-table-column>
      <el-table-column label="范围" width="80">
        <template #default="{ row }">
          <span class="text-xs text-ink-3">{{ SCOPE_LABELS[row.scope] ?? row.scope }}</span>
        </template>
      </el-table-column>
      <el-table-column prop="msg_count" label="消息数" width="70" />
      <el-table-column prop="created_at" label="时间" width="170" />
      <el-table-column label="" width="80">
        <template #default="{ row }">
          <button class="text-xs text-brand-700 hover:underline" @click="openSession(row)">查看</button>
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

    <el-dialog
      v-model="dialogVisible"
      :title="`会话 #${currentSession?.id ?? ''} 回放`"
      width="720px"
    >
      <div class="max-h-[60vh] space-y-3 overflow-y-auto pr-1">
        <div v-for="msg in messages" :key="msg.id" class="flex" :class="msg.role === 'user' ? 'justify-end' : 'justify-start'">
          <div
            class="max-w-[85%] rounded-xl px-3 py-2 text-xs leading-5"
            :class="msg.role === 'user' ? 'bg-brand text-white' : 'bg-paper-2 text-ink-2'"
          >
            <div v-if="msg.role === 'assistant' && msg.intent" class="mb-0.5 text-[10px] text-ink-4">
              {{ INTENT_LABELS[msg.intent] ?? msg.intent }}
              <template v-if="msg.latency_ms"> · {{ msg.latency_ms }}ms</template>
            </div>
            <p class="whitespace-pre-line">{{ msg.content || '（空）' }}</p>
          </div>
        </div>
      </div>
    </el-dialog>
  </div>
</template>
