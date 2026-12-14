import { api } from './client'

export interface UserTag {
  id: number
  name: string
  color: string
  sort: number
  paper_count: number
  created_at?: string
}

export interface PaperTagInfo {
  id: number
  name: string
  color: string
}

const TAG_COLORS: Record<string, string> = {
  brand: 'bg-brand-50 text-brand-800 ring-brand-100',
  amber: 'bg-amber-50 text-amber-700 ring-amber-100',
  emerald: 'bg-emerald-50 text-emerald-700 ring-emerald-100',
  rose: 'bg-rose-50 text-rose-600 ring-rose-100',
  blue: 'bg-blue-50 text-blue-700 ring-blue-100',
  purple: 'bg-purple-50 text-purple-700 ring-purple-100',
}

export function tagColorClass(color: string): string {
  return TAG_COLORS[color] ?? TAG_COLORS.brand
}

export const TAG_COLOR_OPTIONS = [
  { key: 'brand', label: '品牌蓝' },
  { key: 'amber', label: '琥珀黄' },
  { key: 'emerald', label: '翡翠绿' },
  { key: 'rose', label: '玫瑰红' },
  { key: 'blue', label: '天蓝' },
  { key: 'purple', label: '紫色' },
]

export async function fetchTags(): Promise<UserTag[]> {
  const { data } = await api.get<UserTag[]>('/tags', {
    params: { _t: Date.now() },
  })
  return data
}

export async function createTag(name: string, color = 'brand'): Promise<UserTag> {
  const { data } = await api.post<UserTag>('/tags', { name, color })
  return data
}

export async function updateTag(
  id: number,
  payload: { name?: string; color?: string; sort?: number },
): Promise<UserTag> {
  const { data } = await api.patch<UserTag>(`/tags/${id}`, payload)
  return data
}

export async function deleteTag(id: number): Promise<void> {
  await api.delete(`/tags/${id}`)
}

export async function fetchPaperTags(paperId: number): Promise<PaperTagInfo[]> {
  const { data } = await api.get<{ tags: PaperTagInfo[] }>(`/tags/papers/${paperId}`)
  return data.tags
}

export async function setPaperTags(paperId: number, tagIds: number[]): Promise<void> {
  await api.put(`/tags/papers/${paperId}`, { tag_ids: tagIds })
}
