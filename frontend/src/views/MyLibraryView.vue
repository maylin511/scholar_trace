<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref } from 'vue'
import { ElMessage, ElMessageBox, ElSelect, ElOption } from 'element-plus'

import {
  deleteUpload,
  fetchMyUploads,
  updatePaperMeta,
  uploadPaper,
  type MyUpload,
} from '@/api/uploads'
import { fetchCategories, createCategory } from '@/api/papers'
import {
  fetchTags,
  createTag,
  tagColorClass,
  setPaperTags,
  type UserTag,
} from '@/api/tags'
import { useAuthStore } from '@/stores/auth'
import type { CategoryInfo } from '@/types'

const auth = useAuthStore()
const items = ref<MyUpload[]>([])
const total = ref(0)
const page = ref(1)
const pageSize = 5
const loading = ref(false)
const uploading = ref(false)
const uploadPercent = ref(0)
const uploadIndex = ref(0)
const uploadTotal = ref(0)
const fileInput = ref<HTMLInputElement | null>(null)
let timer: number | undefined

/* ---- 分类 ---- */
const categories = ref<CategoryInfo[]>([])
const selectedCategoryId = ref<number | null>(null)

/* ---- 标签 ---- */
const tags = ref<UserTag[]>([])
const selectedTagIds = ref<number[]>([])

/* ---- 上传到课题空间（可选） ---- */
const spaces = ref<{ id: number; name: string }[]>([])
const selectedSpaceId = ref<number | null>(null)

/* ---- 分类编辑弹窗 ---- */
const catEditPaper = ref<MyUpload | null>(null)
const catEditSelected = ref<number | null>(null)
const catEditLoading = ref(false)

/* ---- 标签编辑弹窗 ---- */
const tagEditPaper = ref<MyUpload | null>(null)
const tagEditSelected = ref<number[]>([])
const tagEditLoading = ref(false)

const PROGRESS: Record<string, number> = {
  pending: 10,
  parsing: 45,
  indexing: 80,
  ready: 100,
  failed: 100,
}

const STATUS_LABELS: Record<string, string> = {
  pending: '排队中',
  parsing: '解析中',
  indexing: '索引中',
  ready: '就绪',
  failed: '解析失败',
}

const STATUS_CLASSES: Record<string, string> = {
  ready: 'bg-emerald-50 text-emerald-700',
  failed: 'bg-rose-50 text-rose-600',
  pending: 'bg-paper-2 text-ink-3',
  parsing: 'bg-amber-50 text-amber-700',
  indexing: 'bg-amber-50 text-amber-700',
}

const hasProcessing = computed(() =>
  items.value.some((item) => ['pending', 'parsing', 'indexing'].includes(item.chunk_status)),
)

const totalPages = computed(() => Math.max(1, Math.ceil(total.value / pageSize)))

const hints = [
  { label: '隐私隔离', desc: '个人文献库仅本人可检索查看' },
  { label: '自动解析', desc: '上传后自动 MinerU 解析 → 切片 → 向量入库（约 1-2 分钟）' },
  { label: '分类 + 标签', desc: '上传时选分类归档，加标签标记用途（组会、待读等）' },
]

async function loadCategories() {
  try {
    categories.value = await fetchCategories()
  } catch {
    categories.value = []
  }
}

async function loadTags() {
  try {
    tags.value = await fetchTags()
  } catch {
    tags.value = []
  }
}

async function load() {
  if (!auth.isLoggedIn) return
  loading.value = true
  try {
    const res = await fetchMyUploads(page.value, pageSize)
    items.value = res.items
    total.value = res.total
  } catch {
    ElMessage.error('加载失败，请确认后端已启动')
  } finally {
    loading.value = false
  }
}

function goPage(target: number) {
  if (target < 1 || target > totalPages.value) return
  page.value = target
  void load()
}

function pickFile() {
  fileInput.value?.click()
}

/** 分类下拉 allow-create：输入新分类名时自动创建并选中。 */
async function onCategorySelectChange(value: number | string) {
  if (typeof value === 'string') {
    const name = value.trim()
    if (!name) return
    try {
      const cat = await createCategory({ name })
      categories.value.push({ ...cat, paper_count: 0 })
      selectedCategoryId.value = cat.id
      ElMessage.success(`分类「${name}」已创建`)
    } catch {
      ElMessage.error('创建分类失败')
      selectedCategoryId.value = null
    }
  }
}

/** ElSelect allow-create 会在 selectedTagIds 中放入字符串值，这里自动创建真实标签并替换。 */
async function onTagSelectChange(values: (number | string)[]) {
  for (let i = 0; i < values.length; i++) {
    const v = values[i]
    if (typeof v === 'string') {
      const name = v.trim()
      if (!name) continue
      try {
        const tag = await createTag(name)
        tags.value.push(tag)
        values[i] = tag.id
        ElMessage.success(`标签「${name}」已创建`)
      } catch {
        ElMessage.error(`创建标签「${name}」失败`)
        values.splice(i, 1)
        i--
      }
    }
  }
  selectedTagIds.value = values as number[]
}

/** 分类编辑弹窗：allow-create 自动创建新分类。 */
async function onCatEditChange(value: number | string) {
  if (typeof value === 'string') {
    const name = value.trim()
    if (!name) return
    try {
      const cat = await createCategory({ name })
      categories.value.push({ ...cat, paper_count: 0 })
      catEditSelected.value = cat.id
      ElMessage.success(`分类「${name}」已创建`)
    } catch {
      ElMessage.error('创建分类失败')
      catEditSelected.value = null
    }
  }
}

/** 标签编辑弹窗：allow-create 自动创建新标签。 */
async function onTagEditChange(values: (number | string)[]) {
  for (let i = 0; i < values.length; i++) {
    const v = values[i]
    if (typeof v === 'string') {
      const name = v.trim()
      if (!name) continue
      try {
        const tag = await createTag(name)
        tags.value.push(tag)
        values[i] = tag.id
        ElMessage.success(`标签「${name}」已创建`)
      } catch {
        ElMessage.error(`创建标签「${name}」失败`)
        values.splice(i, 1)
        i--
      }
    }
  }
  tagEditSelected.value = values as number[]
}

async function onFileChange(event: Event) {
  const input = event.target as HTMLInputElement
  const files = Array.from(input.files ?? [])
  input.value = ''
  if (!files.length) return

  const valid = files.filter(
    (file) => file.name.toLowerCase().endsWith('.pdf') && file.size <= 50 * 1024 * 1024,
  )
  if (valid.length !== files.length) {
    ElMessage.warning(`已忽略 ${files.length - valid.length} 个非 PDF 或超过 50MB 的文件`)
  }
  if (!valid.length) return

  uploading.value = true
  uploadPercent.value = 0
  uploadTotal.value = valid.length
  uploadIndex.value = 0
  let ok = 0
  let fail = 0
  try {
    for (const file of valid) {
      uploadIndex.value += 1
      try {
        await uploadPaper(file, {
          categoryId: selectedCategoryId.value ?? undefined,
          tagIds: selectedTagIds.value.length ? selectedTagIds.value : undefined,
          spaceId: selectedSpaceId.value ?? undefined,
          onProgress: (percent) => {
            uploadPercent.value = percent
          },
        })
        ok += 1
      } catch {
        fail += 1
      }
    }
    const catHint = selectedCategoryId.value
      ? `，已归入「${categories.value.find((c) => c.id === selectedCategoryId.value)?.name ?? ''}」`
      : ''
    const tagHint = selectedTagIds.value.length ? `，已打 ${selectedTagIds.value.length} 个标签` : ''
    ElMessage.success(`上传完成：成功 ${ok} 篇${fail ? `，失败 ${fail} 篇` : ''}${catHint}${tagHint}`)
    page.value = 1
    await load()
    await loadCategories()
    await loadTags()
  } finally {
    uploading.value = false
    uploadPercent.value = 0
    uploadIndex.value = 0
    uploadTotal.value = 0
  }
}

async function rename(item: MyUpload) {
  try {
    const { value } = await ElMessageBox.prompt('输入新标题', '修改标题', {
      inputValue: item.title,
      inputValidator: (v) => (v && v.trim() ? true : '标题不能为空'),
    })
    await updatePaperMeta(item.id, { title: value.trim() })
    ElMessage.success('已修改')
    await load()
  } catch (error) {
    if (error !== 'cancel') ElMessage.error('修改失败')
  }
}

async function remove(item: MyUpload) {
  try {
    await ElMessageBox.confirm(`确定删除《${item.title}》？切片、向量与文件将一并清理。`, '删除文献', {
      type: 'warning',
    })
    await deleteUpload(item.id)
    ElMessage.success('已删除')
    await load()
    await loadCategories()
  } catch (error) {
    if (error !== 'cancel') ElMessage.error('删除失败')
  }
}

async function openCatEditor(item: MyUpload) {
  catEditPaper.value = item
  catEditLoading.value = false
  catEditSelected.value = item.category_id
}

async function savePaperCategory() {
  if (!catEditPaper.value) return
  catEditLoading.value = true
  try {
    await updatePaperMeta(catEditPaper.value.id, { category_id: catEditSelected.value })
    ElMessage.success('分类已更新')
    catEditPaper.value = null
    await load()
    await loadCategories()
  } catch {
    ElMessage.error('保存失败')
  } finally {
    catEditLoading.value = false
  }
}

async function openTagEditor(item: MyUpload) {
  tagEditPaper.value = item
  tagEditLoading.value = false
  tagEditSelected.value = item.tags.map((t) => t.id)
}

async function savePaperTags() {
  if (!tagEditPaper.value) return
  tagEditLoading.value = true
  try {
    await setPaperTags(tagEditPaper.value.id, tagEditSelected.value)
    ElMessage.success('标签已更新')
    tagEditPaper.value = null
    await load()
    await loadTags()
  } catch {
    ElMessage.error('保存失败')
  } finally {
    tagEditLoading.value = false
  }
}

onMounted(async () => {
  await auth.restore()
  await Promise.all([loadCategories(), loadTags(), load()])
  // 加载用户的空间列表
  try {
    const { fetchSpaces } = await import('@/api/space')
    spaces.value = (await fetchSpaces()).map((s) => ({ id: s.id, name: s.name }))
  } catch {
    /* ignore */
  }
  timer = window.setInterval(() => {
    if (hasProcessing.value) void load()
  }, 5000)
})

onUnmounted(() => {
  if (timer) window.clearInterval(timer)
})
</script>

<template>
  <div class="space-y-5">
    <div class="flex flex-wrap items-center justify-between gap-3">
      <div>
        <h1 class="text-lg font-semibold text-ink">上传/管理</h1>
        <p class="mt-0.5 text-xs text-ink-4">上传 PDF 文献，按分类归档，用标签标记用途。</p>
      </div>
      <RouterLink
        v-if="auth.isLoggedIn"
        to="/admin/categories"
        class="rounded-xl border border-line bg-card px-4 py-2 text-sm text-ink-2 hover:border-line-strong"
      >
        管理分类 / 标签
      </RouterLink>
    </div>

    <!-- 未登录 -->
    <div
      v-if="!auth.loading && !auth.isLoggedIn"
      class="flex flex-col items-center gap-3 rounded-2xl border border-dashed border-line-strong bg-card py-16 text-center"
    >
      <p class="text-sm text-ink-3">登录后即可上传并管理个人文献库</p>
      <RouterLink to="/login" class="rounded-lg bg-brand px-4 py-2 text-sm text-white">去登录</RouterLink>
    </div>

    <template v-else>
      <div class="grid gap-3 sm:grid-cols-3">
        <div v-for="hint in hints" :key="hint.label" class="rounded-2xl bg-card p-4 ring-1 ring-line">
          <p class="text-sm font-medium text-ink">{{ hint.label }}</p>
          <p class="mt-1 text-xs leading-5 text-ink-4">{{ hint.desc }}</p>
        </div>
      </div>

      <!-- 上传区域 -->
      <input
        ref="fileInput"
        type="file"
        accept="application/pdf,.pdf"
        multiple
        class="hidden"
        @change="onFileChange"
      />

      <section class="rounded-2xl border border-line bg-card p-5 shadow-card">
        <h2 class="font-display text-base font-semibold text-ink">上传文献</h2>
        <p class="mt-1 text-xs text-ink-4">先选择分类和标签（均可选），再上传 PDF</p>

        <!-- 分类 + 标签下拉选择 -->
        <div class="mt-4 grid gap-4 sm:grid-cols-2">
          <!-- 分类下拉 -->
          <div>
            <label class="text-xs font-medium text-ink-2">归类到分类（可选）</label>
            <ElSelect
              v-model="selectedCategoryId"
              placeholder="选择、搜索或输入新分类名"
              clearable
              filterable
              allow-create
              default-first-option
              :reserve-keyword="false"
              size="default"
              class="mt-1 w-full"
              @change="onCategorySelectChange"
            >
              <ElOption
                v-for="cat in categories"
                :key="cat.id"
                :label="`${cat.name}${cat.paper_count ? ` (${cat.paper_count})` : ''}`"
                :value="cat.id"
              />
            </ElSelect>
            <p class="mt-1 text-[11px] text-ink-4">
              直接输入名称可新建分类
            </p>
          </div>

          <!-- 标签下拉（多选 + 可新建） -->
          <div>
            <label class="text-xs font-medium text-ink-2">设置标签（可选，如组会文献、待读）</label>
            <ElSelect
              v-model="selectedTagIds"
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
                v-for="tag in tags"
                :key="tag.id"
                :label="tag.name"
                :value="tag.id"
              />
            </ElSelect>
          </div>
        </div>

        <!-- 上传到课题空间（可选） -->
        <div v-if="spaces.length" class="mt-4">
          <p class="mb-2 text-xs font-medium text-ink-2">共享到课题空间（可选）：</p>
          <ElSelect
            v-model="selectedSpaceId"
            placeholder="不共享，仅存入个人库"
            clearable
            size="small"
            style="width: 240px"
          >
            <ElOption
              v-for="sp in spaces"
              :key="sp.id"
              :label="sp.name"
              :value="sp.id"
            />
          </ElSelect>
        </div>

        <div
          class="mt-4 flex cursor-pointer flex-col items-center justify-center gap-2 rounded-2xl border-2 border-dashed border-line-strong bg-paper py-10 text-center transition hover:border-brand-300 hover:bg-brand-50/30"
          @click="pickFile"
        >
          <p class="text-sm font-medium text-ink-2">
            {{
              uploading
                ? `正在上传… ${uploadPercent}%${uploadTotal > 1 ? `（${uploadIndex}/${uploadTotal}）` : ''}`
                : '点击上传 PDF 文献（支持多选）'
            }}
          </p>
          <div v-if="uploading" class="h-1.5 w-56 overflow-hidden rounded-full bg-paper-2">
            <div
              class="h-1.5 rounded-full bg-brand-600 transition-all"
              :style="{ width: uploadPercent + '%' }"
            ></div>
          </div>
          <p class="text-xs text-ink-4">单篇 ≤ 50MB；仅支持 PDF；上传后自动解析并生成封面</p>
        </div>
      </section>

      <!-- 文献列表 -->
      <div class="overflow-hidden rounded-2xl bg-card ring-1 ring-line">
        <div class="flex items-center justify-between border-b border-line-soft px-4 py-3">
          <p class="text-sm font-medium text-ink-2">我的上传（共 {{ total }} 篇）</p>
          <button class="text-xs text-brand-700 hover:underline" @click="load">刷新</button>
        </div>

        <div v-if="loading && !items.length" class="py-12 text-center text-xs text-ink-4">加载中…</div>

        <div v-else-if="!items.length" class="py-12 text-center text-xs text-ink-4">
          还没有上传文献，点击上方区域上传第一篇 PDF
        </div>

        <div v-else class="divide-y divide-line-soft">
          <div v-for="item in items" :key="item.id" class="flex flex-wrap items-center gap-3 px-4 py-3">
            <div class="h-14 w-10 shrink-0 overflow-hidden rounded border border-line bg-paper-2">
              <img v-if="item.cover_url" :src="item.cover_url" alt="" class="h-full w-full object-cover object-top" />
            </div>

            <div class="min-w-0 flex-1">
              <p class="truncate text-sm font-medium text-ink">{{ item.title }}</p>
              <div class="mt-0.5 flex flex-wrap items-center gap-1.5">
                <span class="text-[11px] text-ink-4">
                  {{ new Date(item.created_at).toLocaleString() }}
                </span>
                <!-- 分类标签 -->
                <span
                  v-if="item.category_name"
                  class="rounded-full bg-brand-50 px-2 py-0.5 text-[10px] text-brand-800"
                >
                  {{ item.category_name }}
                </span>
                <span v-else class="rounded-full bg-paper-2 px-2 py-0.5 text-[10px] text-ink-4">未分类</span>
                <!-- 自定义标签 -->
                <span
                  v-for="tag in item.tags"
                  :key="tag.id"
                  class="rounded-full px-2 py-0.5 text-[10px]"
                  :class="tagColorClass(tag.color)"
                >
                  {{ tag.name }}
                </span>
              </div>
              <div v-if="item.chunk_status !== 'ready'" class="mt-1 flex items-center gap-2">
                <div class="h-1 w-32 overflow-hidden rounded-full bg-paper-2">
                  <div
                    class="h-1 rounded-full transition-all"
                    :class="item.chunk_status === 'failed' ? 'bg-rose-400' : 'bg-brand-600'"
                    :style="{ width: (PROGRESS[item.chunk_status] ?? 15) + '%' }"
                  ></div>
                </div>
                <span class="text-[10px] text-ink-4">
                  {{ STATUS_LABELS[item.chunk_status] ?? item.chunk_status }}
                </span>
              </div>
            </div>

            <span class="rounded-full px-2 py-0.5 text-[11px]" :class="STATUS_CLASSES[item.chunk_status] ?? 'bg-paper-2 text-ink-3'">
              {{ STATUS_LABELS[item.chunk_status] ?? item.chunk_status }}
            </span>

            <div class="flex shrink-0 gap-1.5">
              <RouterLink
                :to="`/papers/${item.id}`"
                class="rounded-md bg-card px-2 py-1 text-[11px] text-ink-2 ring-1 ring-line hover:bg-paper"
              >
                查看
              </RouterLink>
              <button
                class="rounded-md bg-card px-2 py-1 text-[11px] text-ink-2 ring-1 ring-line hover:bg-paper"
                @click="openCatEditor(item)"
              >
                分类
              </button>
              <button
                class="rounded-md bg-card px-2 py-1 text-[11px] text-ink-2 ring-1 ring-line hover:bg-paper"
                @click="openTagEditor(item)"
              >
                标签
              </button>
              <button
                class="rounded-md bg-card px-2 py-1 text-[11px] text-ink-2 ring-1 ring-line hover:bg-paper"
                @click="rename(item)"
              >
                改名
              </button>
              <button
                class="rounded-md bg-card px-2 py-1 text-[11px] text-rose-600 ring-1 ring-rose-100 hover:bg-rose-50"
                @click="remove(item)"
              >
                删除
              </button>
            </div>
          </div>
        </div>

        <!-- 分页 -->
        <div v-if="total > 0" class="flex items-center justify-center gap-3 border-t border-line-soft py-3 text-sm text-ink-3">
          <button
            class="rounded-lg border border-line bg-card px-3 py-1.5 disabled:opacity-40"
            :disabled="page <= 1"
            @click="goPage(page - 1)"
          >
            上一页
          </button>
          <span>第 {{ page }} / {{ totalPages }} 页</span>
          <button
            class="rounded-lg border border-line bg-card px-3 py-1.5 disabled:opacity-40"
            :disabled="page >= totalPages"
            @click="goPage(page + 1)"
          >
            下一页
          </button>
        </div>
      </div>

      <p v-if="hasProcessing" class="text-center text-[11px] text-ink-4">
        有文献处理中，页面每 5 秒自动刷新状态。若长时间停留在「排队中」，请确认解析 worker 正在运行：
        <code class="rounded bg-paper-2 px-1 py-0.5">.venv/bin/python -m app.worker.parse_worker</code>
      </p>
    </template>

    <!-- 分类编辑弹窗 -->
    <Teleport to="body">
      <div
        v-if="catEditPaper"
        class="fixed inset-0 z-50 flex items-center justify-center bg-black/30 px-4"
        @click.self="catEditPaper = null"
      >
        <div class="w-full max-w-md rounded-2xl border border-line bg-card p-6 shadow-lift">
          <h3 class="font-display text-base font-semibold text-ink">设置分类</h3>
          <p class="mt-1 truncate text-xs text-ink-4">{{ catEditPaper.title }}</p>

          <div v-if="catEditLoading" class="py-8 text-center text-xs text-ink-4">保存中…</div>
          <template v-else>
            <div class="mt-4">
              <ElSelect
                v-model="catEditSelected"
                placeholder="选择、搜索或输入新分类名"
                clearable
                filterable
                allow-create
                default-first-option
                :reserve-keyword="false"
                size="default"
                class="w-full"
                @change="onCatEditChange"
              >
                <ElOption
                  v-for="cat in categories"
                  :key="cat.id"
                  :label="`${cat.name}${cat.paper_count ? ` (${cat.paper_count})` : ''}`"
                  :value="cat.id"
                />
              </ElSelect>
              <p class="mt-2 text-[11px] text-ink-4">直接输入名称可新建分类</p>
            </div>

            <div class="mt-6 flex justify-end gap-2 border-t border-line-soft pt-4">
              <button
                class="rounded-xl border border-line bg-card px-4 py-2 text-sm text-ink-2 hover:bg-paper"
                @click="catEditPaper = null"
              >
                取消
              </button>
              <button
                class="rounded-xl bg-brand px-4 py-2 text-sm font-medium text-white hover:bg-brand-800"
                @click="savePaperCategory"
              >
                保存
              </button>
            </div>
          </template>
        </div>
      </div>
    </Teleport>

    <!-- 标签编辑弹窗 -->
    <Teleport to="body">
      <div
        v-if="tagEditPaper"
        class="fixed inset-0 z-50 flex items-center justify-center bg-black/30 px-4"
        @click.self="tagEditPaper = null"
      >
        <div class="w-full max-w-md rounded-2xl border border-line bg-card p-6 shadow-lift">
          <h3 class="font-display text-base font-semibold text-ink">设置标签</h3>
          <p class="mt-1 truncate text-xs text-ink-4">{{ tagEditPaper.title }}</p>

          <div v-if="tagEditLoading" class="py-8 text-center text-xs text-ink-4">保存中…</div>
          <template v-else>
            <div class="mt-4">
              <ElSelect
                v-model="tagEditSelected"
                placeholder="选择或输入新标签"
                multiple
                filterable
                allow-create
                default-first-option
                :reserve-keyword="false"
                size="default"
                class="w-full"
                @change="onTagEditChange"
              >
                <ElOption
                  v-for="tag in tags"
                  :key="tag.id"
                  :label="tag.name"
                  :value="tag.id"
                />
              </ElSelect>
              <p v-if="!tags.length" class="mt-2 text-xs text-ink-4">还没有标签，直接输入名称即可创建</p>
            </div>

            <div class="mt-6 flex justify-end gap-2 border-t border-line-soft pt-4">
              <button
                class="rounded-xl border border-line bg-card px-4 py-2 text-sm text-ink-2 hover:bg-paper"
                @click="tagEditPaper = null"
              >
                取消
              </button>
              <button
                class="rounded-xl bg-brand px-4 py-2 text-sm font-medium text-white hover:bg-brand-800"
                @click="savePaperTags"
              >
                保存
              </button>
            </div>
          </template>
        </div>
      </div>
    </Teleport>
  </div>
</template>
