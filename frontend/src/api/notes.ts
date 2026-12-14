import { api } from './client'

export interface NoteListItem {
  id: number
  title: string
  status: string
  visibility: 'private' | 'shared'
  space_id: number | null
  tags: string[]
  paper_ids: number[]
  reject_reason: string | null
  username: string | null
  created_at: string
  updated_at: string | null
  excerpt: string
}

export interface NoteDetail {
  id: number
  title: string
  content: string
  status: string
  visibility: 'private' | 'shared'
  space_id: number | null
  tags: string[]
  papers: { id: number; title: string }[]
  username: string | null
  reject_reason: string | null
  created_at: string
  updated_at: string | null
  is_owner: boolean
  can_edit: boolean
}

export interface NotePayload {
  title: string
  content: string
  paper_ids: number[]
  tags: string[]
}

export interface NotePage {
  total: number
  items: NoteListItem[]
}

export async function createNote(
  payload: NotePayload,
  spaceId?: number
): Promise<{ id: number }> {
  const { data } = await api.post('/notes', payload, {
    params: spaceId ? { space_id: spaceId } : {},
  })
  return data
}

export async function fetchNotes(params: {
  keyword?: string
  space_id?: number
  page?: number
  size?: number
}): Promise<NotePage> {
  const { data } = await api.get<NotePage>('/notes', { params })
  return data
}

export async function fetchNote(id: number): Promise<NoteDetail> {
  const { data } = await api.get<NoteDetail>(`/notes/${id}`)
  return data
}

export async function updateNote(id: number, payload: NotePayload): Promise<{ ok: boolean }> {
  const { data } = await api.patch(`/notes/${id}`, payload)
  return data
}

export async function deleteNote(id: number): Promise<void> {
  await api.delete(`/notes/${id}`)
}
