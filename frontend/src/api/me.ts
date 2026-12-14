import { api } from './client'

export interface MyDashboard {
  papers: {
    total: number
    own: number
    shared: number
    ready: number
    parsing: number
    failed: number
    langs: Record<string, number>
  }
  spaces: { count: number }
  notes: { total: number; shared: number }
  chat: {
    sessions: number
    messages: number
    today: number
    intent_distribution: Record<string, number>
  }
  jobs: Record<string, number>
  recent_papers: {
    id: number
    title: string
    chunk_status: string
    created_at: string | null
  }[]
  recent_notes: {
    id: number
    title: string
    updated_at: string | null
  }[]
}

export interface MyPaper {
  id: number
  title: string
  venue: string | null
  year: number | null
  lang: string
  visibility: string
  status: string
  chunk_status: string
  owner_id: number | null
  owner_name: string | null
  space_id: number | null
  view_count: number
  favorite_count: number
  doi: string | null
  keywords: any
  category: string | null
}

export interface MyJob {
  id: number
  paper_id: number
  paper_title: string | null
  status: string
  attempts: number
  error: string | null
  started_at: string | null
  finished_at: string | null
  created_at: string
}

export interface MyChatLog {
  id: number
  title: string | null
  scope: string
  space_id: number | null
  created_at: string
  msg_count: number
  last_message: string | null
}

export interface PageOut<T> {
  total: number
  page?: number
  size?: number
  items: T[]
}

export async function fetchMyDashboard(): Promise<MyDashboard> {
  const { data } = await api.get<MyDashboard>('/me/dashboard')
  return data
}

export async function fetchMyPapers(params: {
  keyword?: string
  chunk_status?: string
  page?: number
  size?: number
}): Promise<PageOut<MyPaper>> {
  const { data } = await api.get<PageOut<MyPaper>>('/me/papers', { params })
  return data
}

export async function fetchMyJobs(params: {
  status?: string
  page?: number
  size?: number
}): Promise<PageOut<MyJob>> {
  const { data } = await api.get<PageOut<MyJob>>('/me/jobs', { params })
  return data
}

export async function fetchMyChatLogs(params: {
  page?: number
  size?: number
}): Promise<PageOut<MyChatLog>> {
  const { data } = await api.get<PageOut<MyChatLog>>('/me/chat-logs', { params })
  return data
}

export async function fetchMyChatMessages(sessionId: number): Promise<Record<string, any>[]> {
  const { data } = await api.get<{ items: Record<string, any>[] }>(`/me/chat-logs/${sessionId}`)
  return data.items
}

export async function reparseMyPaper(id: number): Promise<void> {
  await api.post(`/me/papers/${id}/reparse`)
}

export async function regenerateMySummary(id: number): Promise<void> {
  await api.post(`/me/papers/${id}/regenerate-summary`)
}

export function exportMyChatLogsUrl(): string {
  return '/api/me/chat-logs/export'
}
