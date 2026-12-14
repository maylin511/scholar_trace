import { api } from './client'

export interface UserInfo {
  id: number
  username: string
  nickname: string | null
  bio: string | null
  email: string | null
  role: 'user' | 'admin'
  avatar_url?: string | null
}

export async function register(
  username: string,
  password: string,
  nickname?: string,
  email?: string,
): Promise<UserInfo> {
  const { data } = await api.post<UserInfo>('/auth/register', {
    username,
    password,
    nickname: nickname?.trim() || undefined,
    email: email?.trim() || undefined,
  })
  return data
}

export async function login(username: string, password: string): Promise<UserInfo> {
  const { data } = await api.post<UserInfo>('/auth/login', { username, password })
  return data
}

export async function logout(): Promise<void> {
  await api.post('/auth/logout')
}

/** 获取当前登录用户；未登录返回 null（不抛错）。 */
export async function fetchMe(): Promise<UserInfo | null> {
  try {
    const { data } = await api.get<UserInfo>('/me')
    return data
  } catch {
    return null
  }
}

export async function updateProfile(payload: {
  nickname?: string
  bio?: string
}): Promise<UserInfo> {
  const { data } = await api.patch<UserInfo>('/me/profile', payload)
  return data
}

export async function changePassword(
  oldPassword: string,
  newPassword: string,
): Promise<void> {
  await api.post('/auth/change-password', {
    old_password: oldPassword,
    new_password: newPassword,
  })
}

export async function forgotPassword(
  usernameOrEmail: string,
): Promise<{ ok: boolean; message: string; dev_reset_link?: string }> {
  const { data } = await api.post<{ ok: boolean; message: string; dev_reset_link?: string }>(
    '/auth/forgot-password',
    { username_or_email: usernameOrEmail },
  )
  return data
}

export async function verifyResetToken(
  token: string,
): Promise<{ ok: boolean; username: string }> {
  const { data } = await api.get<{ ok: boolean; username: string }>(
    '/auth/reset-password/verify',
    { params: { token } },
  )
  return data
}

export async function resetPassword(
  token: string,
  newPassword: string,
): Promise<{ ok: boolean; message: string }> {
  const { data } = await api.post<{ ok: boolean; message: string }>(
    '/auth/reset-password',
    { token, new_password: newPassword },
  )
  return data
}

export async function uploadAvatar(file: File): Promise<{ avatar_url: string }> {
  const form = new FormData()
  form.append('file', file)
  const { data } = await api.post('/me/avatar', form, { timeout: 60_000 })
  return data
}

export interface MyStats {
  paper_count: number
  note_count: number
  chat_count: number
  favorite_count: number
}

export async function fetchMyStats(): Promise<MyStats> {
  const { data } = await api.get<MyStats>('/me/stats')
  return data
}
