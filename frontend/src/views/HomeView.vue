<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { RouterLink } from 'vue-router'
import { ElMessage } from 'element-plus'

import { fetchDeps } from '@/api/client'
import { fetchDemoPaper, semanticSearchPapers } from '@/api/papers'
import AppIcon from '@/components/AppIcon.vue'
import PaperCard from '@/components/PaperCard.vue'
import { useAuthStore } from '@/stores/auth'
import type { PaperCardData, PaperDetailData } from '@/types'

const auth = useAuthStore()

const deps = ref<Record<string, string>>({})

/* ---- 统一搜索栏 ---- */
const searchTab = ref<'semantic' | 'external'>('semantic')
const searchQuery = ref('')
const semanticLoading = ref(false)
const semanticResults = ref<PaperCardData[]>([])
const semanticDone = ref(false)
const error = ref<string | null>(null)

const externalKeyword = ref('')
const searchEngine = ref<'panda' | 'wenxiangang'>('panda')

const SEARCH_ENGINES = [
  { key: 'panda' as const, name: '熊猫学术', url: 'https://sc.panda985.com/scholar?q=' },
  { key: 'wenxiangang' as const, name: '文献港学术', url: 'https://so.wenxiangang.com/scholar?q=' },
]

const currentPlaceholder = computed(() =>
  searchTab.value === 'semantic'
    ? '如「多模态大模型的评测方法」「RAG 如何减少幻觉」'
    : '输入标题 / 关键词，回车直达外部学术引擎',
)

/** 统一搜索入口 */
function doSearch() {
  const q = searchQuery.value.trim()
  if (!q) return
  if (searchTab.value === 'semantic') {
    void semanticSearch(q)
  } else {
    externalKeyword.value = q
    openDirectSearch()
  }
}

function switchTab(tab: 'semantic' | 'external') {
  searchTab.value = tab
  searchQuery.value = ''
  error.value = null
}

/** 直达检索：把关键词拼到学术引擎 URL；失败/换来源可走文献部落。 */
function openDirectSearch() {
  const query = externalKeyword.value.trim()
  if (!query) {
    openTribes()
    return
  }
  const engine = SEARCH_ENGINES.find((item) => item.key === searchEngine.value) ?? SEARCH_ENGINES[0]
  window.open(`${engine.url}${encodeURIComponent(query)}`, '_blank', 'noopener')
  ElMessage.info(
    `已打开「${engine.name}」检索；若结果不理想或打不开，可点「文献部落」入口手动检索` +
      '（口令 2020，只需输入一次；也可扫码获取个人口令）',
  )
}

/** 兜底：打开文献部落（459.org）。 */
function openTribes() {
  window.open('http://459.org/', '_blank', 'noopener')
  ElMessage.info('已打开文献部落；口令 2020（只需输入一次），也可扫描站内二维码获取个人口令')
}

async function semanticSearch(q: string) {
  if (!auth.isLoggedIn) {
    ElMessage.warning('请先登录后再使用语义搜索')
    return
  }
  semanticLoading.value = true
  semanticDone.value = false
  error.value = null
  try {
    const res = await semanticSearchPapers(q, 12)
    semanticResults.value = res.items
    semanticDone.value = true
  } catch {
    error.value = '语义搜索失败，请确认检索服务（ES / Milvus）已启动'
  } finally {
    semanticLoading.value = false
  }
}

/* ---- 真实文献嵌入预览 ---- */
const demoPaper = ref<PaperDetailData | null>(null)
const demoPdfUrl = ref<string | null>(null)
const demoSimilar = ref<PaperCardData[]>([])
const demoLoading = ref(false)
// 始终使用后端准备的示例文献，不区分登录态
const isDemoData = ref(true)

const SUMMARY_LABELS: Record<string, string> = {
  one_line: '一句话总结',
  research_question: '研究问题',
  method: '核心方法',
  contribution: '主要贡献',
  conclusion: '结论',
  limitation: '局限性',
}

const demoSummaryEntries = computed(() => {
  const summary = demoPaper.value?.ai_summary
  if (!summary) return []
  return Object.entries(SUMMARY_LABELS)
    .map(([key, label]) => ({ label, value: summary[key] }))
    .filter((item): item is { label: string; value: string } => Boolean(item.value))
})

const demoMetaText = computed(() => {
  if (!demoPaper.value) return ''
  const names = demoPaper.value.authors.map((a) => a.name).filter(Boolean)
  const parts: string[] = []
  if (names.length) parts.push(names.length > 2 ? `${names[0]} et al.` : names.join(', '))
  if (demoPaper.value.venue) parts.push(demoPaper.value.venue)
  if (demoPaper.value.year) parts.push(String(demoPaper.value.year))
  return parts.length ? parts.join(' · ') : 'Personal Upload'
})

async function loadDemoPaper() {
  demoLoading.value = true
  try {
    // 无论是否登录，都展示后端准备的示例文献
    const demo = await fetchDemoPaper()
    demoPaper.value = demo.paper
    demoPdfUrl.value = demo.pdf_url
    demoSimilar.value = demo.similar
  } catch {
    /* 静默失败 */
  } finally {
    demoLoading.value = false
  }
}

onMounted(async () => {
  try {
    deps.value = (await fetchDeps()).deps
  } catch {
    deps.value = { backend: '未连接（请先启动 FastAPI）' }
  }
  await auth.restore()
  void loadDemoPaper()
})
</script>

<template>
  <div class="space-y-8">
    <!-- Hero -->
    <section
      class="relative overflow-hidden rounded-2xl border border-line bg-card px-6 py-10 shadow-card sm:px-10 sm:py-12"
    >
      <div class="pointer-events-none absolute -right-24 -top-28 h-80 w-80 rounded-full bg-brand-50"></div>
      <div class="pointer-events-none absolute -bottom-24 right-24 h-56 w-56 rounded-full bg-accent-50"></div>
      <div class="pointer-events-none absolute inset-0 bg-tech-grid bg-grid opacity-30"></div>

      <div class="relative grid gap-10 lg:grid-cols-[1fr_1fr] lg:items-center">
        <div>
          <p
            class="inline-flex items-center gap-2 rounded-full bg-accent-50 px-3 py-1 text-[11px] font-medium text-accent ring-1 ring-accent-100"
          >
            中英双语 · 页码级溯源
          </p>
          <h1
            class="mt-4 font-display text-3xl font-semibold leading-tight tracking-wide text-ink sm:text-[40px]"
          >
            忘记出处？<br />
            让 AI 帮你找回<span class="relative mx-1 inline-block text-brand-800">
              原文
              <span class="absolute -bottom-1 left-0 h-[6px] w-full rounded-full bg-accent-100"></span>
            </span>
          </h1>
          <p class="mt-4 max-w-xl text-sm leading-7 text-ink-3">
            粘贴一段文字，或描述你模糊的记忆——定位到具体文献、页码与段落；
            也可以按分类浏览个人文献库，或让 AI 对比两篇论文。
          </p>
          <div class="mt-7 flex flex-wrap items-center gap-3">
            <RouterLink
              to="/chat"
              class="rounded-xl bg-brand px-5 py-2.5 text-sm font-medium text-white shadow-card transition hover:bg-brand-800"
            >
              开始 AI 问答 →
            </RouterLink>
            <RouterLink
              to="/my-papers"
              class="rounded-xl border border-line-strong bg-card px-5 py-2.5 text-sm text-ink-2 transition hover:border-brand-300 hover:text-brand-800"
            >
              浏览我的文献
            </RouterLink>
          </div>
          <div class="mt-6 flex flex-wrap items-center gap-x-5 gap-y-2 text-[11px] text-ink-4">
            <span class="flex items-center gap-1.5">
              <span class="h-1 w-1 rounded-full bg-brand-400"></span>模糊记忆反查
            </span>
            <span class="flex items-center gap-1.5">
              <span class="h-1 w-1 rounded-full bg-brand-400"></span>双文献五维对比
            </span>
            <span class="flex items-center gap-1.5">
              <span class="h-1 w-1 rounded-full bg-brand-400"></span>全文问答带引用
            </span>
          </div>
        </div>

        <!-- 文献展示效果图（模拟文献详情页） -->
        <div class="relative hidden lg:block">
          <div class="absolute inset-0 translate-x-3 translate-y-3 rounded-2xl border border-line bg-paper-2/70"></div>
          <div class="relative overflow-hidden rounded-2xl border border-line bg-card shadow-lift">
            <!-- 顶部标签栏 -->
            <div class="flex items-center gap-1.5 border-b border-line-soft bg-paper/50 px-4 py-2">
              <span class="rounded-full bg-brand-50 px-2 py-0.5 text-[10px] font-medium text-brand-700">RAG</span>
              <span class="rounded-full bg-amber-50 px-2 py-0.5 text-[10px] font-medium text-amber-700">组会</span>
              <span class="rounded-full bg-paper-2 px-2 py-0.5 text-[10px] text-ink-3">EN</span>
              <span class="ml-auto text-[10px] text-ink-4">浏览 128 · 收藏 36</span>
            </div>
            <!-- 标题 -->
            <div class="px-4 py-3">
              <p class="font-display text-[13px] font-semibold leading-5 text-ink">
                Retrieval-Augmented Generation for Knowledge-Intensive NLP Tasks
              </p>
              <p class="mt-1 text-[10px] text-ink-4">Lewis et al. · NeurIPS 2020</p>
            </div>
            <!-- 主体：PDF预览 + AI摘要 -->
            <div class="grid grid-cols-5 gap-3 px-4 pb-4">
              <!-- PDF 预览区 -->
              <div class="col-span-3">
                <div class="overflow-hidden rounded-lg border border-line-soft">
                  <div class="flex items-center justify-between border-b border-line-soft bg-paper/50 px-2.5 py-1.5">
                    <span class="text-[10px] font-medium text-ink-2">PDF 预览</span>
                    <span class="rounded-full bg-brand-50 px-1.5 py-0.5 text-[9px] text-brand-700">p.3 · §2.1</span>
                  </div>
                  <div class="space-y-1.5 bg-white p-3" style="height: 120px">
                    <div class="h-1 w-full rounded-full bg-ink-4/15"></div>
                    <div class="h-1 w-11/12 rounded-full bg-ink-4/10"></div>
                    <div class="mt-2 rounded bg-amber-100/60 px-1 py-0.5">
                      <div class="h-1 w-full rounded-full bg-amber-300/40"></div>
                    </div>
                    <div class="h-1 w-full rounded-full bg-ink-4/12"></div>
                    <div class="h-1 w-4/5 rounded-full bg-ink-4/10"></div>
                    <div class="h-1 w-full rounded-full bg-ink-4/12"></div>
                    <div class="h-1 w-3/5 rounded-full bg-ink-4/10"></div>
                  </div>
                </div>
              </div>
              <!-- AI 结构化摘要 -->
              <div class="col-span-2 space-y-2">
                <div class="rounded-lg border border-line-soft p-2.5">
                  <p class="text-[10px] font-semibold text-ink">AI 结构化摘要</p>
                  <div class="mt-1.5 space-y-1.5">
                    <div>
                      <p class="text-[9px] font-medium text-brand-700">研究问题</p>
                      <p class="text-[9px] leading-4 text-ink-3">如何结合检索增强生成减少幻觉…</p>
                    </div>
                    <div>
                      <p class="text-[9px] font-medium text-brand-700">核心方法</p>
                      <p class="text-[9px] leading-4 text-ink-3">RAG 检索相关文档拼入 prompt…</p>
                    </div>
                    <div>
                      <p class="text-[9px] font-medium text-brand-700">主要贡献</p>
                      <p class="text-[9px] leading-4 text-ink-3">比纯参数模型更事实准确…</p>
                    </div>
                  </div>
                </div>
              </div>
            </div>
            <!-- 底部操作栏 -->
            <div class="flex items-center justify-between border-t border-line-soft px-4 py-2">
              <div class="flex gap-1.5">
                <span class="rounded bg-paper-2 px-1.5 py-0.5 text-[9px] text-ink-3">收藏</span>
                <span class="rounded bg-paper-2 px-1.5 py-0.5 text-[9px] text-ink-3">编辑</span>
                <span class="rounded bg-paper-2 px-1.5 py-0.5 text-[9px] text-ink-3">对比</span>
              </div>
              <span class="rounded bg-brand px-2 py-0.5 text-[9px] font-medium text-white">问问这篇论文 →</span>
            </div>
          </div>
        </div>
      </div>

      <div class="relative mt-8 flex flex-wrap gap-2 border-t border-line-soft pt-4 text-[10px] text-ink-4">
        <span
          v-for="(value, key) in deps"
          :key="key"
          class="flex items-center gap-1.5 rounded-full bg-paper px-2.5 py-1"
        >
          <span class="h-1 w-1 rounded-full bg-emerald-500"></span>{{ key }}: {{ value }}
        </span>
      </div>
    </section>

    <!-- 统一搜索栏 -->
    <section class="overflow-hidden rounded-2xl border border-line bg-card shadow-card">
      <!-- Tab 切换 -->
      <div class="flex border-b border-line-soft">
        <button
          class="flex flex-1 items-center justify-center gap-2 px-4 py-3.5 text-sm font-medium transition"
          :class="searchTab === 'semantic'
            ? 'border-b-2 border-brand-600 bg-brand-100 text-brand-900'
            : 'bg-paper-2/50 text-ink-3 hover:bg-paper-2 hover:text-ink'"
          @click="switchTab('semantic')"
        >
          <AppIcon name="search" class="h-4 w-4" />
          库内语义搜索
          <span class="text-[11px] font-normal text-ink-4">— 从你的文献库中按语义查找</span>
        </button>
        <button
          class="flex flex-1 items-center justify-center gap-2 px-4 py-3.5 text-sm font-medium transition"
          :class="searchTab === 'external'
            ? 'border-b-2 border-accent-600 bg-accent-100 text-accent-900'
            : 'bg-paper-2/50 text-ink-3 hover:bg-paper-2 hover:text-ink'"
          @click="switchTab('external')"
        >
          <AppIcon name="externalSearch" class="h-4 w-4" />
          外部文献检索
          <span class="text-[11px] font-normal text-ink-4">— 直达学术引擎</span>
        </button>
      </div>

      <!-- 搜索区域 -->
      <div class="p-5">
        <div class="flex flex-wrap items-center gap-3">
          <!-- 外部检索模式：引擎选择 -->
          <select
            v-if="searchTab === 'external'"
            v-model="searchEngine"
            class="shrink-0 rounded-xl border border-line bg-card px-3 py-2.5 text-sm"
          >
            <option v-for="engine in SEARCH_ENGINES" :key="engine.key" :value="engine.key">
              {{ engine.name }}
            </option>
          </select>

          <input
            v-model="searchQuery"
            type="text"
            :placeholder="currentPlaceholder"
            class="flex-1 rounded-xl border border-line bg-paper px-4 py-2.5 text-sm text-ink outline-none transition focus:border-brand-400 focus:ring-2 focus:ring-brand-100"
            @keydown.enter="doSearch"
          />
          <button
            class="shrink-0 rounded-xl px-6 py-2.5 text-sm font-medium text-white transition disabled:opacity-50"
            :class="searchTab === 'semantic' ? 'bg-brand hover:bg-brand-800' : 'bg-accent hover:bg-accent-800'"
            :disabled="semanticLoading"
            @click="doSearch"
          >
            {{ semanticLoading ? '搜索中…' : (searchTab === 'semantic' ? '语义搜索' : '直达检索 ↗') }}
          </button>
          <button
            v-if="searchTab === 'external'"
            class="shrink-0 rounded-xl border border-line bg-card px-4 py-2.5 text-sm text-ink-2 hover:border-accent-300 hover:text-accent-800"
            @click="openTribes"
          >
            文献部落 ↗
          </button>
        </div>

        <!-- 语义搜索说明 -->
        <p v-if="searchTab === 'semantic' && !auth.isLoggedIn" class="mt-2 text-xs text-ink-4">
          💡 语义搜索需要先登录，才能从你的个人文献库中检索
        </p>
        <p v-if="searchTab === 'external'" class="mt-2 text-xs text-ink-4">
          💡 若结果不理想或打不开，可走「文献部落」手动检索（口令 <span class="font-medium text-ink-2">2020</span>）
        </p>

        <!-- 语义搜索结果 -->
        <template v-if="searchTab === 'semantic'">
          <div v-if="error" class="mt-4 rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-600">
            {{ error }}
          </div>

          <div v-if="semanticLoading" class="mt-4 grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4">
            <div
              v-for="i in 4"
              :key="i"
              class="h-64 animate-pulse rounded-2xl border border-line bg-paper"
            ></div>
          </div>

          <div v-else-if="semanticDone && semanticResults.length" class="mt-4 space-y-3">
            <p class="text-xs text-brand-600">找到 {{ semanticResults.length }} 篇相关文献（按相关性排序）</p>
            <div class="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4">
              <PaperCard v-for="paper in semanticResults" :key="paper.id" :paper="paper" />
            </div>
          </div>

          <div
            v-else-if="semanticDone && !semanticResults.length"
            class="mt-4 rounded-xl border border-dashed border-line-strong bg-paper py-8 text-center text-sm text-ink-4"
          >
            未找到相关文献，试试换个描述方式
          </div>
        </template>
      </div>
    </section>

    <!-- 文献效果演示 -->
    <section class="space-y-3">
      <div class="flex items-center justify-between">
        <h2 class="font-display text-base font-semibold text-ink">文献效果演示</h2>
        <RouterLink
          v-if="demoPaper && !isDemoData"
          :to="`/papers/${demoPaper.id}`"
          class="text-xs text-brand-700 hover:underline"
        >
          查看完整详情 →
        </RouterLink>
      </div>

      <!-- 加载中骨架 -->
      <div v-if="demoLoading" class="h-96 animate-pulse rounded-2xl border border-line bg-paper"></div>

      <!-- 文献预览（真实数据或演示数据） -->
      <div
        v-else-if="demoPaper"
        class="overflow-hidden rounded-2xl border border-line bg-card shadow-card"
      >
        <!-- 标签栏 -->
        <div class="flex flex-wrap items-center gap-1.5 border-b border-line-soft bg-paper/50 px-4 py-2">
          <span
            v-if="demoPaper.category"
            class="rounded-full bg-brand-50 px-2 py-0.5 text-[11px] font-medium text-brand-700"
          >{{ demoPaper.category }}</span>
          <span
            v-for="tag in demoPaper.tags"
            :key="tag.id"
            class="rounded-full px-2 py-0.5 text-[11px] font-medium"
            :style="{ backgroundColor: tag.color + '20', color: tag.color }"
          >{{ tag.name }}</span>
          <span class="rounded-full bg-paper-2 px-2 py-0.5 text-[11px] text-ink-3">{{ demoPaper.lang === 'zh' ? '中' : demoPaper.lang === 'en' ? 'EN' : '中英' }}</span>
          <span class="ml-auto text-[11px] text-ink-4">浏览 {{ demoPaper.view_count }} · 收藏 {{ demoPaper.favorite_count }}</span>
        </div>

        <!-- 标题区 -->
        <div class="px-4 py-3 sm:px-5">
          <p class="font-display text-sm font-semibold leading-6 text-ink sm:text-base">{{ demoPaper.title }}</p>
          <p class="mt-1 text-xs text-ink-4">{{ demoMetaText }}</p>
        </div>

        <!-- 主体：PDF预览 + AI摘要 -->
        <div class="grid gap-4 px-4 pb-4 sm:px-5 lg:grid-cols-5 lg:items-stretch">
          <!-- PDF 预览区 -->
          <div class="lg:col-span-3 flex">
            <div class="flex w-full flex-col overflow-hidden rounded-xl border border-line-soft">
              <div class="flex items-center justify-between border-b border-line-soft bg-paper/50 px-3 py-1.5">
                <span class="text-xs font-medium text-ink-2">PDF 预览</span>
                <span v-if="isDemoData" class="rounded-full bg-amber-50 px-1.5 py-0.5 text-[10px] text-amber-600">演示样例</span>
                <span v-else-if="demoPdfUrl" class="rounded-full bg-brand-50 px-1.5 py-0.5 text-[10px] text-brand-700">可交互</span>
              </div>
              <!-- 真实 PDF iframe（演示数据和真实数据都有 PDF URL） -->
              <iframe
                v-if="demoPdfUrl"
                :src="demoPdfUrl"
                class="w-full flex-1 border-0"
                style="min-height: 360px"
                title="PDF 预览"
              ></iframe>
              <div v-else class="flex flex-1 items-center justify-center bg-white" style="min-height: 360px">
                <p class="text-xs text-ink-4">PDF 文件暂不可预览</p>
              </div>
            </div>
          </div>

          <!-- AI 结构化摘要 -->
          <div class="lg:col-span-2 flex">
            <div class="flex h-full w-full flex-col rounded-xl border border-line-soft p-4">
              <div class="flex items-center gap-1.5">
                <AppIcon name="aiChat" class="h-4 w-4 text-brand-600" />
                <p class="text-xs font-semibold text-ink">AI 结构化摘要</p>
              </div>
              <div v-if="demoSummaryEntries.length" class="mt-3 space-y-3">
                <div v-for="entry in demoSummaryEntries" :key="entry.label">
                  <p class="text-[11px] font-medium text-brand-700">{{ entry.label }}</p>
                  <p class="mt-0.5 text-xs leading-5 text-ink-3">{{ entry.value }}</p>
                </div>
              </div>
              <div v-else class="mt-3 space-y-3">
                <div v-if="demoPaper.abstract">
                  <p class="text-[11px] font-medium text-brand-700">摘要</p>
                  <p class="mt-0.5 line-clamp-4 text-xs leading-5 text-ink-3">{{ demoPaper.abstract }}</p>
                </div>
                <p v-else class="text-xs text-ink-4">AI 摘要生成中，请稍后刷新查看</p>
              </div>
              <RouterLink
                v-if="!auth.isLoggedIn"
                to="/login"
                class="mt-auto block rounded-lg bg-brand px-3 py-2 text-center text-xs font-medium text-white transition hover:bg-brand-800"
              >
                登录后体验完整功能 →
              </RouterLink>
              <RouterLink
                v-else
                to="/my-papers"
                class="mt-auto block rounded-lg bg-brand px-3 py-2 text-center text-xs font-medium text-white transition hover:bg-brand-800"
              >
                前往我的文献库 →
              </RouterLink>
            </div>
          </div>
        </div>

        <!-- 相似文献推荐 -->
        <div v-if="demoSimilar.length" class="border-t border-line-soft px-4 py-4 sm:px-5">
          <div class="mb-3 flex items-center gap-1.5">
            <AppIcon name="comparePapers" class="h-4 w-4 text-accent-600" />
            <p class="text-xs font-semibold text-ink">相似文献推荐</p>
            <span class="text-[11px] text-ink-4">— 基于语义向量自动匹配</span>
            <span v-if="isDemoData" class="rounded-full bg-amber-50 px-1.5 py-0.5 text-[10px] text-amber-600">演示样例</span>
          </div>
          <div class="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
            <component
              :is="isDemoData ? 'div' : RouterLink"
              v-for="item in demoSimilar"
              :key="item.title"
              v-bind="isDemoData ? {} : { to: `/papers/${item.id}` }"
              class="group rounded-xl border border-line bg-paper/50 p-3 transition hover:-translate-y-0.5 hover:border-accent-200 hover:shadow-card"
            >
              <div class="flex items-start gap-2">
                <span
                  class="mt-0.5 flex h-7 w-7 shrink-0 items-center justify-center rounded-lg bg-accent-50 text-[10px] font-bold text-accent-600"
                >{{ item.lang === 'zh' ? '中' : 'EN' }}</span>
                <div class="min-w-0 flex-1">
                  <p class="line-clamp-2 text-xs font-medium leading-5 text-ink transition group-hover:text-accent-800">
                    {{ item.title }}
                  </p>
                  <p class="mt-1 truncate text-[10px] text-ink-4">
                    <template v-if="item.authors.length">
                      {{ item.authors[0].name }}<span v-if="item.authors.length > 1">{{ item.lang === 'zh' ? ' 等' : ' et al.' }}</span>
                    </template>
                    <span v-if="item.year"> · {{ item.year }}</span>
                    <span v-if="item.category"> · {{ item.category }}</span>
                  </p>
                </div>
              </div>
            </component>
          </div>
        </div>
      </div>
    </section>
  </div>
</template>
