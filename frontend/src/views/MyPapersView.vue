<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { ElMessage } from 'element-plus'

import { fetchCategories, fetchPapers, semanticSearchPapers } from '@/api/papers'
import { fetchTags, tagColorClass, type UserTag } from '@/api/tags'
import PaperCard from '@/components/PaperCard.vue'
import { useAuthStore } from '@/stores/auth'
import type { CategoryInfo, PaperCardData } from '@/types'

const auth = useAuthStore()

const items = ref<PaperCardData[]>([])
const total = ref(0)
const page = ref(1)
const size = 12
const keyword = ref('')
const lang = ref('')
const readStatus = ref('')
const activeTagId = ref<number | null>(null)
const activeCategorySlug = ref<string>('')
const tags = ref<UserTag[]>([])
const categories = ref<CategoryInfo[]>([])
const loading = ref(false)
const error = ref<string | null>(null)

/* ---- 统一搜索 ---- */
const searchQuery = ref('')
/** 搜索模式：keyword = 关键词，semantic = 语义 */
const searchMode = ref<'keyword' | 'semantic'>('keyword')
const semanticLoading = ref(false)
const semanticMode = ref(false)

const totalPages = computed(() => Math.max(1, Math.ceil(total.value / size)))

async function loadTags() {
  try {
    tags.value = await fetchTags()
  } catch {
    tags.value = []
  }
}

async function loadCategories() {
  try {
    categories.value = await fetchCategories()
  } catch {
    categories.value = []
  }
}

async function loadPapers() {
  if (!auth.isLoggedIn) return
  loading.value = true
  error.value = null
  try {
    const res = await fetchPapers({
      scope: 'mine',
      keyword: keyword.value.trim() || undefined,
      lang: lang.value || undefined,
      read_status: (readStatus.value || undefined) as 'unread' | 'reading' | 'read' | undefined,
      tag_id: activeTagId.value ?? undefined,
      category: activeCategorySlug.value || undefined,
      page: page.value,
      size,
    })
    items.value = res.items
    total.value = res.total
  } catch {
    error.value = '加载失败：请确认后端已启动（http://127.0.0.1:8000）'
  } finally {
    loading.value = false
  }
}

function selectTag(tagId: number | null) {
  activeTagId.value = tagId
  page.value = 1
  semanticMode.value = false
  void loadPapers()
}

function selectCategory(slug: string) {
  activeCategorySlug.value = activeCategorySlug.value === slug ? '' : slug
  page.value = 1
  semanticMode.value = false
  void loadPapers()
}

/** 统一搜索入口：根据 searchMode 决定走关键词还是语义 */
function doSearch() {
  const q = searchQuery.value.trim()
  if (!q) return
  if (searchMode.value === 'semantic') {
    void semanticSearch(q)
  } else {
    keyword.value = q
    page.value = 1
    semanticMode.value = false
    void loadPapers()
  }
}

async function semanticSearch(q: string) {
  semanticLoading.value = true
  semanticMode.value = true
  error.value = null
  try {
    const res = await semanticSearchPapers(q, size)
    items.value = res.items
    total.value = res.total
    page.value = 1
  } catch {
    error.value = '语义搜索失败，请确认检索服务（ES / Milvus）已启动'
  } finally {
    semanticLoading.value = false
  }
}

/** 切换搜索模式时清空输入 */
function switchMode(mode: 'keyword' | 'semantic') {
  searchMode.value = mode
  searchQuery.value = ''
  if (mode === 'keyword') {
    keyword.value = ''
  }
}

function exitSemanticMode() {
  semanticMode.value = false
  searchQuery.value = ''
  void loadPapers()
}

function goPage(target: number) {
  if (target < 1 || target > totalPages.value) return
  page.value = target
  void loadPapers()
}

onMounted(async () => {
  await auth.restore()
  await Promise.all([loadTags(), loadCategories(), loadPapers()])
})
</script>

<template>
  <div class="space-y-5">
    <div class="flex flex-wrap items-center justify-between gap-3">
      <div>
        <h1 class="text-lg font-semibold text-ink">我的文献</h1>
        <p class="mt-0.5 text-xs text-ink-4">个人文献库 · 仅自己可见 · 按分类 / 标签筛选</p>
      </div>
      <RouterLink
        to="/library"
        class="rounded-xl bg-brand px-4 py-2 text-sm font-medium text-white hover:bg-brand-800"
      >
        上传 / 管理 →
      </RouterLink>
    </div>

    <!-- 未登录 -->
    <div
      v-if="!auth.loading && !auth.isLoggedIn"
      class="flex flex-col items-center gap-3 rounded-2xl border border-dashed border-line-strong bg-card py-16 text-center"
    >
      <p class="text-sm text-ink-3">登录后即可浏览你的个人文献库</p>
      <RouterLink to="/login" class="rounded-lg bg-brand px-4 py-2 text-sm text-white">去登录</RouterLink>
    </div>

    <template v-else>
      <!-- 统一搜索栏 -->
      <section class="rounded-2xl border border-line bg-card p-4 shadow-card">
        <div class="flex flex-wrap items-center gap-3">
          <!-- 模式切换 -->
          <div class="flex shrink-0 rounded-xl border border-line bg-paper p-0.5">
            <button
              class="rounded-lg px-3 py-1.5 text-xs font-medium transition"
              :class="searchMode === 'keyword' ? 'bg-brand text-white shadow-sm' : 'text-ink-3 hover:text-ink'"
              @click="switchMode('keyword')"
            >
              关键词搜索
            </button>
            <button
              class="rounded-lg px-3 py-1.5 text-xs font-medium transition"
              :class="searchMode === 'semantic' ? 'bg-brand text-white shadow-sm' : 'text-ink-3 hover:text-ink'"
              @click="switchMode('semantic')"
            >
              语义搜索
            </button>
          </div>

          <!-- 搜索输入 -->
          <div class="flex flex-1 items-center gap-2">
            <input
              v-model="searchQuery"
              type="text"
              :placeholder="searchMode === 'semantic'
                ? '用自然语言描述，如「多模态大模型的评测方法」'
                : '按标题 / 摘要关键词搜索'"
              class="flex-1 rounded-xl border border-line bg-paper px-4 py-2.5 text-sm text-ink outline-none transition focus:border-brand-400 focus:ring-2 focus:ring-brand-100"
              @keydown.enter="doSearch"
            />
            <button
              class="shrink-0 rounded-xl bg-brand px-5 py-2.5 text-sm font-medium text-white transition hover:bg-brand-800 disabled:opacity-50"
              :disabled="semanticLoading"
              @click="doSearch"
            >
              {{ semanticLoading ? '搜索中…' : (searchMode === 'semantic' ? '语义搜索' : '搜索') }}
            </button>
          </div>

          <button
            v-if="semanticMode"
            class="shrink-0 rounded-xl border border-line bg-card px-4 py-2.5 text-sm text-ink-2 hover:bg-paper"
            @click="exitSemanticMode"
          >
            ← 返回列表
          </button>
        </div>

        <!-- 关键词模式：语言+状态筛选 -->
        <div v-if="searchMode === 'keyword' && !semanticMode" class="mt-3 flex flex-wrap items-center gap-2">
          <select
            v-model="lang"
            class="rounded-xl border border-line bg-card px-3 py-2 text-sm text-ink-2 outline-none"
            @change="() => { keyword = searchQuery; page = 1; semanticMode = false; void loadPapers() }"
          >
            <option value="">全部语言</option>
            <option value="zh">中文</option>
            <option value="en">英文</option>
            <option value="mixed">中英</option>
          </select>
          <select
            v-model="readStatus"
            class="rounded-xl border border-line bg-card px-3 py-2 text-sm text-ink-2 outline-none"
            @change="() => { keyword = searchQuery; page = 1; semanticMode = false; void loadPapers() }"
          >
            <option value="">全部状态</option>
            <option value="unread">未读</option>
            <option value="reading">阅读中</option>
            <option value="read">已读</option>
          </select>
        </div>

        <p v-if="semanticMode" class="mt-2 text-xs text-brand-600">
          🔍 语义搜索结果（按相关性排序，不受上方筛选影响）
        </p>
      </section>

      <!-- 分类筛选栏 -->
      <div v-if="categories.length" class="flex flex-wrap items-center gap-2">
        <span class="mr-1 text-xs font-medium text-ink-4">分类</span>
        <button
          class="rounded-full px-3.5 py-1.5 text-sm transition"
          :class="
            activeCategorySlug === ''
              ? 'bg-brand text-white'
              : 'border border-line bg-card text-ink-2 hover:border-line-strong'
          "
          @click="selectCategory('')"
        >
          全部
        </button>
        <button
          v-for="cat in categories"
          :key="cat.id"
          class="rounded-full px-3.5 py-1.5 text-sm transition"
          :class="
            activeCategorySlug === cat.slug
              ? 'bg-brand text-white'
              : 'border border-line bg-card text-ink-2 hover:border-line-strong'
          "
          @click="selectCategory(cat.slug)"
        >
          {{ cat.name }}
          <span v-if="cat.paper_count" class="ml-1 text-[11px] opacity-70">{{ cat.paper_count }}</span>
        </button>
      </div>

      <!-- 标签筛选栏 -->
      <div v-if="tags.length" class="flex flex-wrap items-center gap-2">
        <span class="mr-1 text-xs font-medium text-ink-4">标签</span>
        <button
          class="rounded-full px-3.5 py-1.5 text-sm transition"
          :class="
            activeTagId === null
              ? 'bg-accent text-white'
              : 'border border-line bg-card text-ink-2 hover:border-line-strong'
          "
          @click="selectTag(null)"
        >
          全部
        </button>
        <button
          v-for="tag in tags"
          :key="tag.id"
          class="inline-flex items-center gap-1.5 rounded-full px-3.5 py-1.5 text-sm transition"
          :class="
            activeTagId === tag.id
              ? tagColorClass(tag.color) + ' ring-2 ring-offset-1'
              : 'border border-line bg-card text-ink-2 hover:border-line-strong'
          "
          @click="selectTag(tag.id)"
        >
          <span class="h-1.5 w-1.5 rounded-full" :class="tagColorClass(tag.color).split(' ')[0]"></span>
          {{ tag.name }}
          <span v-if="tag.paper_count" class="text-[11px] opacity-70">{{ tag.paper_count }}</span>
        </button>
        <RouterLink
          to="/admin/categories"
          class="ml-auto text-xs text-brand-600 hover:underline"
        >
          管理分类 / 标签 →
        </RouterLink>
      </div>

      <!-- 文献列表 -->
      <div v-if="loading" class="flex items-center justify-center py-16">
        <span class="text-sm text-ink-4">加载中…</span>
      </div>

      <div v-else-if="error" class="flex flex-col items-center gap-2 py-16 text-center">
        <p class="text-sm text-rose-500">{{ error }}</p>
        <button class="rounded-lg bg-brand px-4 py-2 text-sm text-white" @click="loadPapers">重试</button>
      </div>

      <div v-else-if="items.length" class="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4">
        <PaperCard v-for="paper in items" :key="paper.id" :paper="paper" />
      </div>

      <div
        v-else
        class="flex flex-col items-center justify-center gap-2 rounded-2xl border border-dashed border-line-strong bg-card py-16 text-center"
      >
        <p class="text-sm font-medium text-ink-2">暂无文献</p>
        <p class="text-xs text-ink-4">去「上传 / 管理」页上传 PDF，解析完成后会出现在这里</p>
        <RouterLink to="/library" class="mt-1 rounded-lg bg-brand px-4 py-2 text-sm text-white">
          去上传
        </RouterLink>
      </div>

      <!-- 分页 -->
      <div v-if="total > 0" class="flex items-center justify-center gap-3 pt-2 text-sm text-ink-3">
        <button
          class="rounded-lg border border-line bg-card px-3 py-1.5 disabled:opacity-40"
          :disabled="page <= 1"
          @click="goPage(page - 1)"
        >
          上一页
        </button>
        <span>第 {{ page }} / {{ totalPages }} 页 · 共 {{ total }} 篇</span>
        <button
          class="rounded-lg border border-line bg-card px-3 py-1.5 disabled:opacity-40"
          :disabled="page >= totalPages"
          @click="goPage(page + 1)"
        >
          下一页
        </button>
      </div>
    </template>
  </div>
</template>
