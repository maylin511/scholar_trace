export interface ProvenanceCard {
  type: 'provenance'
  chunk_id: number
  paper_id: number
  paper_title: string
  section_title: string | null
  page_from: number
  page_to: number
  content: string
  score: number | null
}

export interface PaperRecCard {
  type: 'paper'
  paper_id: number
  title: string
  authors: { name: string }[]
  year: number | null
  venue: string | null
  lang: string
  summary: string | null
}

export type ChatCard = ProvenanceCard | PaperRecCard

export interface CompareTable {
  paper_a: { paper_id: number; title: string }
  paper_b: { paper_id: number; title: string }
  dimensions: Record<string, { a?: string; b?: string }>
  same_points: string
  diff_points: string
}
