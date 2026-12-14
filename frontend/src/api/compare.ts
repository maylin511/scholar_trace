import { api } from './client'

export interface ComparePaperBasic {
  id: number
  title: string
  authors: { name: string }[]
  year: number | null
  venue: string | null
  lang: string
}

export interface CompareTable {
  paper_a: { paper_id: number; title: string }
  paper_b: { paper_id: number; title: string }
  dimensions: Record<string, { a?: string; b?: string }>
  same_points: string
  diff_points: string
}

export interface CompareResponse {
  paper_a: ComparePaperBasic
  paper_b: ComparePaperBasic
  table: CompareTable | null
  summary: string
}

export async function postCompare(paperIds: number[]): Promise<CompareResponse> {
  const { data } = await api.post<CompareResponse>('/compare', { paper_ids: paperIds })
  return data
}
