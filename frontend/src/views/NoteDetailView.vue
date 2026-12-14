<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { useRoute } from 'vue-router'
import { ElMessage } from 'element-plus'
import { MdPreview } from 'md-editor-v3'
import 'md-editor-v3/lib/preview.css'

import { fetchNote, type NoteDetail } from '@/api/notes'

const route = useRoute()
const note = ref<NoteDetail | null>(null)
const loading = ref(true)
const error = ref('')

async function load() {
  note.value = await fetchNote(Number(route.params.id))
}

function exportMarkdown() {
  if (!note.value) return
  const md = `# ${note.value.title}\n\n`
    + `> ${note.value.username || '匿名'} · ${new Date(note.value.created_at).toLocaleString()}\n\n`
    + (note.value.tags.length ? `${note.value.tags.map((t) => `\`${t}\``).join(' ')}\n\n` : '')
    + note.value.content
    + (note.value.papers.length
      ? `\n\n---\n\n## 关联文献\n\n${note.value.papers.map((p) => `- 《${p.title}》`).join('\n')}\n`
      : '')
  const blob = new Blob([md], { type: 'text/markdown;charset=utf-8' })
  const url = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = url
  a.download = `${note.value.title.replace(/[<>:"/\\|?*]/g, '_')}.md`
  document.body.appendChild(a)
  a.click()
  document.body.removeChild(a)
  URL.revokeObjectURL(url)
  ElMessage.success('Markdown 已导出')
}

onMounted(async () => {
  try {
    await load()
  } catch {
    error.value = '笔记不存在或无权查看'
  } finally {
    loading.value = false
  }
})
</script>

<template>
  <div class="mx-auto max-w-3xl space-y-5">
    <RouterLink to="/notes" class="text-xs text-brand-700 hover:underline">← 返回我的笔记</RouterLink>

    <div v-if="loading" class="h-64 animate-pulse rounded-2xl border border-line bg-card"></div>

    <div
      v-else-if="error"
      class="flex flex-col items-center gap-3 rounded-2xl border border-dashed border-line-strong bg-card py-16 text-center"
    >
      <p class="text-sm text-ink-3">{{ error }}</p>
    </div>

    <template v-else-if="note">
      <div class="rounded-2xl border border-line bg-card p-6">
        <div class="flex flex-wrap items-start justify-between gap-2">
          <h1 class="text-xl font-semibold text-ink">{{ note.title }}</h1>
          <span class="rounded-full bg-paper-2 px-2 py-0.5 text-[11px] text-ink-3">🔒 仅自己可见</span>
        </div>
        <p class="mt-1 text-xs text-ink-4">
          <span v-if="note.username">✍ {{ note.username }} · </span>
          {{ new Date(note.created_at).toLocaleString() }}
        </p>

        <div v-if="note.tags.length" class="mt-3 flex flex-wrap gap-1.5">
          <span v-for="tag in note.tags" :key="tag" class="rounded-full bg-paper-2 px-2 py-0.5 text-[11px] text-ink-3">
            {{ tag }}
          </span>
        </div>

        <!-- Markdown 渲染 -->
        <div class="note-md-body mt-4">
          <MdPreview :model-value="note.content" language="zh-CN" />
        </div>

        <div v-if="note.papers.length" class="mt-5 border-t border-line-soft pt-4">
          <p class="text-xs font-medium text-ink-3">关联文献</p>
          <div class="mt-2 flex flex-wrap gap-2">
            <RouterLink
              v-for="paper in note.papers"
              :key="paper.id"
              :to="`/papers/${paper.id}`"
              class="rounded-lg bg-brand-50 px-2.5 py-1 text-[11px] text-brand-800 hover:bg-brand-100"
            >
              《{{ paper.title }}》
            </RouterLink>
          </div>
        </div>

        <div class="mt-5 flex flex-wrap gap-2">
          <RouterLink
            :to="`/notes/${note.id}/edit`"
            class="rounded-lg bg-brand px-3.5 py-2 text-xs text-white hover:bg-brand-800"
          >
            编辑笔记
          </RouterLink>
          <button
            class="rounded-lg border border-line bg-card px-3.5 py-2 text-xs text-ink-2 hover:border-brand-300 hover:text-brand-800"
            @click="exportMarkdown"
          >
            📥 导出 Markdown
          </button>
        </div>
      </div>
    </template>
  </div>
</template>
