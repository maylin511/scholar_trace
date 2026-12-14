<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref } from 'vue'
import { ElMessage } from 'element-plus'

import { postCompare, type CompareResponse } from '@/api/compare'
import { fetchPaper, fetchPapers } from '@/api/papers'
import { useAuthStore } from '@/stores/auth'
import type { PaperCardData, PaperDetailData } from '@/types'
import { getCompareSlots, clearCompare, removeCompareId, setCompareSlot } from '@/utils/compare'

const auth = useAuthStore()
const RESULT_KEY = 'st_compare_result'
const PENDING_KEY = 'st_compare_pending'

const slots = ref<[number | null, number | null]>([null, null])
const papers = ref<Record<number, PaperDetailData | null>>({})
const comparing = ref(false)
const pending = ref(false)
const fromCache = ref(false)
const result = ref<CompareResponse | null>(null)
let pendingTimer: number | undefined

function savePending() {
  if (slots.value[0] && slots.value[1]) {
    localStorage.setItem(
      PENDING_KEY,
      JSON.stringify({ ids: [slots.value[0], slots.value[1]], startedAt: Date.now() }),
    )
  }
}

function clearPending() {
  localStorage.removeItem(PENDING_KEY)
  pending.value = false
  if (pendingTimer) {
    window.clearInterval(pendingTimer)
    pendingTimer = undefined
  }
}

function checkPending() {
  try {
    const raw = JSON.parse(localStorage.getItem(PENDING_KEY) || 'null') as
      | { ids: [number, number]; startedAt: number }
      | null
    if (!raw || !slots.value[0] || !slots.value[1]) return
    if (raw.ids?.[0] !== slots.value[0] || raw.ids?.[1] !== slots.value[1]) return
    if (Date.now() - Number(raw.startedAt || 0) > 180_000) {
      clearPending()
      return
    }
    pending.value = true
    if (!pendingTimer) {
      pendingTimer = window.setInterval(() => {
        restoreSavedResult()
        if (result.value) {
          clearPending()
          return
        }
        try {
          const latest = JSON.parse(localStorage.getItem(PENDING_KEY) || 'null') as
            | { startedAt: number }
            | null
          if (!latest || Date.now() - Number(latest.startedAt || 0) > 180_000) {
            clearPending()
          }
        } catch {
          clearPending()
        }
      }, 2000)
    }
  } catch {
    /* ignore */
  }
}

function saveResult() {
  if (result.value?.table && slots.value[0] && slots.value[1]) {
    localStorage.setItem(
      RESULT_KEY,
      JSON.stringify({ ids: [slots.value[0], slots.value[1]], result: result.value }),
    )
  }
}

function clearSavedResult() {
  localStorage.removeItem(RESULT_KEY)
}

function restoreSavedResult() {
  try {
    const raw = JSON.parse(localStorage.getItem(RESULT_KEY) || 'null') as
      | { ids: [number, number]; result: CompareResponse }
      | null
    if (
      raw &&
      slots.value[0] &&
      slots.value[1] &&
      raw.ids?.[0] === slots.value[0] &&
      raw.ids?.[1] === slots.value[1]
    ) {
      result.value = raw.result
      fromCache.value = true
    }
  } catch {
    /* ignore */
  }
}

// 文献选择器
const pickerVisible = ref(false)
const pickerSlot = ref<0 | 1>(0)
const pickerKeyword = ref('')
const pickerItems = ref<PaperCardData[]>([])
const pickerPage = ref(1)
const pickerSize = 8
const pickerTotal = ref(0)
const pickerLoading = ref(false)

async function loadSlots() {
  slots.value = getCompareSlots()
  for (const id of slots.value) {
    if (id && !(id in papers.value)) {
      try {
        papers.value[id] = await fetchPaper(id)
      } catch {
        papers.value[id] = null
      }
    }
  }
  if (!slots.value[0] || !slots.value[1]) {
    result.value = null
    clearSavedResult()
    clearPending()
  } else {
    restoreSavedResult()
    if (!result.value) checkPending()
  }
}

function openPicker(slot: 0 | 1) {
  pickerSlot.value = slot
  pickerKeyword.value = ''
  pickerPage.value = 1
  pickerVisible.value = true
  void loadPicker()
}

async function loadPicker() {
  pickerLoading.value = true
  try {
    const res = await fetchPapers({
      keyword: pickerKeyword.value.trim() || undefined,
      scope: 'mine',
      page: pickerPage.value,
      size: pickerSize,
    })
    pickerItems.value = res.items
    pickerTotal.value = res.total
  } catch {
    pickerItems.value = []
    pickerTotal.value = 0
  } finally {
    pickerLoading.value = false
  }
}

function pickerGoPage(target: number) {
  void loadPicker()
}

async function pickPaper(paper: PaperCardData) {
  setCompareSlot(pickerSlot.value, paper.id)
  try {
    papers.value[paper.id] = await fetchPaper(paper.id)
  } catch {
    papers.value[paper.id] = null
  }
  slots.value = getCompareSlots()
  result.value = null
  fromCache.value = false
  clearSavedResult()
  clearPending()
  pickerVisible.value = false
}

function removeSlot(slot: 0 | 1) {
  const id = slots.value[slot]
  if (id) removeCompareId(id)
  slots.value = getCompareSlots()
  result.value = null
  fromCache.value = false
  clearSavedResult()
  clearPending()
}

async function startCompare() {
  if (!slots.value[0] || !slots.value[1]) {
    ElMessage.warning('请先选择两篇文献')
    return
  }
  comparing.value = true
  fromCache.value = false
  savePending()
  try {
    result.value = await postCompare([slots.value[0], slots.value[1]])
    saveResult()
  } catch {
    ElMessage.error('对比生成失败，请稍后重试')
  } finally {
    comparing.value = false
    clearPending()
  }
}

/** 清空对比：移除 A、B 两篇并清除结果与缓存。 */
function clearSlots() {
  clearCompare()
  slots.value = [null, null]
  papers.value = {}
  result.value = null
  fromCache.value = false
  clearSavedResult()
  clearPending()
}

const markdown = computed(() => {
  const compare = result.value
  if (!compare || !compare.table) return ''
  const dimensions = compare.table.dimensions || {}
  const lines = [
    `# ${compare.table.paper_a.title} vs ${compare.table.paper_b.title}`,
    '',
    '| 维度 | A | B |',
    '| --- | --- | --- |',
  ]
  for (const [dimension, value] of Object.entries(dimensions)) {
    lines.push(`| ${dimension} | ${value.a || '未提及'} | ${value.b || '未提及'} |`)
  }
  lines.push('', `**相同点**：${compare.table.same_points}`, `**不同点**：${compare.table.diff_points}`)
  return lines.join('\n')
})

async function copyMarkdown() {
  if (!markdown.value) return
  try {
    await navigator.clipboard.writeText(markdown.value)
    ElMessage.success('对比结果已复制（Markdown）')
  } catch {
    ElMessage.warning('复制失败，请手动选择')
  }
}

onMounted(async () => {
  await auth.restore()
  await loadSlots()
})

onUnmounted(() => {
  if (pendingTimer) window.clearInterval(pendingTimer)
})
</script>

<template>
  <div class="space-y-5">
    <div class="flex flex-wrap items-center justify-between gap-3">
      <div>
        <h1 class="text-lg font-semibold text-ink">文献对比</h1>
        <p class="mt-0.5 text-xs text-ink-4">
          直接在下方选择两篇文献，生成五维对比表。
        </p>
      </div>
      <div class="flex items-center gap-2">
        <button
          class="rounded-xl border border-line bg-card px-4 py-2 text-sm text-ink-2 hover:border-rose-200 hover:text-rose-600 disabled:opacity-40"
          :disabled="(!slots[0] && !slots[1]) || comparing || pending"
          @click="clearSlots"
        >
          清空对比
        </button>
        <button
          class="rounded-xl bg-brand px-4 py-2 text-sm font-medium text-white hover:bg-brand-800 disabled:opacity-40"
          :disabled="!slots[0] || !slots[1] || comparing || pending"
          @click="startCompare"
        >
          {{ comparing || pending ? '生成中…（约 10~30 秒）' : '开始对比' }}
        </button>
      </div>
    </div>

    <!-- 选择槽位 -->
    <div class="grid gap-4 sm:grid-cols-2">
      <div v-for="index in [0, 1]" :key="index" class="rounded-2xl border border-line bg-card p-4">
        <template v-if="slots[index]">
          <p class="text-[11px] text-ink-4">文献 {{ index === 0 ? 'A' : 'B' }}</p>
          <p class="mt-1 line-clamp-2 text-sm font-medium text-ink">
            {{ papers[slots[index]!]?.title || `文献 #${slots[index]}` }}
          </p>
          <p class="mt-1 text-[11px] text-ink-4">
            {{ papers[slots[index]!]?.venue || '' }} {{ papers[slots[index]!]?.year || '' }}
          </p>
          <div class="mt-2 flex gap-2">
            <RouterLink
              :to="`/papers/${slots[index]}`"
              class="rounded-md bg-card px-2 py-1 text-[11px] text-ink-2 ring-1 ring-line hover:bg-paper"
            >
              查看
            </RouterLink>
            <button
              class="rounded-md bg-card px-2 py-1 text-[11px] text-ink-2 ring-1 ring-line hover:bg-paper"
              @click="openPicker(index as 0 | 1)"
            >
              更换
            </button>
            <button
              class="rounded-md bg-card px-2 py-1 text-[11px] text-rose-600 ring-1 ring-rose-100 hover:bg-rose-50"
              @click="removeSlot(index as 0 | 1)"
            >
              移除
            </button>
          </div>
        </template>
        <div v-else class="flex h-24 flex-col items-center justify-center gap-2 text-center">
          <p class="text-xs text-ink-4">文献 {{ index === 0 ? 'A' : 'B' }} 未选择</p>
          <button
            class="rounded-lg bg-brand px-3 py-1.5 text-xs text-white hover:bg-brand-800"
            @click="openPicker(index as 0 | 1)"
          >
            选择文献 {{ index === 0 ? 'A' : 'B' }}
          </button>
        </div>
      </div>
    </div>

    <div
      v-if="pending"
      class="rounded-xl border border-amber-200 bg-amber-50 px-4 py-2.5 text-xs text-amber-700"
    >
      上一次的对比正在生成（约 10~30 秒），完成后会自动显示，请稍候，无需重复点击。
    </div>

    <p class="text-[11px] text-ink-4">
      对比生成期间可以离开页面：生成完成后结果会保存在本地，返回本页会自动恢复；
      更换文献后需重新生成。
    </p>

    <!-- 对比结果 -->
    <div v-if="result?.table" class="space-y-4">
      <p
        v-if="fromCache"
        class="rounded-lg bg-paper-2 px-3 py-2 text-[11px] text-ink-3"
      >
        当前显示的是上次保存的对比结果：可点「开始对比」重新生成，或点「清空对比」移除两篇后重新选择。
      </p>
      <div class="overflow-x-auto rounded-2xl border border-line bg-card">
        <table class="w-full text-sm">
          <thead class="bg-paper text-ink-3">
            <tr>
              <th class="px-4 py-2.5 text-left text-xs font-medium">维度</th>
              <th class="px-4 py-2.5 text-left text-xs font-medium">A · {{ result.table.paper_a.title }}</th>
              <th class="px-4 py-2.5 text-left text-xs font-medium">B · {{ result.table.paper_b.title }}</th>
            </tr>
          </thead>
          <tbody class="divide-y divide-line-soft text-ink-2">
            <tr v-for="(value, dimension) in result.table.dimensions" :key="dimension">
              <td class="px-4 py-2.5 text-xs font-medium text-ink-3">{{ dimension }}</td>
              <td class="px-4 py-2.5 text-xs leading-5">{{ value.a || '未提及' }}</td>
              <td class="px-4 py-2.5 text-xs leading-5">{{ value.b || '未提及' }}</td>
            </tr>
          </tbody>
        </table>
      </div>

      <div class="grid gap-3 sm:grid-cols-2">
        <div class="rounded-2xl border border-emerald-100 bg-emerald-50/60 p-4">
          <p class="text-xs font-medium text-emerald-700">相同点</p>
          <p class="mt-1 text-xs leading-5 text-emerald-800">{{ result.table.same_points || '未提及' }}</p>
        </div>
        <div class="rounded-2xl border border-amber-100 bg-amber-50/60 p-4">
          <p class="text-xs font-medium text-amber-700">不同点</p>
          <p class="mt-1 text-xs leading-5 text-amber-800">{{ result.table.diff_points || '未提及' }}</p>
        </div>
      </div>

      <div class="flex flex-wrap items-center gap-2">
        <button
          class="rounded-lg bg-brand px-3.5 py-2 text-xs text-white hover:bg-brand-800"
          @click="copyMarkdown"
        >
          复制 Markdown
        </button>
        <span class="text-[11px] text-ink-4">AI 生成内容仅供参考，请结合原文核对细节。</span>
      </div>
    </div>

    <div
      v-else-if="result && !result.table"
      class="rounded-2xl border border-rose-100 bg-rose-50 p-4 text-xs text-rose-600"
    >
      {{ result.summary }}
    </div>

    <!-- 文献选择器 -->
    <el-dialog
      v-model="pickerVisible"
      :title="`选择文献 ${pickerSlot === 0 ? 'A' : 'B'}`"
      width="640px"
    >
      <div class="flex flex-wrap items-center gap-2">
        <input
          v-model="pickerKeyword"
          placeholder="搜索标题 / 摘要关键词（回车搜索）"
          class="min-w-[200px] flex-1 rounded-lg border border-line bg-card px-3 py-1.5 text-sm outline-none focus:border-brand-400"
          @keydown.enter="pickerPage = 1; loadPicker()"
        />
        <el-button @click="pickerPage = 1; loadPicker()">搜索</el-button>
      </div>

      <div class="mt-3 max-h-[46vh] space-y-1 overflow-y-auto pr-1">
        <div v-if="pickerLoading" class="py-8 text-center text-xs text-ink-4">加载中…</div>
        <button
          v-for="paper in pickerItems"
          :key="paper.id"
          class="block w-full rounded-lg border border-line-soft p-2.5 text-left hover:border-brand-300 hover:bg-brand-50/40"
          @click="pickPaper(paper)"
        >
          <p class="truncate text-xs font-medium text-ink-2">{{ paper.title }}</p>
          <p class="mt-0.5 text-[11px] text-ink-4">
            {{ paper.venue || '未知来源' }} {{ paper.year || '' }}
          </p>
        </button>
        <p v-if="!pickerLoading && !pickerItems.length" class="py-8 text-center text-xs text-ink-4">
          没有匹配的文献
        </p>
      </div>

      <div class="mt-3 flex items-center justify-between text-xs text-ink-4">
        <span>共 {{ pickerTotal }} 篇</span>
        <div class="flex gap-2">
          <button
            class="rounded-md border border-line bg-card px-2.5 py-1 disabled:opacity-40"
            :disabled="pickerPage <= 1"
            @click="pickerPage -= 1; loadPicker()"
          >
            上一页
          </button>
          <button
            class="rounded-md border border-line bg-card px-2.5 py-1 disabled:opacity-40"
            :disabled="pickerPage * pickerSize >= pickerTotal"
            @click="pickerPage += 1; loadPicker()"
          >
            下一页
          </button>
        </div>
      </div>
    </el-dialog>
  </div>
</template>
