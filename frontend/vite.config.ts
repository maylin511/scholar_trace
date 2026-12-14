import { fileURLToPath, URL } from 'node:url'

import vue from '@vitejs/plugin-vue'
import { defineConfig } from 'vite'

export default defineConfig({
  plugins: [vue()],
  resolve: {
    alias: {
      '@': fileURLToPath(new URL('./src', import.meta.url)),
    },
  },
  server: {
    port: 5173,
    proxy: {
      // 开发期把 /api 代理到 FastAPI
      '/api': {
        target: 'http://127.0.0.1:8000',
        changeOrigin: true,
      },
    },
  },
  build: {
    rollupOptions: {
      output: {
        manualChunks(id) {
          if (!id.includes('node_modules')) return undefined
          // 只拆出 Vue 核心包（精确匹配路径，避免 @vueuse 等依赖被误拆）
          const core = [
            '/node_modules/vue/',
            '/node_modules/@vue/',
            '/node_modules/vue-router/',
            '/node_modules/pinia/',
            '/node_modules/vue-demi/',
          ]
          if (core.some((segment) => id.includes(segment))) return 'vue-vendor'
          return undefined
        },
      },
    },
  },
})
