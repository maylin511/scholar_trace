<script setup lang="ts">
import { onMounted, reactive, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'

import AppIcon from '@/components/AppIcon.vue'
import {
  fetchAdminSettings,
  updateAdminSettings,
  fetchServiceConfig,
  updateServiceConfig,
  type ConfigGroup,
} from '@/api/admin'

const loading = ref(false)
const saving = ref(false)
const configLoading = ref(false)
const configSaving = ref(false)

const form = reactive({
  retrieval_top_k: 30,
  rrf_k: 60,
  rerank_top_n: 20,
  rerank_keep: 5,
})

const FIELDS = [
  { key: 'retrieval_top_k' as const, label: '检索召回数 TopK', min: 5, max: 100, tip: 'ES / Milvus 单路召回条数' },
  { key: 'rrf_k' as const, label: 'RRF 融合参数 k', min: 10, max: 200, tip: '默认 60，越大越平滑' },
  { key: 'rerank_top_n' as const, label: '参与重排的候选数', min: 5, max: 50, tip: '送入 bge-reranker 的候选条数' },
  { key: 'rerank_keep' as const, label: '最终保留出处数', min: 1, max: 10, tip: '返回给出处卡片的目标条数' },
]

const modelGroups = ref<ConfigGroup[]>([])
const storageGroups = ref<ConfigGroup[]>([])

/** 敏感字段默认隐藏（固定 8 个圆点），点击眼睛后显示脱敏值。 */
const revealedKeys = ref(new Set<string>())
/** 正在编辑的字段集合。 */
const editingKeys = ref(new Set<string>())
/** 编辑中的新值：env_key -> 新值。 */
const editValues = reactive<Record<string, string>>({})

function toggleReveal(groupName: string, envKey: string) {
  const key = `${groupName}::${envKey}`
  if (revealedKeys.value.has(key)) {
    revealedKeys.value.delete(key)
  } else {
    revealedKeys.value.add(key)
  }
  revealedKeys.value = new Set(revealedKeys.value)
}

function isRevealed(groupName: string, envKey: string): boolean {
  return revealedKeys.value.has(`${groupName}::${envKey}`)
}

/** 不可见时显示固定 8 个圆点，不暴漏真实长度。 */
const DOTS = '••••••••'

function startEdit(envKey: string, currentValue: string) {
  editingKeys.value.add(envKey)
  editingKeys.value = new Set(editingKeys.value)
  editValues[envKey] = ''
}

function cancelEdit(envKey: string) {
  editingKeys.value.delete(envKey)
  editingKeys.value = new Set(editingKeys.value)
  delete editValues[envKey]
}

function isEditing(envKey: string): boolean {
  return editingKeys.value.has(envKey)
}

/** 收集所有正在编辑的字段，批量保存。 */
async function saveConfig() {
  const updates: Record<string, string> = {}
  for (const envKey of editingKeys.value) {
    const val = editValues[envKey]
    if (val !== undefined && val !== '') {
      updates[envKey] = val
    }
  }
  if (Object.keys(updates).length === 0) {
    ElMessage.warning('没有可保存的更改')
    return
  }

  try {
    await ElMessageBox.confirm(
      `即将修改 ${Object.keys(updates).length} 项配置并写入 .env 文件，确认继续？`,
      '确认修改配置',
      { type: 'warning', confirmButtonText: '确认修改', cancelButtonText: '取消' },
    )
  } catch {
    return
  }

  configSaving.value = true
  try {
    await updateServiceConfig(updates)
    ElMessage.success('配置已写入 .env 并热重载')
    for (const key of Object.keys(updates)) {
      editingKeys.value.delete(key)
      delete editValues[key]
    }
    editingKeys.value = new Set(editingKeys.value)
    await loadConfig()
  } catch {
    ElMessage.error('保存配置失败')
  } finally {
    configSaving.value = false
  }
}

async function loadConfig() {
  configLoading.value = true
  try {
    const cfg = await fetchServiceConfig()
    modelGroups.value = cfg.models ?? []
    storageGroups.value = cfg.storage ?? []
  } catch {
    ElMessage.error('加载系统配置失败')
  } finally {
    configLoading.value = false
  }
}

onMounted(async () => {
  loading.value = true
  try {
    const items = await fetchAdminSettings()
    for (const field of FIELDS) {
      if (items[field.key] !== undefined) {
        form[field.key] = Number(items[field.key]) || form[field.key]
      }
    }
  } catch {
    ElMessage.error('加载设置失败')
  } finally {
    loading.value = false
  }

  await loadConfig()
})

async function save() {
  saving.value = true
  try {
    await updateAdminSettings({ ...form })
    ElMessage.success('已保存，检索参数将在 30 秒内生效')
  } catch {
    ElMessage.error('保存失败')
  } finally {
    saving.value = false
  }
}
</script>

<template>
  <div class="space-y-8">
    <!-- 页面标题 -->
    <div class="flex items-center justify-between">
      <div>
        <h1 class="text-lg font-semibold text-ink">系统设置</h1>
        <p class="mt-0.5 text-xs text-ink-4">模型配置 · 存储服务 · 检索参数调优</p>
      </div>
      <span class="text-xs text-ink-4">修改后写入 .env 并热重载，无需重启服务</span>
    </div>

    <!-- ==================== 模型配置 ==================== -->
    <section v-loading="configLoading" class="overflow-hidden rounded-xl shadow-lg ring-1 ring-black/5">
      <!-- 深色实心标题栏 -->
      <div class="flex items-center justify-between bg-[#1e293b] px-6 py-4">
        <div class="flex items-baseline gap-3">
          <h2 class="text-base font-bold text-white">模型配置</h2>
          <span class="text-[11px] text-slate-400">LLM · Embedding · Rerank · MinerU</span>
        </div>
        <span class="rounded-full bg-amber-500/15 px-2.5 py-0.5 text-[11px] font-medium text-amber-400 ring-1 ring-amber-500/30">
          🔒 敏感字段已脱敏
        </span>
      </div>

      <!-- 白色内容区 -->
      <div class="grid gap-4 bg-white p-6 lg:grid-cols-2">
        <div
          v-for="group in modelGroups"
          :key="group.name"
          class="overflow-hidden rounded-lg border border-slate-200"
        >
          <!-- 子模块标题 -->
          <div class="border-b border-slate-200 bg-slate-50 px-4 py-2.5">
            <span class="text-sm font-semibold text-slate-700">{{ group.name }}</span>
          </div>
          <!-- 配置项 -->
          <div class="divide-y divide-slate-100">
            <div
              v-for="item in group.items"
              :key="item.env_key"
              class="flex items-center justify-between gap-3 px-4 py-2.5"
            >
              <span class="shrink-0 text-xs text-slate-500">{{ item.label }}</span>
              <div class="flex min-w-0 flex-1 items-center justify-end gap-1.5">
                <!-- 编辑模式 -->
                <template v-if="isEditing(item.env_key)">
                  <input
                    v-model="editValues[item.env_key]"
                    :type="item.secret ? 'password' : 'text'"
                    :placeholder="item.secret ? '输入新值' : item.value"
                    class="w-40 rounded border border-blue-300 bg-white px-2 py-1 text-right font-mono text-xs text-slate-700 outline-none focus:border-blue-500 focus:ring-1 focus:ring-blue-200"
                  />
                  <button
                    class="shrink-0 rounded px-1.5 py-0.5 text-[11px] text-slate-400 hover:bg-slate-100 hover:text-slate-600"
                    @click="cancelEdit(item.env_key)"
                  >
                    取消
                  </button>
                </template>
                <!-- 展示模式 -->
                <template v-else>
                  <span
                    class="truncate text-right font-mono text-xs"
                    :class="item.secret ? 'text-amber-600' : 'text-slate-700'"
                    :title="item.value"
                  >
                    {{ item.secret && !isRevealed(group.name, item.env_key) ? DOTS : item.value }}
                  </span>
                  <button
                    v-if="item.secret"
                    class="shrink-0 text-slate-400 transition hover:text-blue-600"
                    :title="isRevealed(group.name, item.env_key) ? '隐藏' : '显示'"
                    @click="toggleReveal(group.name, item.env_key)"
                  >
                    <AppIcon :name="isRevealed(group.name, item.env_key) ? 'eyeOff' : 'eye'" class="h-3.5 w-3.5" />
                  </button>
                  <button
                    v-if="item.env_key"
                    class="shrink-0 text-slate-400 transition hover:text-blue-600"
                    title="编辑"
                    @click="startEdit(item.env_key, item.value)"
                  >
                    <AppIcon name="settings" class="h-3.5 w-3.5" />
                  </button>
                </template>
              </div>
            </div>
          </div>
        </div>
      </div>
    </section>

    <!-- ==================== 存储服务 ==================== -->
    <section class="overflow-hidden rounded-xl shadow-lg ring-1 ring-black/5">
      <!-- 深色实心标题栏 -->
      <div class="flex items-center justify-between bg-[#1e293b] px-6 py-4">
        <div class="flex items-baseline gap-3">
          <h2 class="text-base font-bold text-white">存储服务</h2>
          <span class="text-[11px] text-slate-400">MySQL · Milvus · Elasticsearch · MongoDB · MinIO</span>
        </div>
        <span class="text-[11px] text-slate-400">数据库与对象存储连接信息</span>
      </div>

      <!-- 白色内容区 -->
      <div class="grid gap-4 bg-white p-6 lg:grid-cols-2">
        <div
          v-for="group in storageGroups"
          :key="group.name"
          class="overflow-hidden rounded-lg border border-slate-200"
        >
          <div class="border-b border-slate-200 bg-slate-50 px-4 py-2.5">
            <span class="text-sm font-semibold text-slate-700">{{ group.name }}</span>
          </div>
          <div class="divide-y divide-slate-100">
            <div
              v-for="item in group.items"
              :key="item.env_key"
              class="flex items-center justify-between gap-3 px-4 py-2.5"
            >
              <span class="shrink-0 text-xs text-slate-500">{{ item.label }}</span>
              <div class="flex min-w-0 flex-1 items-center justify-end gap-1.5">
                <template v-if="isEditing(item.env_key)">
                  <input
                    v-model="editValues[item.env_key]"
                    :type="item.secret ? 'password' : 'text'"
                    :placeholder="item.secret ? '输入新值' : item.value"
                    class="w-40 rounded border border-blue-300 bg-white px-2 py-1 text-right font-mono text-xs text-slate-700 outline-none focus:border-blue-500 focus:ring-1 focus:ring-blue-200"
                  />
                  <button
                    class="shrink-0 rounded px-1.5 py-0.5 text-[11px] text-slate-400 hover:bg-slate-100 hover:text-slate-600"
                    @click="cancelEdit(item.env_key)"
                  >
                    取消
                  </button>
                </template>
                <template v-else>
                  <span
                    class="truncate text-right font-mono text-xs"
                    :class="item.secret ? 'text-amber-600' : 'text-slate-700'"
                    :title="item.value"
                  >
                    {{ item.secret && !isRevealed(group.name, item.env_key) ? DOTS : item.value }}
                  </span>
                  <button
                    v-if="item.secret"
                    class="shrink-0 text-slate-400 transition hover:text-blue-600"
                    :title="isRevealed(group.name, item.env_key) ? '隐藏' : '显示'"
                    @click="toggleReveal(group.name, item.env_key)"
                  >
                    <AppIcon :name="isRevealed(group.name, item.env_key) ? 'eyeOff' : 'eye'" class="h-3.5 w-3.5" />
                  </button>
                  <button
                    v-if="item.env_key"
                    class="shrink-0 text-slate-400 transition hover:text-blue-600"
                    title="编辑"
                    @click="startEdit(item.env_key, item.value)"
                  >
                    <AppIcon name="settings" class="h-3.5 w-3.5" />
                  </button>
                </template>
              </div>
            </div>
          </div>
        </div>
      </div>
    </section>

    <!-- 保存配置按钮（编辑中时显示） -->
    <div v-if="editingKeys.size > 0" class="flex items-center gap-3 rounded-lg border border-blue-200 bg-blue-50 px-5 py-3">
      <span class="text-sm font-medium text-blue-800">{{ editingKeys.size }} 项配置待保存</span>
      <div class="ml-auto flex gap-2">
        <el-button size="small" @click="() => { editingKeys.clear(); editingKeys = new Set() }">全部取消</el-button>
        <el-button size="small" type="primary" :loading="configSaving" @click="saveConfig">保存到 .env</el-button>
      </div>
    </div>

    <!-- ==================== 检索参数调优 ==================== -->
    <section class="overflow-hidden rounded-xl shadow-lg ring-1 ring-black/5">
      <!-- 深色实心标题栏 -->
      <div class="flex items-center justify-between bg-[#1e293b] px-6 py-4">
        <div class="flex items-baseline gap-3">
          <h2 class="text-base font-bold text-white">检索参数调优</h2>
          <span class="text-[11px] text-slate-400">混合检索召回与精排参数</span>
        </div>
        <span class="text-[11px] text-slate-400">保存后 30 秒内生效（无需重启）</span>
      </div>

      <!-- 白色内容区 -->
      <div v-loading="loading" class="bg-white p-6">
        <div class="grid gap-5 sm:grid-cols-2">
          <div v-for="field in FIELDS" :key="field.key" class="space-y-1.5">
            <div class="flex items-baseline justify-between">
              <p class="text-sm font-medium text-slate-700">{{ field.label }}</p>
              <span class="text-[10px] text-slate-400">{{ field.min }} ~ {{ field.max }}</span>
            </div>
            <el-input-number
              v-model="form[field.key]"
              :min="field.min"
              :max="field.max"
              controls-position="right"
              class="w-full"
            />
            <p class="text-[11px] text-slate-400">{{ field.tip }}</p>
          </div>
        </div>

        <div class="mt-6 flex items-center gap-3 border-t border-slate-100 pt-4">
          <el-button type="primary" :loading="saving" @click="save">保存设置</el-button>
          <span class="text-[11px] text-slate-400">
            提示：这些参数会直接影响混合检索的召回与精排效果，调整后建议观察问答质量。
          </span>
        </div>
      </div>
    </section>
  </div>
</template>
