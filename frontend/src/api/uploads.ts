import { api } from './client'

export interface PaperTagItem {
  id: number
  name: string
  color: string
}

export interface MyUpload {
  id: number
  title: string
  chunk_status: string
  status: string
  created_at: string
  cover_url: string | null
  tags: PaperTagItem[]
  category_id: number | null
  category_name: string | null
}

export async function fetchMyUploads(
  page = 1,
  size = 20,
): Promise<{ items: MyUpload[]; total: number; page: number; size: number }> {
  const { data } = await api.get<{ items: MyUpload[]; total: number; page: number; size: number }>(
    '/uploads/my',
    { params: { page, size } },
  )
  return data
}

export async function uploadPaper(
  file: File,
  options?: {
    tagIds?: number[]
    spaceId?: number
    categoryId?: number
    onProgress?: (percent: number) => void
  },
): Promise<{ id: number; title: string }> {
  const form = new FormData()
  form.append('file', file)
  if (options?.tagIds && options.tagIds.length) {
    form.append('tag_ids', options.tagIds.join(','))
  }
  if (options?.spaceId) {
    form.append('space_id', String(options.spaceId))
  }
  if (options?.categoryId) {
    form.append('category_id', String(options.categoryId))
  }
  const { data } = await api.post('/uploads', form, {
    timeout: 300_000,
    onUploadProgress: (event) => {
      if (options?.onProgress && event.total) {
        options.onProgress(Math.round((event.loaded / event.total) * 100))
      }
    },
  })
  return data
}

export async function updateUploadTitle(id: number, title: string): Promise<void> {
  await api.patch(`/uploads/${id}`, { title })
}

export interface PaperMeta {
  title?: string
  authors?: string[]
  venue?: string
  year?: number
  abstract?: string
  keywords?: string[]
  lang?: 'zh' | 'en' | 'mixed'
  doi?: string
  category_id?: number | null
}

export async function updatePaperMeta(id: number, meta: PaperMeta): Promise<void> {
  await api.put(`/uploads/${id}/meta`, meta)
}

export async function deleteUpload(id: number): Promise<void> {
  await api.delete(`/uploads/${id}`)
}
