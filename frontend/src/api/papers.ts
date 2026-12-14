import { api } from './client'
import type { CategoryInfo, PageResult, PaperCardData, PaperDetailData } from '@/types'

export interface PaperQuery {
  category?: string
  keyword?: string
  lang?: string
  year_from?: number
  year_to?: number
  sort?: 'latest' | 'favorites'
  scope?: 'mine' | 'space'
  space_id?: number
  tag_id?: number
  chunk_status?: string
  read_status?: 'unread' | 'reading' | 'read'
  page?: number
  size?: number
}

export async function fetchCategories(): Promise<CategoryInfo[]> {
  const { data } = await api.get<CategoryInfo[]>('/categories', {
    params: { _t: Date.now() },
  })
  return data
}

export async function createCategory(payload: {
  name: string
  slug?: string
  sort?: number
}): Promise<{ id: number; name: string; slug: string }> {
  const { data } = await api.post('/categories', payload)
  return data
}

export async function updateCategory(
  id: number,
  payload: { name?: string; sort?: number },
): Promise<void> {
  await api.patch(`/categories/${id}`, payload)
}

export async function deleteCategory(id: number): Promise<void> {
  await api.delete(`/categories/${id}`)
}

export async function fetchPapers(params: PaperQuery): Promise<PageResult<PaperCardData>> {
  const { data } = await api.get<PageResult<PaperCardData>>('/papers', { params })
  return data
}

export async function semanticSearchPapers(
  q: string,
  size = 12,
): Promise<PageResult<PaperCardData>> {
  const { data } = await api.get<PageResult<PaperCardData>>('/papers/search', {
    params: { q, size },
  })
  return data
}

export async function fetchPaper(id: number | string): Promise<PaperDetailData> {
  const { data } = await api.get<PaperDetailData>(`/papers/${id}`, {
    params: { _t: Date.now() },
  })
  return data
}

export async function fetchPdfUrl(id: number | string): Promise<string | null> {
  try {
    const { data } = await api.get<{ url: string }>(`/papers/${id}/pdf-url`)
    return data.url
  } catch {
    return null
  }
}

export async function fetchSimilarPapers(
  id: number | string,
  limit = 4,
): Promise<PaperCardData[]> {
  const { data } = await api.get<PaperCardData[]>(`/papers/${id}/similar`, {
    params: { limit },
  })
  return data
}

export async function updateReadStatus(
  id: number,
  status: 'unread' | 'reading' | 'read',
): Promise<void> {
  await api.patch(`/papers/${id}/read-status`, null, { params: { status } })
}

export interface DemoPaperResponse {
  paper: PaperDetailData
  pdf_url: string
  similar: PaperCardData[]
  is_demo: boolean
}

export async function fetchDemoPaper(): Promise<DemoPaperResponse> {
  const { data } = await api.get<DemoPaperResponse>('/demo/paper')
  return data
}
