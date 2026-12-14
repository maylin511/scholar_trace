<script setup lang="ts">
/**
 * Lightweight inline SVG icon set — no external dependency.
 * Usage: <AppIcon name="home" class="h-5 w-5" />
 * All icons use currentColor and stroke-width 1.8 for a clean tech look.
 */
import { computed } from 'vue'

const props = defineProps<{ name: string }>()

/** Each icon is one or more SVG path `d` strings, separated by ` | `. */
const icons: Record<string, string> = {
  // Navigation
  home: 'M3 9.5L12 3l9 6.5V20a1 1 0 0 1-1 1h-5v-7H9v7H4a1 1 0 0 1-1-1V9.5z',
  chat: 'M4 5h16a1 1 0 0 1 1 1v10a1 1 0 0 1-1 1H8l-4 3V6a1 1 0 0 1 0-1z | M7 9h10 | M7 12h6',
  papers: 'M6 2h8l4 4v16H6V2z | M14 2v4h4 | M9 12h6 | M9 16h6',
  spaces: 'M9 2v6 | M15 2v6 | M6 8h12v4a6 6 0 0 1-12 0V8z | M12 18v4',
  compare: 'M12 3v18 | M5 8l-2 2 2 2 | M19 8l2 2-2 2 | M3 10h7 | M16 10h5',
  notes: 'M5 3h14v18l-3-2-2 2-2-2-2 2-2-2-3 2V3z | M8 8h8 | M8 12h8',
  upload: 'M12 3v12 | M7 8l5-5 5 5 | M4 17v3a1 1 0 0 0 1 1h14a1 1 0 0 0 1-1v-3',
  favorites: 'M12 21l-8.5-8.5a5 5 0 0 1 7-7l1.5 1.5 1.5-1.5a5 5 0 0 1 7 7L12 21z',
  // Admin
  dashboard: 'M3 3h8v8H3V3z | M13 3h8v5h-8V3z | M13 11h8v10h-8V11z | M3 13h8v8H3v-8z',
  categories: 'M3 7h18 | M3 12h18 | M3 17h18 | M7 4v16 | M17 4v16',
  jobs: 'M12 2v3 | M12 19v3 | M5 5l2 2 | M17 17l2 2 | M2 12h3 | M19 12h3 | M5 19l2-2 | M17 7l2-2 | M12 8a4 4 0 1 0 0 8 4 4 0 0 0 0-8z',
  chatLogs: 'M4 5h16v10H8l-4 3V5z | M8 9h8 | M8 12h5',
  users: 'M9 11a4 4 0 1 0 0-8 4 4 0 0 0 0 8z | M2 20a7 7 0 0 1 14 0 | M16 4a4 4 0 0 1 0 8 | M22 20a7 7 0 0 0-5-6.7',
  settings: 'M4 7h16 | M4 17h16 | M14 4v6 | M8 14v6',
  index: 'M4 4h7v7H4V4z | M13 4h7v7h-7V4z | M4 13h7v7H4v-7z | M13 13h7v7h-7v-7z',
  profile: 'M12 12a5 5 0 1 0 0-10 5 5 0 0 0 0 10z | M3 21a9 9 0 0 1 18 0',
  search: 'M11 4a7 7 0 1 0 0 14 7 7 0 0 0 0-14z | M16 16l5 5',
  logout: 'M9 4H5a1 1 0 0 0-1 1v14a1 1 0 0 0 1 1h4 | M16 17l5-5-5-5 | M21 12H9',
  // Home quick actions
  myLibrary: 'M4 4h16v16H4V4z | M4 8h16 | M8 12h8 | M8 16h5',
  aiChat: 'M4 5h16v10H8l-4 3V5z | M8 9h2 | M12 9h2 | M16 9h0.5',
  comparePapers: 'M3 6h7v12H3V6z | M14 6h7v12h-7V6z | M6 10h1 | M6 13h1 | M17 10h1 | M17 13h1',
  myNotes: 'M5 3h14v18l-3-2-2 2-2-2-2 2-2-2-3 2V3z | M8 8h8 | M8 12h5',
  myFavorites: 'M12 19l-6-6a3.5 3.5 0 0 1 5-5l1 1 1-1a3.5 3.5 0 0 1 5 5l-6 6z',
  externalSearch: 'M11 4a7 7 0 1 0 0 14 7 7 0 0 0 0-14z | M16 16l5 5 | M8 11h6',
  // Eye toggle
  eye: 'M2 12s3.5-7 10-7 10 7 10 7-3.5 7-10 7-10-7-10-7z | M12 9a3 3 0 1 0 0 6 3 3 0 0 0 0-6z',
  eyeOff: 'M3 3l18 18 | M10.6 10.6a3 3 0 0 0 4.2 4.2 | M9.9 5.1A10.6 10.6 0 0 1 12 5c6.5 0 10 7 10 7a17.6 17.6 0 0 1-3.2 4.1 | M6.1 6.1A17.6 17.6 0 0 0 2 12s3.5 7 10 7a10.6 10.6 0 0 0 2.1-.2',
}

const pathList = computed(() => {
  const raw = icons[props.name]
  if (!raw) return []
  return raw.split(' | ')
})
</script>

<template>
  <svg
    viewBox="0 0 24 24"
    fill="none"
    stroke="currentColor"
    stroke-width="1.8"
    stroke-linecap="round"
    stroke-linejoin="round"
    class="inline-block shrink-0"
    :class="$attrs.class"
  >
    <path v-for="(d, i) in pathList" :key="i" :d="d" />
  </svg>
</template>
