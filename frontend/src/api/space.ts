import { api } from './client'

export interface SpaceData {
  id: number
  name: string
  description: string | null
  owner_id: number
  member_count: number
  paper_count: number
  note_count: number
  my_role: 'admin' | 'member'
  created_at: string
}

export interface SpaceMemberData {
  user_id: number
  username: string
  nickname: string | null
  role: 'admin' | 'member'
  joined_at: string
}

export interface SpaceDetailData extends SpaceData {
  members: SpaceMemberData[]
}

export async function fetchSpaces(): Promise<SpaceData[]> {
  const { data } = await api.get<SpaceData[]>('/spaces')
  return data
}

export async function fetchSpaceDetail(id: number): Promise<SpaceDetailData> {
  const { data } = await api.get<SpaceDetailData>(`/spaces/${id}`)
  return data
}

export async function createSpace(name: string, description?: string): Promise<SpaceData> {
  const { data } = await api.post<SpaceData>('/spaces', { name, description })
  return data
}

export async function updateSpace(
  id: number,
  payload: { name?: string; description?: string }
): Promise<SpaceData> {
  const { data } = await api.patch<SpaceData>(`/spaces/${id}`, payload)
  return data
}

export async function deleteSpace(id: number): Promise<void> {
  await api.delete(`/spaces/${id}`)
}

export async function addSpaceMember(
  spaceId: number,
  username: string,
  role: 'admin' | 'member' = 'member'
): Promise<{ ok: boolean; user_id: number; username: string; role: string }> {
  const { data } = await api.post(`/spaces/${spaceId}/members`, { username, role })
  return data
}

export async function removeSpaceMember(spaceId: number, userId: number): Promise<void> {
  await api.delete(`/spaces/${spaceId}/members/${userId}`)
}

export async function updateMemberRole(
  spaceId: number,
  userId: number,
  role: 'admin' | 'member'
): Promise<{ ok: boolean; role: string }> {
  const { data } = await api.patch(`/spaces/${spaceId}/members/${userId}`, { role })
  return data
}
