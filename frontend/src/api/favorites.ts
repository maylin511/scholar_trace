import { api } from './client'
import type { PaperCardData } from '@/types'

export interface FavoriteResult {
  favorited: boolean
  favorite_count: number
}

export async function addFavorite(paperId: number): Promise<FavoriteResult> {
  const { data } = await api.post<FavoriteResult>(`/favorites/${paperId}`)
  return data
}

export async function removeFavorite(paperId: number): Promise<FavoriteResult> {
  const { data } = await api.delete<FavoriteResult>(`/favorites/${paperId}`)
  return data
}

export async function fetchFavorites(): Promise<PaperCardData[]> {
  const { data } = await api.get<PaperCardData[]>('/favorites')
  return data
}
