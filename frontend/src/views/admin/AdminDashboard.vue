<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'

import { fetchMyDashboard, type MyDashboard } from '@/api/me'

const data = ref<MyDashboard | null>(null)
const error = ref('')

const intentTotal = computed(() =>
  Object.values(data.value?.chat.intent_distribution ?? {}).reduce((a, b) => a + b, 0),
)

function percent(value: number) {
  if (!intentTotal.value) return 0
  return Math.round((value / intentTotal.value) * 100)
}

const INTENT_LABELS: Record<string, string> = {
  locate_passage: '溯源定位',
  recommend_paper: '文献推荐',
  paper_qa: '全文问答',
  compare_papers: '文献对比',
  knowledge_qa: '文献问答',
  unknown: '意图澄清',
}

const STATUS_LABELS: Record<string, string> = {
  done: '已完成',
  queued: '排队中',
  parsing: '解析中',
  indexing: '入库中',
  failed: '失败',
}

onMounted(async () => {
  try {
    data.value = await fetchMyDashboard()
  } catch {
    error.value = '加载失败，请确认已登录'
  }
})
</script>

<template>
  <div class="space-y-5">
    <div class="flex items-center justify-between">
      <h1 class="text-lg font-semibold text-ink">数据概览</h1>
      <span class="text-xs text-ink-4">个人数据统计</span>
    </div>

    <div v-if="error" class="rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-600">
      {{ error }}
    </div>

    <template v-if="data">
      <!-- 指标卡 -->
      <div class="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <div class="rounded-2xl bg-card p-4 ring-1 ring-line">
          <p class="text-xs text-ink-4">我的文献</p>
          <p class="mt-1 text-2xl font-semibold text-ink">{{ data.papers.total }}</p>
          <p class="mt-1 text-[11px] text-ink-4">
            自有 {{ data.papers.own }} 篇<span v-if="data.papers.shared"> · 空间共享 {{ data.papers.shared }} 篇</span>
          </p>
          <p class="mt-0.5 text-[11px] text-ink-4">
            已解析 {{ data.papers.ready }} · 解析中 {{ data.papers.parsing }} · 失败 {{ data.papers.failed }}
          </p>
        </div>
        <div class="rounded-2xl bg-card p-4 ring-1 ring-line">
          <p class="text-xs text-ink-4">课题空间</p>
          <p class="mt-1 text-2xl font-semibold text-ink">{{ data.spaces.count }}</p>
          <p class="mt-1 text-[11px] text-ink-4">已加入的空间数</p>
        </div>
        <div class="rounded-2xl bg-card p-4 ring-1 ring-line">
          <p class="text-xs text-ink-4">笔记</p>
          <p class="mt-1 text-2xl font-semibold text-ink">{{ data.notes.total }}</p>
          <p class="mt-1 text-[11px] text-ink-4">共享笔记 {{ data.notes.shared }} 篇</p>
        </div>
        <div class="rounded-2xl bg-card p-4 ring-1 ring-line">
          <p class="text-xs text-ink-4">问答会话</p>
          <p class="mt-1 text-2xl font-semibold text-ink">{{ data.chat.sessions }}</p>
          <p class="mt-1 text-[11px] text-ink-4">{{ data.chat.messages }} 条消息 · 今日 {{ data.chat.today }}</p>
        </div>
      </div>

      <div class="grid gap-4 lg:grid-cols-2">
        <!-- 意图分布 -->
        <div class="rounded-2xl bg-card p-4 ring-1 ring-line">
          <p class="text-sm font-semibold text-ink">AI 问答意图分布</p>
          <div v-if="Object.keys(data.chat.intent_distribution).length" class="mt-3 space-y-2">
            <div
              v-for="(value, intent) in data.chat.intent_distribution"
              :key="intent"
              class="space-y-1"
            >
              <div class="flex justify-between text-xs text-ink-3">
                <span>{{ INTENT_LABELS[intent] ?? intent }}</span>
                <span>{{ value }}（{{ percent(value) }}%）</span>
              </div>
              <div class="h-1.5 rounded-full bg-paper-2">
                <div class="h-1.5 rounded-full bg-brand-600" :style="{ width: percent(value) + '%' }"></div>
              </div>
            </div>
          </div>
          <p v-else class="mt-3 text-xs text-ink-4">暂无问答数据</p>
        </div>

        <!-- 解析任务 + 语言分布 -->
        <div class="rounded-2xl bg-card p-4 ring-1 ring-line">
          <p class="text-sm font-semibold text-ink">解析任务状态</p>
          <div class="mt-3 flex flex-wrap gap-2">
            <span
              v-for="(value, status) in data.jobs"
              :key="status"
              class="rounded-full px-2.5 py-1 text-xs"
              :class="
                status === 'done'
                  ? 'bg-emerald-50 text-emerald-700'
                  : status === 'failed'
                    ? 'bg-rose-50 text-rose-600'
                    : 'bg-paper-2 text-ink-2'
              "
            >
              {{ STATUS_LABELS[status] ?? status }}: {{ value }}
            </span>
            <span v-if="!Object.keys(data.jobs).length" class="text-xs text-ink-4">暂无任务</span>
          </div>
          <p class="mt-3 text-xs text-ink-4">
            文献语言分布：
            <span v-for="(value, lang) in data.papers.langs" :key="lang" class="mr-2">
              {{ lang }} {{ value }}
            </span>
          </p>
        </div>
      </div>

      <!-- 最近文献 -->
      <div class="grid gap-4 lg:grid-cols-2">
        <div class="rounded-2xl bg-card p-4 ring-1 ring-line">
          <div class="flex items-center justify-between">
            <p class="text-sm font-semibold text-ink">最近上传文献</p>
            <RouterLink to="/admin/papers" class="text-xs text-brand-700 hover:underline">查看全部</RouterLink>
          </div>
          <div class="mt-3 divide-y divide-line-soft">
            <RouterLink
              v-for="paper in data.recent_papers"
              :key="paper.id"
              :to="`/papers/${paper.id}`"
              class="flex items-center gap-3 py-2 text-sm hover:bg-paper"
            >
              <span class="min-w-0 flex-1 truncate text-ink-2">{{ paper.title }}</span>
              <span
                class="shrink-0 rounded-full px-2 py-0.5 text-[10px]"
                :class="
                  paper.chunk_status === 'ready'
                    ? 'bg-emerald-50 text-emerald-700'
                    : paper.chunk_status === 'failed'
                      ? 'bg-rose-50 text-rose-600'
                      : 'bg-paper-2 text-ink-3'
                "
              >
                {{ paper.chunk_status }}
              </span>
            </RouterLink>
            <p v-if="!data.recent_papers.length" class="py-4 text-xs text-ink-4">暂无文献</p>
          </div>
        </div>

        <div class="rounded-2xl bg-card p-4 ring-1 ring-line">
          <div class="flex items-center justify-between">
            <p class="text-sm font-semibold text-ink">最近笔记</p>
            <RouterLink to="/notes" class="text-xs text-brand-700 hover:underline">查看全部</RouterLink>
          </div>
          <div class="mt-3 divide-y divide-line-soft">
            <RouterLink
              v-for="note in data.recent_notes"
              :key="note.id"
              :to="`/notes/${note.id}`"
              class="flex items-center gap-3 py-2 text-sm hover:bg-paper"
            >
              <span class="min-w-0 flex-1 truncate text-ink-2">{{ note.title }}</span>
            </RouterLink>
            <p v-if="!data.recent_notes.length" class="py-4 text-xs text-ink-4">暂无笔记</p>
          </div>
        </div>
      </div>
    </template>
  </div>
</template>
