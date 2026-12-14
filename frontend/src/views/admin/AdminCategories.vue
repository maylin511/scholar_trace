<script setup lang="ts">
import { onMounted, reactive, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'

import {
  createCategory,
  deleteCategory,
  fetchCategories,
  updateCategory,
} from '@/api/papers'
import {
  fetchTags,
  createTag,
  updateTag,
  deleteTag,
  tagColorClass,
  TAG_COLOR_OPTIONS,
  type UserTag,
} from '@/api/tags'
import type { CategoryInfo } from '@/types'
import { useAuthStore } from '@/stores/auth'

const auth = useAuthStore()

/* ---- 分类 ---- */
const items = ref<CategoryInfo[]>([])
const loading = ref(false)
const dialogVisible = ref(false)
const editingId = ref<number | null>(null)
const form = reactive({ name: '', sort: 0 })

/* ---- 标签 ---- */
const tags = ref<UserTag[]>([])
const tagLoading = ref(false)
const tagDialogVisible = ref(false)
const tagEditingId = ref<number | null>(null)
const tagForm = reactive({ name: '', color: 'brand', sort: 0 })

async function load() {
  loading.value = true
  try {
    items.value = await fetchCategories()
  } catch {
    ElMessage.error('加载失败')
  } finally {
    loading.value = false
  }
}

async function loadTags() {
  tagLoading.value = true
  try {
    tags.value = await fetchTags()
  } catch {
    tags.value = []
  } finally {
    tagLoading.value = false
  }
}

function openCreate() {
  editingId.value = null
  form.name = ''
  form.sort = (items.value.length + 1) * 10
  dialogVisible.value = true
}

function openEdit(row: CategoryInfo) {
  editingId.value = row.id
  form.name = row.name
  form.sort = 0
  dialogVisible.value = true
}

async function save() {
  if (!form.name.trim()) {
    ElMessage.warning('请填写分类名称')
    return
  }
  try {
    if (editingId.value) {
      await updateCategory(editingId.value, { name: form.name.trim(), sort: form.sort })
    } else {
      await createCategory({ name: form.name.trim(), sort: form.sort })
    }
    ElMessage.success('已保存')
    dialogVisible.value = false
    await load()
  } catch (e: any) {
    ElMessage.error(e?.response?.data?.detail || '保存失败')
  }
}

async function remove(row: CategoryInfo) {
  try {
    await ElMessageBox.confirm(
      `确定删除分类「${row.name}」？该分类下的文献将变为未分类。`,
      '删除分类',
      { type: 'warning' },
    )
    await deleteCategory(row.id)
    ElMessage.success('已删除')
    await load()
  } catch (err: any) {
    if (err !== 'cancel' && err?.message !== 'cancel') {
      ElMessage.error(err?.response?.data?.detail || '删除失败')
    }
  }
}

/* ---- 标签操作 ---- */
function openTagCreate() {
  tagEditingId.value = null
  tagForm.name = ''
  tagForm.color = 'brand'
  tagForm.sort = (tags.value.length + 1) * 10
  tagDialogVisible.value = true
}

function openTagEdit(row: UserTag) {
  tagEditingId.value = row.id
  tagForm.name = row.name
  tagForm.color = row.color
  tagForm.sort = row.sort
  tagDialogVisible.value = true
}

async function saveTag() {
  if (!tagForm.name.trim()) {
    ElMessage.warning('请填写标签名称')
    return
  }
  try {
    if (tagEditingId.value) {
      await updateTag(tagEditingId.value, {
        name: tagForm.name.trim(),
        color: tagForm.color,
        sort: tagForm.sort,
      })
    } else {
      await createTag(tagForm.name.trim(), tagForm.color)
    }
    ElMessage.success('已保存')
    tagDialogVisible.value = false
    await loadTags()
  } catch (e: any) {
    ElMessage.error(e?.response?.data?.detail || '保存失败')
  }
}

async function removeTag(row: UserTag) {
  try {
    await ElMessageBox.confirm(
      `确定删除标签「${row.name}」？`,
      '删除标签',
      { type: 'warning' },
    )
    await deleteTag(row.id)
    ElMessage.success('已删除')
    await loadTags()
  } catch (err: any) {
    if (err !== 'cancel' && err?.message !== 'cancel') {
      ElMessage.error(err?.response?.data?.detail || '删除失败')
    }
  }
}

onMounted(async () => {
  await auth.restore()
  await Promise.all([load(), loadTags()])
})
</script>

<template>
  <div class="space-y-6">
    <!-- 分类管理 -->
    <div class="space-y-4">
      <div class="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 class="text-lg font-semibold text-ink">分类管理</h1>
          <p class="mt-0.5 text-xs text-ink-4">管理你的个人文献分类，上传文献时可选择分类归档</p>
        </div>
        <button
          class="rounded-lg bg-brand px-4 py-2 text-sm font-medium text-white hover:bg-brand-dark"
          @click="openCreate"
        >
          + 新增分类
        </button>
      </div>

      <el-table :data="items" v-loading="loading" size="small" stripe class="rounded-2xl">
        <el-table-column type="index" label="#" width="56" />
        <el-table-column prop="name" label="分类名称" min-width="160" />
        <el-table-column prop="slug" label="标识" min-width="120" show-overflow-tooltip />
        <el-table-column prop="paper_count" label="文献数" width="80" />
        <el-table-column label="操作" width="140" fixed="right">
          <template #default="{ row }">
            <button class="text-xs text-brand-700 hover:underline mr-3" @click="openEdit(row)">编辑</button>
            <button class="text-xs text-rose-600 hover:underline" @click="remove(row)">删除</button>
          </template>
        </el-table-column>
      </el-table>

      <el-dialog v-model="dialogVisible" :title="editingId ? '编辑分类' : '新增分类'" width="400px" :close-on-click-modal="false">
        <el-form label-width="70px" label-position="left">
          <el-form-item label="名称">
            <el-input v-model="form.name" placeholder="如：RAG、大模型、专利分析" maxlength="30" />
          </el-form-item>
          <el-form-item label="排序">
            <el-input-number v-model="form.sort" :min="0" controls-position="right" />
          </el-form-item>
        </el-form>
        <template #footer>
          <el-button @click="dialogVisible = false">取消</el-button>
          <el-button type="primary" @click="save">保存</el-button>
        </template>
      </el-dialog>
    </div>

    <!-- 分隔线 -->
    <hr class="border-line-soft" />

    <!-- 标签管理 -->
    <div class="space-y-4">
      <div class="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 class="text-lg font-semibold text-ink">标签管理</h2>
          <p class="mt-0.5 text-xs text-ink-4">自定义标签用于标记文献用途，如「组会文献」「待读」「方向综述」</p>
        </div>
        <button
          class="rounded-lg bg-accent px-4 py-2 text-sm font-medium text-white hover:bg-accent-800"
          @click="openTagCreate"
        >
          + 新增标签
        </button>
      </div>

      <el-table :data="tags" v-loading="tagLoading" size="small" stripe class="rounded-2xl">
        <el-table-column type="index" label="#" width="56" />
        <el-table-column label="标签" min-width="160">
          <template #default="{ row }">
            <span class="rounded-full px-2.5 py-0.5 text-xs font-medium" :class="tagColorClass(row.color)">
              {{ row.name }}
            </span>
          </template>
        </el-table-column>
        <el-table-column prop="color" label="颜色" width="100" />
        <el-table-column prop="paper_count" label="文献数" width="80" />
        <el-table-column label="操作" width="140" fixed="right">
          <template #default="{ row }">
            <button class="text-xs text-brand-700 hover:underline mr-3" @click="openTagEdit(row)">编辑</button>
            <button class="text-xs text-rose-600 hover:underline" @click="removeTag(row)">删除</button>
          </template>
        </el-table-column>
      </el-table>

      <el-dialog v-model="tagDialogVisible" :title="tagEditingId ? '编辑标签' : '新增标签'" width="400px" :close-on-click-modal="false">
        <el-form label-width="70px" label-position="left">
          <el-form-item label="名称">
            <el-input v-model="tagForm.name" placeholder="如：组会文献、待读、方向综述" maxlength="20" />
          </el-form-item>
          <el-form-item label="颜色">
            <div class="flex flex-wrap gap-2">
              <button
                v-for="opt in TAG_COLOR_OPTIONS"
                :key="opt.key"
                class="rounded-full px-3 py-1 text-xs transition ring-2"
                :class="[
                  tagColorClass(opt.key),
                  tagForm.color === opt.key ? 'ring-brand-400' : 'ring-transparent'
                ]"
                @click="tagForm.color = opt.key"
              >
                {{ opt.label }}
              </button>
            </div>
          </el-form-item>
          <el-form-item label="排序">
            <el-input-number v-model="tagForm.sort" :min="0" controls-position="right" />
          </el-form-item>
        </el-form>
        <template #footer>
          <el-button @click="tagDialogVisible = false">取消</el-button>
          <el-button type="primary" @click="saveTag">保存</el-button>
        </template>
      </el-dialog>
    </div>
  </div>
</template>
