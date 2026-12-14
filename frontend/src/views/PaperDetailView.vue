<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'

import { addFavorite, removeFavorite } from '@/api/favorites'
import { createCategory, fetchCategories, fetchPaper, fetchPdfUrl, fetchPapers, fetchSimilarPapers, updateReadStatus } from '@/api/papers'
import { updatePaperMeta, type PaperMeta } from '@/api/uploads'
import { createTag, fetchTags, setPaperTags, tagColorClass, type UserTag } from '@/api/tags'
import { ElOption, ElSelect } from 'element-plus'
import PaperCard from '@/components/PaperCard.vue'
import { useAuthStore } from '@/stores/auth'
import type { CategoryInfo, PaperCardData, PaperDetailData } from '@/types'
import { addCompareId } from '@/utils/compare'
import { getRecentPapers, pushRecentPaper, type RecentPaper } from '@/utils/recent'

const route = useRoute()
const router = useRouter()
const auth = useAuthStore()

const paper = ref<PaperDetailData | null>(null)
const pdfUrl = ref<string | null>(null)
const similar = ref<PaperCardData[]>([])

// 引用跳页：/papers/{id}?page=N → PDF 定位到第 N 页
const jumpPage = computed(() => {
  const raw = route.query.page
  const page = Number(Array.isArray(raw) ? raw[0] : raw)
  return page > 0 ? page : null
})

const pdfDisplayUrl = computed(() => {
  if (!pdfUrl.value) return null
  return jumpPage.value ? `${pdfUrl.value}#page=${jumpPage.value}` : pdfUrl.value
})
const loading = ref(true)
const error = ref<string | null>(null)
const favorited = ref(false)
const favoriteCount = ref(0)
const readStatus = ref<'unread' | 'reading' | 'read'>('unread')

// 切换文献（搜索 + 最近浏览）
const switcherVisible = ref(false)
const switchKeyword = ref('')
const switchItems = ref<PaperCardData[]>([])
const switchLoading = ref(false)
const recent = ref<RecentPaper[]>([])

function openSwitcher() {
  switcherVisible.value = true
  switchKeyword.value = ''
  recent.value = getRecentPapers().filter((item) => item.id !== paper.value?.id)
  void loadSwitcher()
}

async function loadSwitcher() {
  switchLoading.value = true
  try {
    const res = await fetchPapers({
      keyword: switchKeyword.value.trim() || undefined,
      scope: 'mine',
      page: 1,
      size: 8,
    })
    switchItems.value = res.items.filter((item) => item.id !== paper.value?.id)
  } catch {
    switchItems.value = []
  } finally {
    switchLoading.value = false
  }
}

function switchTo(id: number) {
  switcherVisible.value = false
  void router.push(`/papers/${id}`)
}

const metaText = computed(() => {
  if (!paper.value) return ''
  const names = paper.value.authors.map((a) => a.name).filter(Boolean)
  const parts: string[] = []
  if (names.length) parts.push(names.length > 2 ? `${names[0]} 等` : names.join('、'))
  if (paper.value.venue) parts.push(paper.value.venue)
  if (paper.value.year) parts.push(String(paper.value.year))
  return parts.length ? parts.join(' · ') : '个人上传'
})

const summaryEntries = computed(() => {
  const summary = paper.value?.ai_summary
  if (!summary) return []
  const labels: Record<string, string> = {
    research_question: '研究问题',
    method: '核心方法',
    contribution: '主要贡献',
    conclusion: '结论',
    limitation: '局限性',
  }
  return Object.entries(labels)
    .map(([key, label]) => ({ label, value: summary[key] }))
    .filter((item): item is { label: string; value: string } => Boolean(item.value))
})

async function toggleFavorite() {
  if (!paper.value) return
  if (!auth.isLoggedIn) {
    ElMessage.warning('请先登录后再收藏')
    void router.push('/login')
    return
  }
  try {
    const result = favorited.value
      ? await removeFavorite(paper.value.id)
      : await addFavorite(paper.value.id)
    favorited.value = result.favorited
    favoriteCount.value = result.favorite_count
  } catch {
    ElMessage.error('操作失败')
  }
}

async function changeReadStatus(status: 'unread' | 'reading' | 'read') {
  if (!paper.value) return
  try {
    await updateReadStatus(paper.value.id, status)
    readStatus.value = status
  } catch {
    ElMessage.error('更新阅读状态失败')
  }
}

function addToCompare() {
  if (!paper.value) return
  addCompareId(paper.value.id)
  ElMessage.success('已加入对比（最多保留两篇），正在前往对比页')
  void router.push('/compare')
}

// ---- 元数据编辑 ----
const editVisible = ref(false)
const editSaving = ref(false)
const editForm = ref<PaperMeta & { authorsText: string; keywordsText: string; categoryId: number | null; tagIds: number[] }>({
  title: '',
  authors: [],
  venue: '',
  year: undefined,
  abstract: '',
  keywords: [],
  lang: 'en',
  authorsText: '',
  keywordsText: '',
  categoryId: null,
  tagIds: [],
})

// 分类和标签列表
const categories = ref<CategoryInfo[]>([])
const allTags = ref<UserTag[]>([])

async function loadCategoriesAndTags() {
  try {
    const [cats, tags] = await Promise.all([fetchCategories(), fetchTags()])
    categories.value = cats
    allTags.value = tags
  } catch {
    /* ignore */
  }
}

/** 分类下拉 allow-create：输入新分类名时自动创建并选中。 */
async function onCatSelectChange(value: number | string) {
  if (typeof value === 'string') {
    const name = value.trim()
    if (!name) return
    try {
      const cat = await createCategory({ name })
      categories.value.push({ ...cat, paper_count: 0 })
      editForm.value.categoryId = cat.id
      ElMessage.success(`分类「${name}」已创建`)
    } catch {
      ElMessage.error('创建分类失败')
      editForm.value.categoryId = null
    }
  }
}

/* ---- 内联编辑分类/标签（页面头部直接修改） ---- */
const inlineCatEditing = ref(false)
const inlineTagEditing = ref(false)
const inlineCatId = ref<number | null>(null)
const inlineTagIds = ref<number[]>([])
const inlineSaving = ref(false)

/** 轻量刷新：只重新拉取文献数据，不重置 loading / PDF / 相似文献。
 *  错误会向上传播，调用方需自行 try/catch。 */
async function refreshPaper() {
  if (!paper.value) return
  paper.value = await fetchPaper(paper.value.id)
}

function startInlineCatEdit() {
  inlineCatId.value = paper.value?.category_id ?? null
  inlineCatEditing.value = true
}

async function onInlineCatChange(value: number | string | null) {
  if (typeof value === 'string') {
    const name = value.trim()
    if (!name) return
    try {
      const cat = await createCategory({ name })
      categories.value.push({ ...cat, paper_count: 0 })
      inlineCatId.value = cat.id
    } catch {
      ElMessage.error('创建分类失败')
      inlineCatId.value = paper.value?.category_id ?? null
      return
    }
  }
  // 选中已有分类 / 清空 / 新建完成 → 自动保存
  await saveInlineCat()
}

async function saveInlineCat() {
  if (!paper.value) return
  inlineSaving.value = true
  try {
    await updatePaperMeta(paper.value.id, { category_id: inlineCatId.value ?? null })
  } catch {
    ElMessage.error('保存失败')
    inlineSaving.value = false
    return
  }
  // PUT 成功：先直接更新本地数据，让页面立即响应
  const newCatId = inlineCatId.value ?? null
  const newCatName = newCatId
    ? categories.value.find((c) => c.id === newCatId)?.name ?? null
    : null
  paper.value.category_id = newCatId
  paper.value.category = newCatName
  inlineCatEditing.value = false
  ElMessage.success(`分类已更新为「${newCatName ?? '无'}」`)
  // 后台静默刷新，同步服务端最新状态
  try {
    await Promise.all([refreshPaper(), loadCategoriesAndTags()])
  } catch {
    /* 本地已更新，静默忽略刷新失败 */
  } finally {
    inlineSaving.value = false
  }
}

function startInlineTagEdit() {
  inlineTagIds.value = paper.value?.tags.map((t) => t.id) ?? []
  inlineTagEditing.value = true
}

/** 完成标签编辑：关闭编辑器并提示（保存已在每次增删时自动完成） */
function finishInlineTagEdit() {
  inlineTagEditing.value = false
  const tagNames = paper.value?.tags.map((t) => t.name).join('、') || '无'
  ElMessage.success(`标签已更新为「${tagNames}」`)
  // 后台静默刷新，同步服务端最新状态
  Promise.all([refreshPaper(), loadCategoriesAndTags()]).catch(() => {})
}

async function onInlineTagChange(values: (number | string)[]) {
  for (let i = 0; i < values.length; i++) {
    const v = values[i]
    if (typeof v === 'string') {
      const name = v.trim()
      if (!name) continue
      try {
        const tag = await createTag(name)
        allTags.value.push(tag)
        values[i] = tag.id
      } catch {
        values.splice(i, 1)
        i--
      }
    }
  }
  inlineTagIds.value = values as number[]
  // 每次增删都自动保存，但保持编辑器开启以便继续操作
  await saveInlineTags(true)
}

async function saveInlineTags(keepOpen = false) {
  if (!paper.value) return
  inlineSaving.value = true
  try {
    await setPaperTags(paper.value.id, inlineTagIds.value)
  } catch {
    ElMessage.error('保存失败')
    inlineSaving.value = false
    return
  }
  // PUT 成功：先直接更新本地数据，让页面立即响应
  const newTags = inlineTagIds.value
    .map((id) => allTags.value.find((t) => t.id === id))
    .filter((t): t is UserTag => Boolean(t))
    .map((t) => ({ id: t.id, name: t.name, color: t.color }))
  paper.value.tags = newTags
  // keepOpen：多选连续操作，只静默保存不关闭、不提示
  if (keepOpen) {
    inlineSaving.value = false
    return
  }
  inlineTagEditing.value = false
  const tagNames = newTags.map((t) => t.name).join('、') || '无'
  ElMessage.success(`标签已更新为「${tagNames}」`)
  // 后台静默刷新，同步服务端最新状态
  try {
    await Promise.all([refreshPaper(), loadCategoriesAndTags()])
  } catch {
    /* 本地已更新，静默忽略刷新失败 */
  } finally {
    inlineSaving.value = false
  }
}

/** ElSelect allow-create 自动创建新标签 */
async function onTagSelectChange(values: (number | string)[]) {
  for (let i = 0; i < values.length; i++) {
    const v = values[i]
    if (typeof v === 'string') {
      const name = v.trim()
      if (!name) continue
      try {
        const tag = await createTag(name)
        allTags.value.push(tag)
        values[i] = tag.id
      } catch {
        values.splice(i, 1)
        i--
      }
    }
  }
  editForm.value.tagIds = values as number[]
}

function openEditDialog() {
  if (!paper.value) return
  const p = paper.value
  editForm.value = {
    title: p.title,
    authors: p.authors.map((a) => a.name),
    venue: p.venue || '',
    year: p.year || undefined,
    abstract: p.abstract || '',
    keywords: p.keywords || [],
    lang: p.lang,
    authorsText: p.authors.map((a) => a.name).join(', '),
    keywordsText: (p.keywords || []).join(', '),
    categoryId: p.category_id ?? null,
    tagIds: p.tags.map((t) => t.id),
  }
  editVisible.value = true
}

async function saveEditMeta() {
  if (!paper.value) return
  editSaving.value = true
  try {
    const meta: PaperMeta = {
      title: editForm.value.title,
      authors: editForm.value.authorsText
        .split(',')
        .map((s) => s.trim())
        .filter(Boolean),
      venue: editForm.value.venue || undefined,
      year: editForm.value.year || undefined,
      abstract: editForm.value.abstract || undefined,
      keywords: editForm.value.keywordsText
        .split(',')
        .map((s) => s.trim())
        .filter(Boolean),
      lang: editForm.value.lang,
      category_id: editForm.value.categoryId ?? undefined,
    }
    await updatePaperMeta(paper.value.id, meta)
    // 同时保存标签
    await setPaperTags(paper.value.id, editForm.value.tagIds)
  } catch {
    ElMessage.error('保存失败')
    editSaving.value = false
    return
  }
  // PUT 成功后刷新数据；若刷新失败，数据实际已保存，提示用户刷新
  try {
    await Promise.all([refreshPaper(), loadCategoriesAndTags()])
    editVisible.value = false
    ElMessage.success('已保存')
  } catch {
    ElMessage.warning('已保存，刷新数据失败，请刷新页面查看')
  } finally {
    editSaving.value = false
  }
}

async function loadPaper() {
  loading.value = true
  error.value = null
  similar.value = []
  pdfUrl.value = null
  const id = route.params.id as string
  try {
    paper.value = await fetchPaper(id)
    favorited.value = Boolean(paper.value.is_favorited)
    favoriteCount.value = paper.value.favorite_count
    readStatus.value = paper.value.read_status || 'unread'
    pushRecentPaper({ id: paper.value.id, title: paper.value.title })
    pdfUrl.value = await fetchPdfUrl(id)
    try {
      similar.value = await fetchSimilarPapers(id, 4)
    } catch {
      similar.value = []
    }
  } catch {
    paper.value = null
    error.value = '文献不存在或加载失败'
  } finally {
    loading.value = false
  }
}

watch(
  () => route.params.id,
  () => {
    void loadPaper()
  },
)

onMounted(async () => {
  await loadPaper()
  void loadCategoriesAndTags()
})
</script>

<template>
  <div class="space-y-6">
    <div v-if="loading" class="h-64 animate-pulse rounded-2xl border border-line bg-card"></div>

    <div
      v-else-if="error"
      class="flex flex-col items-center gap-3 rounded-2xl border border-dashed border-line-strong bg-card py-16 text-center"
    >
      <p class="text-sm text-ink-3">{{ error }}</p>
      <RouterLink to="/" class="rounded-lg bg-brand px-4 py-2 text-sm text-white">返回文献库</RouterLink>
    </div>

    <template v-else-if="paper">
      <!-- 头部 -->
      <div class="flex flex-wrap items-start justify-between gap-3">
        <div class="max-w-3xl">
          <div
            :key="`meta-${paper.category_id}-${paper.tags.map((t) => t.id).join(',')}`"
            class="flex flex-wrap items-center gap-2 text-xs"
          >
            <!-- 分类：内联编辑 -->
            <template v-if="!inlineCatEditing">
              <span
                v-if="paper.category"
                class="flex cursor-pointer items-center gap-1 rounded-full bg-brand-50 px-2 py-0.5 font-medium text-brand-700 transition hover:bg-brand-100"
                @click="startInlineCatEdit"
              >
                {{ paper.category }}
                <svg class="h-3 w-3 opacity-60" viewBox="0 0 20 20" fill="currentColor"><path d="M13.586 3.586a2 2 0 112.828 2.828l-9 9a2 2 0 01-.879.506l-4 1a1 1 0 01-1.213-1.213l1-4a2 2 0 01.506-.879l9-9z" /></svg>
              </span>
              <button
                v-else
                class="flex items-center gap-1 rounded-full border border-dashed border-line-strong px-2 py-0.5 text-ink-4 transition hover:border-brand-300 hover:text-brand-700"
                @click="startInlineCatEdit"
              >
                + 分类
              </button>
            </template>
            <template v-else>
              <ElSelect
                v-model="inlineCatId"
                placeholder="选择或输入新分类（回车确认）"
                clearable
                filterable
                allow-create
                default-first-option
                :reserve-keyword="false"
                size="small"
                style="width: 200px"
                @change="onInlineCatChange"
              >
                <ElOption
                  v-for="cat in categories"
                  :key="cat.id"
                  :label="`${cat.name}${cat.paper_count ? ` (${cat.paper_count})` : ''}`"
                  :value="cat.id"
                />
              </ElSelect>
              <button
                class="flex h-6 w-6 items-center justify-center rounded border border-line text-ink-3"
                title="取消"
                @click="inlineCatEditing = false"
              >✕</button>
            </template>

            <!-- 标签：内联编辑 -->
            <template v-if="!inlineTagEditing">
              <span
                v-for="tag in paper.tags"
                :key="tag.id"
                class="rounded-full px-2 py-0.5 font-medium"
                :class="tagColorClass(tag.color)"
              >{{ tag.name }}</span>
              <button
                class="flex items-center gap-1 rounded-full border border-dashed border-line-strong px-2 py-0.5 text-ink-4 transition hover:border-brand-300 hover:text-brand-700"
                @click="startInlineTagEdit"
              >
                <svg class="h-3 w-3" viewBox="0 0 20 20" fill="currentColor"><path d="M13.586 3.586a2 2 0 112.828 2.828l-9 9a2 2 0 01-.879.506l-4 1a1 1 0 01-1.213-1.213l1-4a2 2 0 01.506-.879l9-9z" /></svg>
                {{ paper.tags.length ? '' : '+ 标签' }}
              </button>
            </template>
            <template v-else>
              <ElSelect
                v-model="inlineTagIds"
                placeholder="选择或输入新标签（回车确认）"
                multiple
                filterable
                allow-create
                default-first-option
                :reserve-keyword="false"
                size="small"
                style="width: 240px"
                @change="onInlineTagChange"
              >
                <ElOption
                  v-for="tag in allTags"
                  :key="tag.id"
                  :label="tag.name"
                  :value="tag.id"
                />
              </ElSelect>
              <button
                class="flex h-6 w-6 items-center justify-center rounded bg-brand text-white"
                title="完成"
                @click="finishInlineTagEdit"
              >✓</button>
              <button
                class="flex h-6 w-6 items-center justify-center rounded border border-line text-ink-3"
                title="取消"
                @click="inlineTagEditing = false"
              >✕</button>
            </template>

            <span class="rounded-full bg-paper-2 px-2 py-0.5 text-ink-3">
              {{ paper.lang === 'zh' ? '中文' : paper.lang === 'mixed' ? '中英' : 'EN' }}
            </span>
            <span class="rounded-full bg-paper-2 px-2 py-0.5 text-ink-3">
              解析状态：{{ paper.chunk_status }}
            </span>
          </div>
          <h1 class="mt-2 text-xl font-semibold leading-8 text-ink">{{ paper.title }}</h1>
          <p class="mt-1 text-sm text-ink-3">{{ metaText }}</p>
          <p class="mt-1 text-xs text-ink-4">
            <span v-if="paper.arxiv_id">arXiv: {{ paper.arxiv_id }}</span>
            <span v-if="paper.doi" class="ml-3">DOI: {{ paper.doi }}</span>
          </p>
        </div>
        <div class="flex flex-wrap gap-2">
          <button
            class="rounded-lg border px-3.5 py-2 text-sm"
            :class="
              favorited
                ? 'border-amber-300 bg-amber-50 font-medium text-amber-700'
                : 'border-line bg-card text-ink-2 hover:border-line-strong'
            "
            @click="toggleFavorite"
          >
            {{ favorited ? '已收藏' : '收藏' }}
            <span v-if="favoriteCount" class="ml-0.5 text-xs opacity-70">{{ favoriteCount }}</span>
          </button>
          <button
            class="rounded-lg border border-line bg-card px-3.5 py-2 text-sm text-ink-2 hover:border-line-strong"
            @click="openSwitcher"
          >
            切换文献
          </button>
          <button
            class="rounded-lg border border-line bg-card px-3.5 py-2 text-sm text-ink-2 hover:border-line-strong"
            @click="openEditDialog"
          >
            编辑
          </button>
          <select
            :value="readStatus"
            class="rounded-lg border border-line bg-card px-2.5 py-2 text-sm text-ink-2 outline-none"
            @change="changeReadStatus(($event.target as HTMLSelectElement).value as 'unread' | 'reading' | 'read')"
          >
            <option value="unread">未读</option>
            <option value="reading">阅读中</option>
            <option value="read">已读</option>
          </select>
          <button
            class="rounded-lg border border-line bg-card px-3.5 py-2 text-sm text-ink-2 hover:border-line-strong"
            @click="addToCompare"
          >
            加入对比
          </button>
          <RouterLink
            :to="`/chat?paper=${paper.id}`"
            class="rounded-lg bg-brand px-3.5 py-2 text-sm text-white hover:bg-brand-800"
          >
            问问这篇论文
          </RouterLink>
        </div>
      </div>

      <!-- 主体 -->
      <div class="grid gap-5 lg:grid-cols-5">
        <div class="lg:col-span-3">
          <div class="overflow-hidden rounded-2xl border border-line bg-card">
            <div class="flex items-center justify-between border-b border-line-soft px-4 py-2.5">
              <span class="text-sm font-medium text-ink-2">
                PDF 预览
                <span
                  v-if="jumpPage"
                  class="ml-2 rounded-full bg-brand-50 px-2 py-0.5 text-[11px] font-normal text-brand-700"
                >
                  定位到第 {{ jumpPage }} 页
                </span>
              </span>
              <a
                v-if="pdfDisplayUrl"
                :href="pdfDisplayUrl"
                target="_blank"
                rel="noopener"
                class="text-xs text-brand-700 hover:underline"
              >
                新窗口打开 ↗
              </a>
            </div>
            <iframe v-if="pdfDisplayUrl" :src="pdfDisplayUrl" class="h-[70vh] w-full" title="PDF 预览"></iframe>
            <div v-else class="flex h-[40vh] items-center justify-center text-sm text-ink-4">
              PDF 暂不可用
            </div>
          </div>
        </div>

        <div class="space-y-5 lg:col-span-2">
          <!-- AI 结构化摘要 -->
          <div class="rounded-2xl border border-line bg-card p-5">
            <p class="text-sm font-semibold text-ink">AI 结构化摘要</p>
            <div v-if="summaryEntries.length" class="mt-3 space-y-3">
              <div v-for="entry in summaryEntries" :key="entry.label">
                <p class="text-xs font-medium text-brand-700">{{ entry.label }}</p>
                <p class="mt-0.5 text-xs leading-5 text-ink-2">{{ entry.value }}</p>
              </div>
            </div>
            <p v-else class="mt-2 text-xs text-ink-4">待解析流水线生成</p>
          </div>

          <!-- 论文摘要 -->
          <div class="rounded-2xl border border-line bg-card p-5">
            <p class="text-sm font-semibold text-ink">论文摘要</p>
            <p class="mt-2 max-h-72 overflow-y-auto whitespace-pre-line text-xs leading-6 text-ink-2">
              {{ paper.abstract || '暂无摘要' }}
            </p>
          </div>

          <!-- 元数据 -->
          <div class="rounded-2xl border border-line bg-card p-5">
            <p class="text-sm font-semibold text-ink">元数据</p>
            <dl class="mt-2 space-y-1.5 text-xs text-ink-3">
              <div class="flex justify-between gap-3"><dt>文献 ID</dt><dd class="text-ink-2">{{ paper.id }}</dd></div>
              <div class="flex justify-between gap-3"><dt>语言</dt><dd class="text-ink-2">{{ paper.lang }}</dd></div>
              <div class="flex justify-between gap-3"><dt>DOI</dt><dd class="text-ink-2">{{ paper.doi || '—' }}</dd></div>
              <div v-if="paper.keywords && paper.keywords.length" class="flex justify-between gap-3">
                <dt class="shrink-0">关键词</dt>
                <dd class="flex flex-wrap justify-end gap-1">
                  <span v-for="kw in paper.keywords" :key="kw" class="rounded bg-paper-2 px-1.5 py-0.5 text-ink-2">{{ kw }}</span>
                </dd>
              </div>
              <div class="flex justify-between gap-3"><dt>浏览</dt><dd class="text-ink-2">{{ paper.view_count }}</dd></div>
              <div class="flex justify-between gap-3"><dt>收藏</dt><dd class="text-ink-2">{{ favoriteCount || paper.favorite_count }}</dd></div>
              <div class="flex justify-between gap-3"><dt>解析状态</dt><dd class="text-ink-2">{{ paper.chunk_status }}</dd></div>
            </dl>
          </div>
        </div>
      </div>

      <!-- 相似文献 -->
      <div v-if="similar.length" class="space-y-3">
        <h2 class="text-base font-semibold text-ink">相似文献</h2>
        <div class="grid grid-cols-1 gap-5 sm:grid-cols-2 lg:grid-cols-4">
          <PaperCard v-for="item in similar" :key="item.id" :paper="item" />
        </div>
      </div>

      <!-- 切换文献 -->
      <el-dialog v-model="switcherVisible" title="切换文献" width="560px">
        <div class="flex flex-wrap items-center gap-2">
          <input
            v-model="switchKeyword"
            placeholder="搜索标题 / 关键词（回车搜索）"
            class="min-w-[200px] flex-1 rounded-lg border border-line bg-card px-3 py-1.5 text-sm outline-none focus:border-brand-400"
            @keydown.enter="loadSwitcher()"
          />
          <el-button @click="loadSwitcher()">搜索</el-button>
        </div>

        <div v-if="recent.length" class="mt-3">
          <p class="text-[11px] text-ink-4">最近浏览</p>
          <div class="mt-1 flex flex-wrap gap-1.5">
            <button
              v-for="item in recent"
              :key="item.id"
              class="max-w-[45%] truncate rounded-full border border-line bg-card px-2.5 py-1 text-[11px] text-ink-2 hover:border-brand-300 hover:text-brand-800"
              @click="switchTo(item.id)"
            >
              {{ item.title }}
            </button>
          </div>
        </div>

        <div class="mt-3 max-h-[40vh] space-y-1 overflow-y-auto pr-1">
          <div v-if="switchLoading" class="py-6 text-center text-xs text-ink-4">加载中…</div>
          <button
            v-for="item in switchItems"
            :key="item.id"
            class="block w-full rounded-lg border border-line-soft p-2.5 text-left hover:border-brand-300 hover:bg-brand-50/40"
            @click="switchTo(item.id)"
          >
            <p class="truncate text-xs font-medium text-ink-2">{{ item.title }}</p>
            <p class="mt-0.5 text-[11px] text-ink-4">{{ item.venue || '' }} {{ item.year || '' }}</p>
          </button>
          <p v-if="!switchLoading && !switchItems.length" class="py-6 text-center text-xs text-ink-4">
            没有匹配的文献
          </p>
        </div>
      </el-dialog>

      <!-- 编辑元数据 -->
      <el-dialog v-model="editVisible" title="编辑文献信息" width="560px">
        <div class="space-y-4">
          <div>
            <label class="text-xs font-medium text-ink-2">标题</label>
            <input
              v-model="editForm.title"
              class="mt-1 w-full rounded-lg border border-line bg-card px-3 py-1.5 text-sm outline-none focus:border-brand-400"
            />
          </div>
          <div>
            <label class="text-xs font-medium text-ink-2">作者（用英文逗号分隔）</label>
            <input
              v-model="editForm.authorsText"
              class="mt-1 w-full rounded-lg border border-line bg-card px-3 py-1.5 text-sm outline-none focus:border-brand-400"
              placeholder="Author A, Author B"
            />
          </div>
          <div class="flex gap-3">
            <div class="flex-1">
              <label class="text-xs font-medium text-ink-2">期刊 / 会议</label>
              <input
                v-model="editForm.venue"
                class="mt-1 w-full rounded-lg border border-line bg-card px-3 py-1.5 text-sm outline-none focus:border-brand-400"
              />
            </div>
            <div class="w-28">
              <label class="text-xs font-medium text-ink-2">年份</label>
              <input
                v-model.number="editForm.year"
                type="number"
                class="mt-1 w-full rounded-lg border border-line bg-card px-3 py-1.5 text-sm outline-none focus:border-brand-400"
              />
            </div>
          </div>
          <div>
            <label class="text-xs font-medium text-ink-2">关键词（用英文逗号分隔）</label>
            <input
              v-model="editForm.keywordsText"
              class="mt-1 w-full rounded-lg border border-line bg-card px-3 py-1.5 text-sm outline-none focus:border-brand-400"
              placeholder="keyword1, keyword2"
            />
          </div>
          <!-- 分类 + 标签 -->
          <div class="grid gap-4 sm:grid-cols-2">
            <div>
              <label class="text-xs font-medium text-ink-2">分类</label>
              <ElSelect
                v-model="editForm.categoryId"
                placeholder="选择、搜索或输入新分类名"
                clearable
                filterable
                allow-create
                default-first-option
                :reserve-keyword="false"
                size="default"
                class="mt-1 w-full"
                @change="onCatSelectChange"
              >
                <ElOption
                  v-for="cat in categories"
                  :key="cat.id"
                  :label="cat.name"
                  :value="cat.id"
                />
              </ElSelect>
            </div>
            <div>
              <label class="text-xs font-medium text-ink-2">标签</label>
              <ElSelect
                v-model="editForm.tagIds"
                placeholder="选择或输入新标签"
                multiple
                filterable
                allow-create
                default-first-option
                :reserve-keyword="false"
                size="default"
                class="mt-1 w-full"
                @change="onTagSelectChange"
              >
                <ElOption
                  v-for="tag in allTags"
                  :key="tag.id"
                  :label="tag.name"
                  :value="tag.id"
                />
              </ElSelect>
            </div>
          </div>
          <div>
            <label class="text-xs font-medium text-ink-2">语言</label>
            <select
              v-model="editForm.lang"
              class="mt-1 w-full rounded-lg border border-line bg-card px-3 py-1.5 text-sm outline-none focus:border-brand-400"
            >
              <option value="en">English</option>
              <option value="zh">中文</option>
              <option value="mixed">混合</option>
            </select>
          </div>
          <div>
            <label class="text-xs font-medium text-ink-2">摘要</label>
            <textarea
              v-model="editForm.abstract"
              rows="5"
              class="mt-1 w-full rounded-lg border border-line bg-card px-3 py-1.5 text-sm outline-none focus:border-brand-400"
            ></textarea>
          </div>
        </div>
        <template #footer>
          <el-button @click="editVisible = false">取消</el-button>
          <el-button type="primary" :loading="editSaving" @click="saveEditMeta">保存</el-button>
        </template>
      </el-dialog>
    </template>
  </div>
</template>
