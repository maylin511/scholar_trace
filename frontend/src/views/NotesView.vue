<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'

import { deleteNote, fetchNotes, type NoteListItem } from '@/api/notes'
import { useAuthStore } from '@/stores/auth'

const auth = useAuthStore()
const keyword = ref('')
const page = ref(1)
const size = 10
const total = ref(0)
const items = ref<NoteListItem[]>([])
const loading = ref(false)
const error = ref<string | null>(null)

const totalPages = computed(() => Math.max(1, Math.ceil(total.value / size)))

async function load() {
  if (!auth.isLoggedIn) {
    items.value = []
    total.value = 0
    return
  }
  loading.value = true
  error.value = null
  try {
    const res = await fetchNotes({
      keyword: keyword.value.trim() || undefined,
      page: page.value,
      size,
    })
    items.value = res.items
    total.value = res.total
  } catch {
    error.value = '加载失败，请确认后端已启动'
  } finally {
    loading.value = false
  }
}

function search() {
  page.value = 1
  void load()
}

function goPage(target: number) {
  if (target < 1 || target > totalPages.value) return
  page.value = target
  void load()
}

async function removeNote(item: NoteListItem) {
  try {
    await ElMessageBox.confirm(`确定删除笔记《${item.title}》？`, '删除笔记', { type: 'warning' })
    await deleteNote(item.id)
    ElMessage.success('已删除')
    await load()
  } catch (err) {
    if (err !== 'cancel') ElMessage.error('删除失败')
  }
}

onMounted(async () => {
  await auth.restore()
  await load()
})
</script>

<template>
  <div class="space-y-5">
    <div class="flex flex-wrap items-center justify-between gap-3">
      <div>
        <h1 class="text-lg font-semibold text-ink">文献笔记</h1>
        <p class="mt-0.5 text-xs text-ink-4">个人阅读笔记，仅自己可见，随时编辑。</p>
      </div>
      <div v-if="auth.isLoggedIn" class="flex items-center gap-2">
        <input
          v-model="keyword"
          placeholder="搜索笔记标题 / 内容"
          class="w-56 rounded-xl border border-line bg-card px-3 py-2 text-sm outline-none focus:border-brand-400"
          @keydown.enter="search"
        />
        <button class="rounded-xl bg-brand px-3.5 py-2 text-sm text-white" @click="search">搜索</button>
        <RouterLink
          to="/notes/new"
          class="rounded-xl bg-brand px-4 py-2 text-sm font-medium text-white hover:bg-brand-800"
        >
          写笔记
        </RouterLink>
      </div>
    </div>

    <!-- 未登录 -->
    <div
      v-if="!auth.loading && !auth.isLoggedIn"
      class="flex flex-col items-center gap-3 rounded-2xl border border-dashed border-line-strong bg-card py-16 text-center"
    >
      <p class="text-sm text-ink-3">登录后查看你的笔记</p>
      <RouterLink to="/login" class="rounded-lg bg-brand px-4 py-2 text-sm text-white">去登录</RouterLink>
    </div>

    <template v-else>

      <div v-if="error" class="rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-600">
        {{ error }}
      </div>

      <div v-if="loading" class="space-y-3">
        <div v-for="i in 3" :key="i" class="h-24 animate-pulse rounded-2xl border border-line bg-card"></div>
      </div>

      <div v-else-if="items.length" class="space-y-3">
        <div
          v-for="item in items"
          :key="item.id"
          class="rounded-2xl border border-line bg-card p-4 transition hover:border-brand-300"
        >
          <div class="flex flex-wrap items-start justify-between gap-2">
            <RouterLink :to="`/notes/${item.id}`" class="text-sm font-semibold text-ink hover:text-brand-800">
              {{ item.title }}
            </RouterLink>
            <span class="rounded-full bg-paper-2 px-2 py-0.5 text-[11px] text-ink-3">🔒 仅自己可见</span>
          </div>
          <p class="mt-1 line-clamp-2 text-xs leading-5 text-ink-3">{{ item.excerpt }}</p>
          <div class="mt-2 flex flex-wrap items-center gap-2 text-[11px] text-ink-4">
            <span v-if="item.username">✍ {{ item.username }}</span>
            <span>{{ new Date(item.created_at).toLocaleString() }}</span>
            <span v-for="tag in item.tags" :key="tag" class="rounded-full bg-paper-2 px-2 py-0.5">
              {{ tag }}
            </span>
          </div>
          <div class="mt-2 flex flex-wrap gap-2">
            <RouterLink
              :to="`/notes/${item.id}`"
              class="rounded-md bg-card px-2 py-1 text-[11px] text-ink-2 ring-1 ring-line hover:bg-paper"
            >
              查看
            </RouterLink>
            <RouterLink
              :to="`/notes/${item.id}/edit`"
              class="rounded-md bg-card px-2 py-1 text-[11px] text-ink-2 ring-1 ring-line hover:bg-paper"
            >
              编辑
            </RouterLink>
            <button
              class="rounded-md bg-card px-2 py-1 text-[11px] text-rose-600 ring-1 ring-rose-100 hover:bg-rose-50"
              @click="removeNote(item)"
            >
              删除
            </button>
          </div>
        </div>
      </div>

      <!-- 空状态 -->
      <div
        v-else
        class="flex flex-col items-center justify-center gap-2 rounded-2xl border border-dashed border-line-strong bg-card py-16 text-center"
      >
        <p class="text-sm font-medium text-ink-2">还没有笔记</p>
        <p class="text-xs text-ink-4">写下你的第一篇阅读笔记</p>
        <RouterLink to="/notes/new" class="mt-1 rounded-lg bg-brand px-4 py-2 text-sm text-white">
          写第一篇笔记
        </RouterLink>
      </div>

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
