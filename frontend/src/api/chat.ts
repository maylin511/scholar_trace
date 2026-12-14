import { api } from './client'
import type { CompareTable, ChatCard } from '@/types/chat'

export interface ChatStreamPayload {
  sessionId?: number
  message: string
  scope: 'private' | 'space'
  spaceId?: number
  paperId?: number
}

export interface ChatStreamEvent {
  event: string
  data: Record<string, any>
}

/**
 * 前端消费 SSE 流（EventSource 不支持 POST，这里用 fetch + ReadableStream）。
 */
export async function streamChat(
  payload: ChatStreamPayload,
  onEvent: (ev: ChatStreamEvent) => void,
  signal?: AbortSignal,
): Promise<void> {
  const res = await fetch('/api/chat/stream', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      session_id: payload.sessionId,
      message: payload.message,
      scope: payload.scope,
      space_id: payload.spaceId,
      paper_id: payload.paperId,
    }),
    signal,
  })
  if (!res.ok || !res.body) {
    let detail = `HTTP ${res.status}`
    try {
      const body = (await res.json()) as { detail?: string }
      if (body?.detail) detail = String(body.detail)
    } catch {
      /* 非 JSON 响应 */
    }
    throw new Error(detail)
  }

  const reader = res.body.getReader()
  const decoder = new TextDecoder()
  let buffer = ''

  while (true) {
    const { done, value } = await reader.read()
    if (done) break
    buffer += decoder.decode(value, { stream: true })

    let boundary = buffer.indexOf('\n\n')
    while (boundary >= 0) {
      const raw = buffer.slice(0, boundary)
      buffer = buffer.slice(boundary + 2)

      let event = 'message'
      const dataLines: string[] = []
      for (const line of raw.split('\n')) {
        if (line.startsWith('event: ')) event = line.slice(7).trim()
        else if (line.startsWith('data: ')) dataLines.push(line.slice(6))
      }
      if (dataLines.length) {
        try {
          onEvent({ event, data: JSON.parse(dataLines.join('\n')) })
        } catch {
          /* 忽略不完整帧 */
        }
      }
      boundary = buffer.indexOf('\n\n')
    }
  }
}

export type { CompareTable, ChatCard }

export interface ChatSessionItem {
  id: number
  title: string | null
  scope: string
  created_at: string
  msg_count: number
  last_message: string | null
  last_msg_id: number | null
}

export interface ChatHistoryMessage {
  id: number
  role: 'user' | 'assistant'
  content: string
  intent: string | null
  feedback: number | null
  refs?: Record<string, any>[] | null
  created_at: string
}

export async function fetchChatSessions(): Promise<ChatSessionItem[]> {
  const { data } = await api.get<{ items: ChatSessionItem[] }>('/chat/sessions')
  return data.items
}

export async function renameChatSession(sessionId: number, title: string): Promise<void> {
  await api.patch(`/chat/sessions/${sessionId}`, { title })
}

export async function deleteChatSession(sessionId: number): Promise<void> {
  await api.delete(`/chat/sessions/${sessionId}`)
}

export async function fetchSessionMessages(sessionId: number): Promise<ChatHistoryMessage[]> {
  const { data } = await api.get<{ items: ChatHistoryMessage[] }>(
    `/chat/sessions/${sessionId}/messages`,
  )
  return data.items
}

export async function sendFeedback(messageId: number, value: 1 | -1): Promise<void> {
  await api.post(`/chat/messages/${messageId}/feedback`, { value })
}

/** 历史回放：按 chunk_id / paper_id 补全溯源卡片与文献卡片。 */
export async function hydrateChatCards(
  chunkIds: number[],
  paperIds: number[],
): Promise<{ chunks: Record<string, ChatCard>; papers: Record<string, ChatCard> }> {
  const { data } = await api.post('/chat/hydrate', {
    chunk_ids: chunkIds,
    paper_ids: paperIds,
  })
  return data
}
