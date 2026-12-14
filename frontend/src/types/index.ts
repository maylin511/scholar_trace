export interface AuthorInfo {
  name: string
  affiliation?: string
}

export interface CategoryInfo {
  id: number
  name: string
  slug: string
  paper_count: number
}

export interface PaperCardData {
  id: number
  title: string
  authors: AuthorInfo[]
  venue: string | null
  year: number | null
  lang: 'zh' | 'en' | 'mixed'
  category: string | null
  category_id: number | null
  tags: { id: number; name: string; color: string }[]
  summary: string | null
  cover_url: string | null
  favorite_count: number
  view_count: number
  chunk_status?: string
  read_status?: 'unread' | 'reading' | 'read'
}

export interface PaperDetailData extends PaperCardData {
  arxiv_id: string | null
  doi: string | null
  abstract: string | null
  keywords: string[] | null
  ai_summary: Record<string, string> | null
  chunk_status: string
  status: string
  created_at: string | null
  is_favorited?: boolean
}

export interface PageResult<T> {
  items: T[]
  total: number
  page: number
  size: number
}
