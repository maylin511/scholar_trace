import axios from 'axios'

export const api = axios.create({
  // 开发期走 Vite 代理（vite.config.ts 中 /api → 127.0.0.1:8000）
  baseURL: import.meta.env.VITE_API_BASE ?? '/api',
  timeout: 30_000,
  // 登录态走 HttpOnly Cookie
  withCredentials: true,
})

// 管理端列表等 GET 请求禁用浏览器缓存，避免"操作后仍显示旧数据"
api.defaults.headers.common['Cache-Control'] = 'no-cache'

export interface HealthResponse {
  status: string
  service: string
}

export interface DepsResponse {
  deps: Record<string, string>
}

export async function fetchHealth(): Promise<HealthResponse> {
  const { data } = await api.get<HealthResponse>('/health')
  return data
}

export async function fetchDeps(): Promise<DepsResponse> {
  const { data } = await api.get<DepsResponse>('/health/deps')
  return data
}
