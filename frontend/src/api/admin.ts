import { api } from './client'

export interface AdminDashboard {
  papers: { total: number; online: number; ready: number; langs: Record<string, number> }
  users: { total: number; admins: number }
  chat: {
    sessions: number
    messages: number
    today: number
    intent_distribution: Record<string, number>
  }
  jobs: Record<string, number>
  top_papers: {
    id: number
    title: string
    view_count: number
    favorite_count: number
    hit_count: number
  }[]
}

export interface PageOut<T> {
  total: number
  page?: number
  size?: number
  items: T[]
}

export async function fetchDashboard(): Promise<AdminDashboard> {
  const { data } = await api.get('/admin/dashboard')
  return data
}

// ---------- 文献 ----------

export interface AdminPaper {
  id: number
  title: string
  venue: string | null
  year: number | null
  lang: string
  visibility: string
  status: string
  chunk_status: string
  owner_id: number | null
  view_count: number
  favorite_count: number
  category: string | null
}

export async function fetchAdminPapers(params: {
  keyword?: string
  status?: string
  page?: number
  size?: number
}): Promise<PageOut<AdminPaper>> {
  const { data } = await api.get('/admin/papers', { params })
  return data
}

export async function updatePaper(id: number, payload: Record<string, unknown>): Promise<void> {
  await api.patch(`/admin/papers/${id}`, payload)
}

export async function uploadAdminPaper(
  file: File,
  options: { title?: string; categoryId?: number | null },
): Promise<{ id: number; title: string }> {
  const form = new FormData()
  form.append('file', file)
  if (options.title) form.append('title', options.title)
  if (options.categoryId) form.append('category_id', String(options.categoryId))
  const { data } = await api.post('/admin/papers/upload', form, { timeout: 300_000 })
  return data
}

export async function reparsePaper(id: number): Promise<void> {
  await api.post(`/admin/papers/${id}/reparse`)
}

export async function regenerateSummary(id: number): Promise<void> {
  await api.post(`/admin/papers/${id}/regenerate-summary`)
}

export async function offlinePaper(id: number): Promise<void> {
  await api.delete(`/admin/papers/${id}`)
}

// ---------- 分类 ----------

export interface AdminCategory {
  id: number
  name: string
  slug: string
  sort: number
  papers: number
}

export async function fetchAdminCategories(): Promise<AdminCategory[]> {
  const { data } = await api.get('/admin/categories')
  return data
}

export async function createCategory(payload: {
  name: string
  slug: string
  sort: number
}): Promise<void> {
  await api.post('/admin/categories', payload)
}

export async function updateCategory(
  id: number,
  payload: Record<string, unknown>,
): Promise<void> {
  await api.patch(`/admin/categories/${id}`, payload)
}

export async function deleteCategory(id: number): Promise<void> {
  await api.delete(`/admin/categories/${id}`)
}

// ---------- 解析任务 ----------

export async function fetchJobs(params: {
  status?: string
  page?: number
  size?: number
}): Promise<PageOut<Record<string, any>>> {
  const { data } = await api.get('/admin/jobs', { params })
  return data
}

export async function retryJob(id: number): Promise<void> {
  await api.post(`/admin/jobs/${id}/retry`)
}

// ---------- 用户 ----------

export async function fetchUsers(params: {
  keyword?: string
  page?: number
  size?: number
}): Promise<PageOut<Record<string, any>>> {
  const { data } = await api.get('/admin/users', { params })
  return data
}

export async function setUserStatus(id: number, status: number): Promise<void> {
  await api.patch(`/admin/users/${id}/status`, { status })
}

export async function resetUserPassword(id: number, password: string): Promise<void> {
  await api.post(`/admin/users/${id}/reset-password`, { password })
}

// ---------- 问答日志 ----------

export async function fetchChatLogs(params: {
  page?: number
  size?: number
}): Promise<PageOut<Record<string, any>>> {
  const { data } = await api.get('/admin/chat-logs', { params })
  return data
}

export async function fetchChatMessages(sessionId: number): Promise<Record<string, any>[]> {
  const { data } = await api.get(`/admin/chat-logs/${sessionId}`)
  return data.items
}

// ---------- 索引 / 设置 ----------

export interface IndexOverview {
  mysql_chunks: number
  papers_ready: number
  es_chunks: number
  es_papers: number
  milvus_chunk_vectors: number
  milvus_summary_vectors: number
  sample_chunks: {
    id: number
    paper_id: number
    content: string
    page_from: number
    page_to: number
    section_title: string | null
    paper_title: string
  }[]
}

export async function fetchIndexOverview(): Promise<IndexOverview> {
  const { data } = await api.get<IndexOverview>('/admin/index/overview')
  return data
}

export async function rebuildEsIndex(): Promise<{ chunks: number; papers: number }> {
  const { data } = await api.post('/admin/index/rebuild-es')
  return data
}

export async function rebuildMilvusIndex(): Promise<{ papers: number; summaries: number }> {
  const { data } = await api.post('/admin/index/rebuild-milvus', null, {
    timeout: 600_000,
  })
  return data
}

export async function markBadcase(messageId: number, badcase: boolean): Promise<void> {
  await api.post(`/admin/chat-logs/messages/${messageId}/badcase`, { badcase })
}

export async function fetchAdminSettings(): Promise<Record<string, unknown>> {
  const { data } = await api.get<{ items: Record<string, unknown> }>('/admin/settings')
  return data.items
}

export async function updateAdminSettings(items: Record<string, unknown>): Promise<void> {
  await api.put('/admin/settings', { items })
}

// ---------- 系统配置（API Key / IP 已脱敏，可编辑回写 .env） ----------

export interface ConfigItem {
  label: string
  value: string
  env_key: string
  secret: boolean
}

export interface ConfigGroup {
  name: string
  items: ConfigItem[]
}

export interface ServiceConfig {
  models: ConfigGroup[]
  storage: ConfigGroup[]
}

export async function fetchServiceConfig(): Promise<ServiceConfig> {
  const { data } = await api.get<ServiceConfig>('/admin/config')
  return data
}

export async function updateServiceConfig(updates: Record<string, string>): Promise<{ ok: boolean; updated: string[] }> {
  const { data } = await api.put('/admin/config', { updates })
  return data
}
