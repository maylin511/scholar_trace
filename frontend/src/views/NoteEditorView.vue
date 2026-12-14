<script setup lang="ts">
import { computed, onMounted, reactive, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { MdEditor } from 'md-editor-v3'
import 'md-editor-v3/lib/style.css'

import { createNote, fetchNote, updateNote } from '@/api/notes'
import { fetchPapers } from '@/api/papers'
import { useAuthStore } from '@/stores/auth'
import type { PaperCardData } from '@/types'

const route = useRoute()
const router = useRouter()
const auth = useAuthStore()

const editingId = computed(() => (route.params.id ? Number(route.params.id) : null))
const form = reactive({
  title: '',
  content: '',
  tagsText: '',
})
const selectedPapers = ref<{ id: number; title: string }[]>([])
const saving = ref(false)
const spaces = ref<{ id: number; name: string }[]>([])
const selectedSpaceId = ref<number | null>(null)

// 关联文献选择器
const pickerVisible = ref(false)
const pickerKeyword = ref('')
const pickerItems = ref<PaperCardData[]>([])
const pickerLoading = ref(false)

async function loadForEdit() {
  if (!editingId.value) return
  try {
    const note = await fetchNote(editingId.value)
    if (!note.can_edit) {
      ElMessage.warning('该笔记不可编辑')
      void router.replace('/notes')
      return
    }
    form.title = note.title
    form.content = note.content
    form.tagsText = note.tags.join(', ')
    selectedPapers.value = note.papers
  } catch {
    ElMessage.error('加载笔记失败')
    void router.replace('/notes')
  }
}

function openPicker() {
  pickerVisible.value = true
  pickerKeyword.value = ''
  void loadPicker()
}

async function loadPicker() {
  pickerLoading.value = true
  try {
    const res = await fetchPapers({
      keyword: pickerKeyword.value.trim() || undefined,
      scope: 'mine',
      page: 1,
      size: 8,
    })
    pickerItems.value = res.items.filter(
      (paper) => !selectedPapers.value.some((item) => item.id === paper.id),
    )
  } catch {
    pickerItems.value = []
  } finally {
    pickerLoading.value = false
  }
}

function addPaper(paper: PaperCardData) {
  if (selectedPapers.value.length >= 5) {
    ElMessage.warning('最多关联 5 篇文献')
    return
  }
  selectedPapers.value.push({ id: paper.id, title: paper.title })
  pickerVisible.value = false
}

function removePaper(id: number) {
  selectedPapers.value = selectedPapers.value.filter((item) => item.id !== id)
}

async function save() {
  if (!form.title.trim() || !form.content.trim()) {
    ElMessage.warning('请填写标题和内容')
    return
  }
  const tags = form.tagsText
    .split(/[,，、\s]+/)
    .map((tag) => tag.trim())
    .filter(Boolean)
    .slice(0, 10)
  const payload = {
    title: form.title.trim(),
    content: form.content,
    paper_ids: selectedPapers.value.map((paper) => paper.id),
    tags,
  }

  saving.value = true
  try {
    if (editingId.value) {
      await updateNote(editingId.value, payload)
      ElMessage.success('笔记已保存')
      void router.push(`/notes/${editingId.value}`)
    } else {
      const result = await createNote(payload, selectedSpaceId.value ?? undefined)
      ElMessage.success('笔记已保存')
      void router.push(`/notes/${result.id}`)
    }
  } catch {
    ElMessage.error('保存失败')
  } finally {
    saving.value = false
  }
}

onMounted(async () => {
  await auth.restore()
  if (!auth.isLoggedIn) {
    ElMessage.warning('请先登录')
    void router.replace('/login')
    return
  }
  // 从空间详情页跳转过来时预选空间
  const rawSpace = route.query.space
  if (rawSpace) {
    selectedSpaceId.value = Number(rawSpace)
  }
  // 加载空间列表
  try {
    const { fetchSpaces } = await import('@/api/space')
    spaces.value = (await fetchSpaces()).map((s) => ({ id: s.id, name: s.name }))
  } catch {
    /* ignore */
  }
  await loadForEdit()
})
</script>

<template>
  <div class="mx-auto max-w-4xl space-y-5">
    <RouterLink to="/notes" class="text-xs text-brand-700 hover:underline">← 返回我的笔记</RouterLink>

    <div class="rounded-2xl border border-line bg-card p-6 shadow-card">
      <h1 class="font-display text-xl font-semibold text-ink">{{ editingId ? '编辑笔记' : '新建笔记' }}</h1>

      <!-- 标题 -->
      <div class="mt-4">
        <label class="mb-1 block text-xs font-medium text-ink-3">标题</label>
        <el-input v-model="form.title" placeholder="输入笔记标题" maxlength="100" size="large" />
      </div>

      <!-- 课题空间选择 -->
      <div v-if="!editingId && spaces.length" class="mt-4">
        <label class="mb-1 block text-xs font-medium text-ink-3">保存到课题空间（可选）</label>
        <ElSelect
          v-model="selectedSpaceId"
          placeholder="不选则保存到个人笔记"
          clearable
          size="default"
          style="width: 100%"
        >
          <ElOption
            v-for="sp in spaces"
            :key="sp.id"
            :label="sp.name"
            :value="sp.id"
          />
        </ElSelect>
      </div>

      <!-- Markdown 编辑器 -->
      <div class="mt-4">
        <label class="mb-1 block text-xs font-medium text-ink-3">内容（支持 Markdown）</label>
        <MdEditor
          v-model="form.content"
          :style="{ height: '420px', width: '100%' }"
          language="zh-CN"
          :toolbars="[
            'bold', 'italic', 'underline', 'strikeThrough',
            '-',
            'quote', 'unorderedList', 'orderedList', 'task',
            '-',
            'code', 'codeRow', 'link', 'image',
            '-',
            'table', 'mermaid',
            '-',
            'preview', 'previewOnly',
          ]"
          placeholder="支持 Markdown 语法，如 **加粗**、## 标题、- 列表、> 引用、```代码``` 等"
          showCodeRowNumber
        />
      </div>

      <!-- 标签 -->
      <div class="mt-4">
        <label class="mb-1 block text-xs font-medium text-ink-3">标签（逗号分隔，最多 10 个）</label>
        <el-input v-model="form.tagsText" placeholder="如：RAG, 检索增强, 大模型" />
      </div>

      <!-- 关联文献 -->
      <div class="mt-4">
        <div class="flex items-center justify-between">
          <label class="text-xs font-medium text-ink-3">关联文献（最多 5 篇）</label>
          <button
            v-if="selectedPapers.length < 5"
            class="text-xs text-brand-700 hover:underline"
            @click="openPicker"
          >
            + 添加文献
          </button>
        </div>
        <div v-if="selectedPapers.length" class="mt-2 space-y-1.5">
          <div
            v-for="paper in selectedPapers"
            :key="paper.id"
            class="flex items-center justify-between rounded-lg bg-paper-2 px-3 py-2"
          >
            <RouterLink :to="`/papers/${paper.id}`" class="truncate text-xs text-ink-2 hover:text-brand-700">
              《{{ paper.title }}》
            </RouterLink>
            <button class="ml-2 shrink-0 text-[11px] text-rose-500 hover:underline" @click="removePaper(paper.id)">
              移除
            </button>
          </div>
        </div>
        <p v-else class="mt-2 text-xs text-ink-4">暂未关联文献</p>
      </div>

      <!-- 操作按钮 -->
      <div class="mt-6 flex justify-end gap-2 border-t border-line-soft pt-4">
        <RouterLink
          to="/notes"
          class="rounded-xl border border-line bg-card px-4 py-2 text-sm text-ink-2 hover:bg-paper"
        >
          取消
        </RouterLink>
        <button
          class="rounded-xl bg-brand px-6 py-2 text-sm font-medium text-white hover:bg-brand-800 disabled:opacity-50"
          :disabled="saving"
          @click="save"
        >
          {{ saving ? '保存中…' : '保存笔记' }}
        </button>
      </div>
    </div>

    <!-- 文献选择器弹窗 -->
    <el-dialog v-model="pickerVisible" title="选择关联文献" width="520px">
      <div class="flex gap-2">
        <el-input v-model="pickerKeyword" placeholder="搜索文献标题" @keydown.enter="loadPicker" />
        <el-button @click="loadPicker()">搜索</el-button>
      </div>

      <div class="mt-3 max-h-[46vh] space-y-1 overflow-y-auto pr-1">
        <div v-if="pickerLoading" class="py-8 text-center text-xs text-ink-4">加载中…</div>
        <button
          v-for="paper in pickerItems"
          :key="paper.id"
          class="block w-full rounded-lg border border-line-soft p-2.5 text-left hover:border-brand-300 hover:bg-brand-50/40"
          @click="addPaper(paper)"
        >
          <p class="truncate text-xs font-medium text-ink-2">{{ paper.title }}</p>
          <p class="mt-0.5 text-[11px] text-ink-4">{{ paper.venue || '' }} {{ paper.year || '' }}</p>
        </button>
        <p v-if="!pickerLoading && !pickerItems.length" class="py-8 text-center text-xs text-ink-4">
          没有可关联的文献
        </p>
      </div>
    </el-dialog>
  </div>
</template>
