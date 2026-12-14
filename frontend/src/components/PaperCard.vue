<script setup lang="ts">
import { computed } from 'vue'

import type { PaperCardData } from '@/types'
import { tagColorClass } from '@/api/tags'

const props = withDefaults(
  defineProps<{ paper: PaperCardData; showStatus?: boolean }>(),
  { showStatus: false },
)

const metaText = computed(() => {
  const names = props.paper.authors.map((a) => a.name).filter(Boolean)
  const parts: string[] = []
  if (names.length) parts.push(names.length > 2 ? `${names[0]} 等` : names.join('、'))
  if (props.paper.venue) parts.push(props.paper.venue)
  if (props.paper.year) parts.push(String(props.paper.year))
  return parts.length ? parts.join(' · ') : '个人上传'
})

const langLabel = computed(() =>
  props.paper.lang === 'zh' ? '中文' : props.paper.lang === 'mixed' ? '中英' : 'EN',
)

const STATUS_LABELS: Record<string, string> = {
  pending: '排队中',
  parsing: '解析中',
  indexing: '索引中',
  failed: '解析失败',
}

const statusLabel = computed(() => STATUS_LABELS[props.paper.chunk_status ?? ''] ?? '')

const statusClass = computed(() =>
  props.paper.chunk_status === 'failed'
    ? 'bg-rose-50 text-rose-600'
    : 'bg-amber-50 text-amber-700',
)
</script>

<template>
  <RouterLink
    :to="`/papers/${paper.id}`"
    class="group flex flex-col overflow-hidden rounded-2xl border border-line bg-card shadow-card transition duration-200 hover:-translate-y-0.5 hover:border-brand-200 hover:shadow-lift"
  >
    <div class="relative h-36 overflow-hidden bg-gradient-to-br from-paper to-paper-2">
      <img
        v-if="paper.cover_url"
        :src="paper.cover_url"
        :alt="paper.title"
        class="h-full w-full object-cover object-top"
        loading="lazy"
      />
      <div v-else class="flex h-full flex-col justify-between p-4">
        <span class="font-display text-lg font-semibold text-ink-4/70">PDF</span>
        <div class="space-y-1.5">
          <div class="h-1.5 w-4/5 rounded-full bg-ink-4/30"></div>
          <div class="h-1.5 w-3/5 rounded-full bg-ink-4/25"></div>
          <div class="h-1.5 w-2/3 rounded-full bg-ink-4/20"></div>
        </div>
      </div>
      <span
        class="absolute right-3 top-3 rounded-full bg-card/90 px-2 py-0.5 text-[11px] font-medium text-ink-3 ring-1 ring-line-soft"
      >
        {{ langLabel }}
      </span>
      <span
        v-if="showStatus && statusLabel"
        class="absolute left-3 top-3 rounded-full px-2 py-0.5 text-[11px] font-medium"
        :class="statusClass"
      >
        {{ statusLabel }}
      </span>
    </div>

    <div class="flex flex-1 flex-col gap-2 p-4">
      <div v-if="paper.category || paper.tags?.length" class="flex flex-wrap items-center gap-1.5">
        <span
          v-if="paper.category"
          class="rounded-full bg-brand-50 px-2 py-0.5 text-[11px] font-medium text-brand-700 ring-1 ring-brand-100"
        >
          {{ paper.category }}
        </span>
        <span
          v-for="tag in paper.tags"
          :key="tag.id"
          class="rounded-full px-2 py-0.5 text-[11px] font-medium ring-1"
          :class="tagColorClass(tag.color)"
        >
          {{ tag.name }}
        </span>
      </div>
      <h3
        class="line-clamp-2 font-display text-[15px] font-semibold leading-6 text-ink transition group-hover:text-brand-800"
      >
        {{ paper.title }}
      </h3>
      <p class="text-xs text-ink-4">{{ metaText }}</p>
      <p class="line-clamp-2 text-xs leading-5 text-ink-3">{{ paper.summary || '暂无摘要' }}</p>
      <div class="mt-auto flex items-center gap-3 pt-1 text-[11px] text-ink-4">
        <span>浏览 {{ paper.view_count }}</span>
        <span>收藏 {{ paper.favorite_count }}</span>
      </div>
    </div>
  </RouterLink>
</template>
