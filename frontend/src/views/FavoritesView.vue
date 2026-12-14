<script setup lang="ts">
import { onMounted, ref } from 'vue'

import { fetchFavorites } from '@/api/favorites'
import PaperCard from '@/components/PaperCard.vue'
import { useAuthStore } from '@/stores/auth'
import type { PaperCardData } from '@/types'

const auth = useAuthStore()
const items = ref<PaperCardData[]>([])
const loading = ref(false)

onMounted(async () => {
  await auth.restore()
  if (!auth.isLoggedIn) return
  loading.value = true
  try {
    items.value = await fetchFavorites()
  } catch {
    items.value = []
  } finally {
    loading.value = false
  }
})
</script>

<template>
  <div class="space-y-5">
    <div class="flex items-center justify-between">
      <h1 class="text-lg font-semibold text-ink">我的收藏</h1>
      <span class="text-xs text-ink-4">共 {{ items.length }} 篇</span>
    </div>

    <div
      v-if="!auth.loading && !auth.isLoggedIn"
      class="flex flex-col items-center gap-3 rounded-2xl border border-dashed border-line-strong bg-card py-16 text-center"
    >
      <p class="text-sm text-ink-3">登录后即可查看你的收藏</p>
      <RouterLink to="/login" class="rounded-lg bg-brand px-4 py-2 text-sm text-white">去登录</RouterLink>
    </div>

    <div v-else-if="loading" class="grid grid-cols-1 gap-5 sm:grid-cols-2 lg:grid-cols-3">
      <div v-for="i in 3" :key="i" class="h-72 animate-pulse rounded-2xl border border-line bg-card"></div>
    </div>

    <div v-else-if="items.length" class="grid grid-cols-1 gap-5 sm:grid-cols-2 lg:grid-cols-3">
      <PaperCard v-for="paper in items" :key="paper.id" :paper="paper" />
    </div>

    <div
      v-else
      class="flex flex-col items-center gap-2 rounded-2xl border border-dashed border-line-strong bg-card py-16 text-center"
    >
      <p class="text-sm font-medium text-ink-2">还没有收藏</p>
      <p class="text-xs text-ink-4">在文献详情页点「收藏」，之后就能在这里快速找到</p>
      <RouterLink to="/" class="mt-1 rounded-lg bg-brand px-4 py-2 text-sm text-white">去文献库逛逛</RouterLink>
    </div>
  </div>
</template>
