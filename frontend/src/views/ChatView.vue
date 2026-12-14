<script setup lang="ts">
import { computed, nextTick, onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'

import {
  deleteChatSession,
  fetchChatSessions,
  fetchSessionMessages,
  hydrateChatCards,
  renameChatSession,
  streamChat,
  type ChatHistoryMessage,
  type ChatSessionItem,
} from '@/api/chat'
import { fetchPaper } from '@/api/papers'
import { useAuthStore } from '@/stores/auth'
import type { ChatCard, CompareTable } from '@/types/chat'

interface ChatMsg {
  role: 'user' | 'assistant'
  content: string
  cards?: ChatCard[]
  table?: CompareTable | null
  clarify?: { question: string; options: string[] } | null
  intent?: string
  status?: string
  loading?: boolean
  streaming?: boolean
  finished?: boolean
  error?: boolean
  messageId?: number
  feedback?: number | null
  cardsOpen?: boolean
}

const WELCOME =
  '你好，我是溯源助手。你可以：\n① 粘贴一段原文，我帮你定位出处（论文 / 页码 / 段落）\n② 描述模糊记忆，我来找相关文献\n③ 让我对比两篇论文的异同\n④ 询问某篇论文里的细节\n⑤ 直接问一个学术问题，我从文献库中检索并给出出处'

const SESSION_KEY = 'st_chat_session'

const messages = ref<ChatMsg[]>([{ role: 'assistant', content: WELCOME }])
const input = ref('')
const scope = ref<'private' | 'space'>('private')
const spaceId = ref<number | null>(null)
const spaceName = ref<string | null>(null)
const sending = ref(false)
const sessionId = ref<number | null>(null)
const listRef = ref<HTMLElement | null>(null)
const route = useRoute()
const router = useRouter()
const auth = useAuthStore()
const selectedPaper = ref<{ id: number; title: string } | null>(null)
const drawerVisible = ref(false)
const sessions = ref<ChatSessionItem[]>([])
const sessionsLoading = ref(false)
const inputEl = ref<HTMLTextAreaElement | null>(null)

function autoResize() {
  const el = inputEl.value
  if (!el) return
  el.style.height = 'auto'
  el.style.height = `${Math.min(el.scrollHeight, 120)}px`
}

function toMessage(item: ChatHistoryMessage): ChatMsg {
  return {
    role: item.role,
    content: item.content,
    intent: item.intent ?? undefined,
    messageId: item.id,
  }
}

/** 历史回放时恢复溯源卡片（旧消息按 chunk_id/paper_id 进行补全）。 */
async function restoreHistory(history: ChatHistoryMessage[]): Promise<ChatMsg[]> {
  const chunkIds = new Set<number>()
  const paperIds = new Set<number>()
  for (const item of history) {
    for (const ref of item.refs ?? []) {
      if (!ref || typeof ref !== 'object') continue
      if (ref.chunk_id && !ref.paper_title) chunkIds.add(Number(ref.chunk_id))
      else if (!ref.chunk_id && ref.paper_id && !ref.title) paperIds.add(Number(ref.paper_id))
    }
  }

  let maps: { chunks: Record<string, ChatCard>; papers: Record<string, ChatCard> } = {
    chunks: {},
    papers: {},
  }
  if (chunkIds.size || paperIds.size) {
    try {
      maps = await hydrateChatCards([...chunkIds], [...paperIds])
    } catch {
      /* 补全失败时仅显示文本 */
    }
  }

  return history.map((item) => {
    const msg = toMessage(item)
    if (item.role === 'assistant' && item.refs?.length) {
      const cards: ChatCard[] = []
      for (const ref of item.refs) {
        if (!ref) continue
        if (ref.chunk_id) {
          const card = ref.paper_title ? ref : maps.chunks[String(ref.chunk_id)]
          if (card) cards.push(card as ChatCard)
        } else if (ref.paper_id) {
          const card = ref.title ? ref : maps.papers[String(ref.paper_id)]
          if (card) cards.push(card as ChatCard)
        }
      }
      if (cards.length) msg.cards = cards
    }
    return msg
  })
}

async function loadSessions() {
  if (!auth.isLoggedIn) return
  sessionsLoading.value = true
  try {
    sessions.value = await fetchChatSessions()
  } catch {
    sessions.value = []
  } finally {
    sessionsLoading.value = false
  }
}

function openHistory() {
  drawerVisible.value = true
  void loadSessions()
}

async function loadSession(id: number) {
  try {
    const history = await fetchSessionMessages(id)
    sessionId.value = id
    localStorage.setItem(SESSION_KEY, String(id))
    messages.value = [
      { role: 'assistant', content: WELCOME },
      ...(await restoreHistory(history)),
    ]
    drawerVisible.value = false
    await scrollToBottom()
  } catch {
    ElMessage.error('加载会话失败')
  }
}

function newSession() {
  sessionId.value = null
  localStorage.removeItem(SESSION_KEY)
  selectedPaper.value = null
  void router.replace({ path: '/chat' })
  messages.value = [{ role: 'assistant', content: WELCOME }]
  drawerVisible.value = false
}

async function renameSession(id: number, oldTitle: string) {
  try {
    const { value } = await ElMessageBox.prompt('请输入新的会话标题', '重命名会话', {
      inputValue: oldTitle || '',
      inputValidator: (v) => (v && v.trim().length > 0 ? true : '标题不能为空'),
    })
    await renameChatSession(id, value.trim())
    const s = sessions.value.find((item) => item.id === id)
    if (s) s.title = value.trim()
    ElMessage.success('已重命名')
  } catch (err) {
    if (err !== 'cancel') ElMessage.error('重命名失败')
  }
}

async function deleteSession(id: number) {
  try {
    await ElMessageBox.confirm('删除后不可恢复，确定删除该会话？', '删除会话', {
      type: 'warning',
      confirmButtonText: '删除',
      cancelButtonText: '取消',
    })
    await deleteChatSession(id)
    sessions.value = sessions.value.filter((item) => item.id !== id)
    if (sessionId.value === id) {
      sessionId.value = null
      localStorage.removeItem(SESSION_KEY)
      messages.value = [{ role: 'assistant', content: WELCOME }]
    }
    ElMessage.success('已删除')
  } catch (err) {
    if (err !== 'cancel') ElMessage.error('删除失败')
  }
}

const quickPrompts = computed(() =>
  selectedPaper.value
    ? [
        '这篇论文的研究问题是什么？',
        '它用了什么核心方法？',
        '它的主要贡献和局限性是什么？',
      ]
    : [
        '帮我找这段文字的出处',
        '推荐 RAG 评估方向的文献',
        '对比两篇文献',
        '《A Survey on Large Language Model Benchmarks》主要讲了什么？',
      ],
)

function clearPaperContext() {
  selectedPaper.value = null
  void router.replace({ path: '/chat' })
}

onMounted(async () => {
  await auth.restore()
  const hasPaperQuery = Boolean(route.query.paper)
  // 从空间详情页跳转过来：设置空间问答范围
  const rawSpace = route.query.space
  if (rawSpace) {
    const sid = Number(Array.isArray(rawSpace) ? rawSpace[0] : rawSpace)
    if (sid) {
      try {
        const { fetchSpaceDetail } = await import('@/api/space')
        const sp = await fetchSpaceDetail(sid)
        scope.value = 'space'
        spaceId.value = sid
        spaceName.value = sp.name
      } catch {
        /* ignore */
      }
    }
  }
  // 登录用户：离开页面后回到问答页时恢复上次会话
  if (auth.isLoggedIn && !hasPaperQuery && !rawSpace) {
    const saved = localStorage.getItem(SESSION_KEY)
    if (saved) {
      try {
        const history = await fetchSessionMessages(Number(saved))
        if (history.length) {
          sessionId.value = Number(saved)
          messages.value = [
            { role: 'assistant', content: WELCOME },
            ...(await restoreHistory(history)),
          ]
          await scrollToBottom()
        }
      } catch {
        localStorage.removeItem(SESSION_KEY)
      }
    }
  }
  if (auth.isLoggedIn) {
    void loadSessions()
  }
  const raw = route.query.paper
  const paperId = Number(Array.isArray(raw) ? raw[0] : raw)
  if (!paperId) return
  try {
    const paper = await fetchPaper(paperId)
    selectedPaper.value = { id: paper.id, title: paper.title }
  } catch {
    selectedPaper.value = null
  }
})

const INTENT_LABELS: Record<string, string> = {
  locate_passage: '溯源定位',
  recommend_paper: '文献推荐',
  paper_qa: '全文问答',
  compare_papers: '文献对比',
  knowledge_qa: '文献问答',
  unknown: '意图澄清',
}

const STATUS_LABELS: Record<string, string> = {
  intent: '正在识别意图…',
  searching: '正在检索文献（ES 精确 + 向量语义）…',
  answering: '正在组织回答…',
  comparing: '正在生成对比…',
}

const currentStatus = computed(() => {
  const last = messages.value[messages.value.length - 1]
  if (!last || last.role !== 'assistant' || !last.loading) return ''
  return STATUS_LABELS[last.status ?? ''] ?? '思考中…'
})

interface Segment {
  type: 'text' | 'cite' | 'bold'
  text: string
  paperId?: number
  page?: number
}

/** 解析回答：引用 [《…》] 渲染为可点击标签，**…** 渲染为加粗重点。 */
function segments(msg: ChatMsg): Segment[] {
  if (!msg.content) return []
  const cards = msg.cards ?? []
  const result: Segment[] = []
  for (const part of msg.content.split(/(\[《[^》]+》[^\]]*\])/g)) {
    if (!part) continue
    if (part.startsWith('[《')) {
      const title = part.match(/《([^》]+)》/)?.[1] ?? ''
      const card = cards.find((c) => {
        const cardTitle = 'paper_title' in c ? c.paper_title : c.title
        return Boolean(cardTitle && title && (cardTitle.includes(title) || title.includes(cardTitle)))
      })
      const pageMatch = part.match(/p\.\s*(\d+)/i)
      result.push({
        type: 'cite',
        text: part,
        paperId: card?.paper_id,
        page: pageMatch ? Number(pageMatch[1]) : undefined,
      })
      continue
    }
    for (const chunk of part.split(/(\*\*[^*]+\*\*)/g)) {
      if (!chunk) continue
      if (chunk.startsWith('**') && chunk.endsWith('**') && chunk.length > 4) {
        result.push({ type: 'bold', text: chunk.slice(2, -2) })
      } else {
        result.push({ type: 'text', text: chunk })
      }
    }
  }
  return result
}

async function scrollToBottom() {
  await nextTick()
  listRef.value?.scrollTo({ top: listRef.value.scrollHeight, behavior: 'smooth' })
}

async function send(text?: string) {
  const message = (text ?? input.value).trim()
  if (!message || sending.value) return

  messages.value.push({ role: 'user', content: message })
  input.value = ''
  autoResize()
  const assistant: ChatMsg = { role: 'assistant', content: '', loading: true }
  messages.value.push(assistant)
  sending.value = true
  await scrollToBottom()

  try {
    await streamChat(
      {
        sessionId: sessionId.value ?? undefined,
        message,
        scope: scope.value,
        spaceId: scope.value === 'space' ? spaceId.value ?? undefined : undefined,
        paperId: selectedPaper.value?.id,
      },
      (ev) => {
        const msg = messages.value[messages.value.length - 1]
        if (!msg) return
        switch (ev.event) {
          case 'session':
            sessionId.value = Number(ev.data.session_id)
            localStorage.setItem(SESSION_KEY, String(sessionId.value))
            break
          case 'intent':
            msg.intent = String(ev.data.intent ?? '')
            break
          case 'status':
            msg.status = String(ev.data.stage ?? '')
            msg.loading = true
            break
          case 'cards':
            msg.cards = [...(msg.cards ?? []), ...((ev.data.items as ChatCard[]) ?? [])]
            msg.loading = false
            break
          case 'delta':
            msg.content += String(ev.data.text ?? '')
            msg.loading = false
            msg.streaming = true
            break
          case 'clarify':
            msg.clarify = {
              question: String(ev.data.question ?? ''),
              options: (ev.data.options as string[]) ?? [],
            }
            break
          case 'table':
            msg.table = ev.data as CompareTable
            break
          case 'done':
            msg.loading = false
            msg.streaming = false
            msg.finished = true
            if (ev.data?.message_id) msg.messageId = Number(ev.data.message_id)
            if (auth.isLoggedIn) void loadSessions()
            break
          case 'error':
            msg.content += (msg.content ? '\n' : '') + '⚠️ ' + String(ev.data.message ?? '服务异常')
            msg.error = true
            msg.loading = false
            msg.streaming = false
            msg.finished = true
            break
        }
        void scrollToBottom()
      },
    )
  } catch (error) {
    const message = error instanceof Error ? error.message : ''
    assistant.content =
      message && !message.startsWith('HTTP')
        ? message
        : '请求失败：请确认后端已启动（http://127.0.0.1:8000）'
    assistant.error = true
  } finally {
    assistant.loading = false
    sending.value = false
  }
}

function usePrompt(prompt: string) {
  input.value = prompt
  void send()
}

function authorText(card: Extract<ChatCard, { type: 'paper' }>) {
  const names = (card.authors ?? []).map((a) => a.name).filter(Boolean)
  if (!names.length) return '未知作者'
  return names.length > 2 ? `${names[0]} 等` : names.join('、')
}
</script>

<template>
  <div class="mx-auto flex h-[calc(100vh-16rem)] min-h-[32rem] max-w-4xl flex-col overflow-hidden rounded-2xl border border-line bg-card">
    <!-- 头部 -->
    <div class="flex items-center justify-between border-b border-line-soft px-5 py-3">
      <div class="flex items-center gap-2">
        <span class="flex h-8 w-8 items-center justify-center rounded-lg bg-tech-gradient font-display text-sm font-bold text-white shadow-glow">溯</span>
        <div>
          <p class="text-sm font-semibold text-ink">溯源助手</p>
          <p class="text-[11px] text-ink-4">意图识别 · ES + 向量混合检索 · 页码级溯源</p>
        </div>
      </div>
      <div class="flex items-center gap-2">
        <button
          v-if="auth.isLoggedIn"
          class="rounded-lg border border-line bg-card px-2.5 py-1.5 text-xs text-ink-2 hover:border-line-strong"
          @click="openHistory"
        >
          历史会话
        </button>
        <button
          class="rounded-lg border border-line bg-card px-2.5 py-1.5 text-xs text-ink-2 hover:border-line-strong"
          @click="newSession"
        >
          新建
        </button>
      </div>
    </div>

    <!-- 空间问答范围提示 -->
    <div
      v-if="scope === 'space' && spaceName"
      class="flex flex-wrap items-center gap-2 border-b border-accent-100 bg-accent-50/70 px-5 py-2 text-xs text-accent-800"
    >
      <span>🔬 当前问答范围：课题空间「{{ spaceName }}」——检索该空间所有共享文献</span>
      <button
        class="ml-auto rounded-md bg-card px-2 py-0.5 text-[11px] text-accent-700 ring-1 ring-accent-100 hover:bg-accent-100"
        @click="scope = 'private'; spaceName = null; spaceId = null"
      >
        切换为个人库
      </button>
    </div>

    <!-- 选中的论文上下文 -->
    <div
      v-if="selectedPaper"
      class="flex flex-wrap items-center gap-2 border-b border-brand-100 bg-brand-50/70 px-5 py-2 text-xs text-brand-800"
    >
      <span>正在围绕《{{ selectedPaper.title }}》提问 —— 可以直接问"用了什么方法？""主要贡献是什么？"</span>
      <button
        class="ml-auto rounded-md bg-card px-2 py-0.5 text-[11px] text-brand-700 ring-1 ring-brand-100 hover:bg-brand-100"
        @click="clearPaperContext"
      >
        清除
      </button>
    </div>

    <!-- 消息区 -->
    <div ref="listRef" class="flex-1 space-y-5 overflow-y-auto bg-paper/60 px-5 py-5">
      <div
        v-for="(msg, index) in messages"
        :key="index"
        class="flex gap-2.5"
        :class="msg.role === 'user' ? 'flex-row-reverse' : 'flex-row'"
      >
        <!-- 头像 -->
        <div class="shrink-0 pt-0.5">
          <template v-if="msg.role === 'user'">
            <img
              v-if="auth.user?.avatar_url"
              :src="auth.user.avatar_url"
              alt=""
              class="h-8 w-8 rounded-full object-cover ring-2 ring-brand-100"
            />
            <span
              v-else
              class="flex h-8 w-8 items-center justify-center rounded-full bg-tech-gradient text-xs font-bold text-white"
            >
              {{ (auth.user?.nickname || auth.user?.username || '?').slice(0, 1) }}
            </span>
          </template>
          <template v-else>
            <span class="flex h-8 w-8 items-center justify-center rounded-full bg-tech-gradient font-display text-xs font-bold text-white shadow-glow">
              溯
            </span>
          </template>
        </div>

        <div
          class="max-w-[92%] rounded-2xl px-4 text-sm leading-6"
          :class="
            msg.role === 'user'
              ? 'rounded-tr-md bg-brand py-2 text-white'
              : 'w-full rounded-tl-md border border-line bg-card py-3 text-ink-2 sm:max-w-[88%]'
          "
        >
          <!-- 意图徽标 -->
          <div v-if="msg.role === 'assistant' && msg.intent" class="mb-2">
            <span class="rounded-full bg-brand-50 px-2 py-0.5 text-[11px] font-medium text-brand-700">
              {{ INTENT_LABELS[msg.intent] ?? msg.intent }}
            </span>
          </div>

          <!-- 状态提示 -->
          <div v-if="msg.role === 'assistant' && msg.loading && !msg.content && !msg.cards?.length" class="flex items-center gap-2 text-xs text-ink-4">
            <span class="h-3 w-3 animate-spin rounded-full border-2 border-line-strong border-t-brand-500"></span>
            {{ STATUS_LABELS[msg.status ?? ''] ?? '思考中…' }}
          </div>

          <!-- 回答文本（先展示回答，再展示溯源卡片；引用高亮显示） -->
          <div
            v-if="msg.content"
            class="whitespace-pre-line"
            :class="[msg.error ? 'text-rose-600' : '', msg.cards?.length || msg.table ? 'mb-3' : '']"
          >
            <template v-for="(seg, segIndex) in segments(msg)" :key="segIndex">
              <strong v-if="seg.type === 'bold'" class="font-semibold text-ink">{{ seg.text }}</strong>
              <RouterLink
                v-else-if="seg.type === 'cite' && seg.paperId"
                :to="{
                  path: `/papers/${seg.paperId}`,
                  query: seg.page ? { page: String(seg.page) } : undefined,
                }"
                class="mx-0.5 rounded bg-brand-50 px-1 py-0.5 text-[11px] font-medium text-brand-800 ring-1 ring-brand-100 hover:bg-brand-100"
              >
                {{ seg.text }}
              </RouterLink>
              <span
                v-else-if="seg.type === 'cite'"
                class="mx-0.5 rounded bg-brand-50 px-1 py-0.5 text-[11px] font-medium text-brand-700 ring-1 ring-brand-100"
              >
                {{ seg.text }}
              </span>
              <template v-else>{{ seg.text }}</template>
            </template>
            <span
              v-if="msg.streaming"
              class="ml-0.5 inline-block h-3.5 w-[2px] animate-pulse bg-brand-400 align-middle"
            ></span>
          </div>

          <!-- 出处卡片 / 文献卡片（可折叠） -->
          <div v-if="msg.cards?.length" class="mb-1">
            <button
              class="rounded-lg border border-brand-100 bg-brand-50 px-3 py-1.5 text-[11px] font-medium text-brand-800 hover:border-brand-300"
              @click="msg.cardsOpen = !msg.cardsOpen"
            >
              {{ msg.cardsOpen ? '收起出处' : `查看出处（${msg.cards.length}）` }}
            </button>
          </div>

          <div v-if="msg.cards?.length && msg.cardsOpen" class="mb-3 space-y-2">
            <template v-for="(card, ci) in msg.cards" :key="ci">
              <!-- 溯源出处卡片 -->
              <div v-if="card.type === 'provenance'" class="rounded-xl border border-line bg-paper/70 p-3">
                <div class="flex flex-wrap items-center gap-2 text-[11px] text-ink-3">
                  <RouterLink
                    :to="`/papers/${card.paper_id}`"
                    class="font-medium text-brand-800 hover:underline"
                  >
                    《{{ card.paper_title }}》
                  </RouterLink>
                  <span>§{{ card.section_title || '正文' }}</span>
                  <span class="rounded-full bg-card px-1.5 py-0.5 ring-1 ring-line">
                    p.{{ card.page_from }}<template v-if="card.page_to !== card.page_from">-{{ card.page_to }}</template>
                  </span>
                  <span v-if="card.score !== null" class="text-ink-4">匹配度 {{ card.score }}</span>
                </div>
                <p class="mt-1.5 line-clamp-2 text-xs leading-5 text-ink-2">{{ card.content }}</p>
                <div class="mt-2 flex gap-2">
                  <RouterLink
                    :to="`/papers/${card.paper_id}`"
                    class="rounded-md bg-card px-2 py-1 text-[11px] text-ink-2 ring-1 ring-line hover:bg-paper"
                  >
                    查看文献
                  </RouterLink>
                </div>
              </div>

              <!-- 推荐文献卡片 -->
              <RouterLink
                v-else
                :to="`/papers/${card.paper_id}`"
                class="block rounded-xl border border-line bg-paper/70 p-3 hover:border-brand-300 hover:bg-brand-50/40"
              >
                <p class="text-xs font-semibold text-ink">《{{ card.title }}》</p>
                <p class="mt-0.5 text-[11px] text-ink-4">
                  {{ authorText(card) }} · {{ card.venue || '未知来源' }} {{ card.year || '' }}
                </p>
                <p class="mt-1 line-clamp-2 text-xs leading-5 text-ink-2">{{ card.summary }}</p>
              </RouterLink>
            </template>
          </div>

          <!-- 对比表格 -->
          <div v-if="msg.table" class="mb-3 overflow-x-auto rounded-xl border border-line">
            <table class="w-full text-xs">
              <thead class="bg-paper text-ink-3">
                <tr>
                  <th class="px-3 py-2 text-left font-medium">维度</th>
                  <th class="px-3 py-2 text-left font-medium">A · {{ msg.table.paper_a.title }}</th>
                  <th class="px-3 py-2 text-left font-medium">B · {{ msg.table.paper_b.title }}</th>
                </tr>
              </thead>
              <tbody class="divide-y divide-line-soft text-ink-2">
                <tr v-for="(value, dimension) in msg.table.dimensions" :key="dimension">
                  <td class="px-3 py-2 font-medium text-ink-3">{{ dimension }}</td>
                  <td class="px-3 py-2">{{ value.a || '未提及' }}</td>
                  <td class="px-3 py-2">{{ value.b || '未提及' }}</td>
                </tr>
              </tbody>
            </table>
          </div>

          <!-- 澄清选项 -->
          <div v-if="msg.clarify?.options?.length" class="mt-2 flex flex-wrap gap-2">
            <button
              v-for="option in msg.clarify.options"
              :key="option"
              class="rounded-full border border-brand-100 bg-brand-50 px-3 py-1.5 text-xs text-brand-800 hover:border-brand-300"
              @click="usePrompt(option)"
            >
              {{ option }}
            </button>
          </div>

          <p
            v-if="msg.role === 'assistant' && msg.finished && msg.content"
            class="mt-1 text-[10px] text-ink-4"
          >
            回答完毕 ✓
          </p>

          <!-- 快捷提问（仅首条 AI 欢迎语） -->
          <div v-if="msg.role === 'assistant' && index === 0" class="mt-3 flex flex-wrap gap-2">
            <button
              v-for="prompt in quickPrompts"
              :key="prompt"
              class="rounded-full border border-brand-100 bg-brand-50 px-3 py-1.5 text-xs text-brand-800 hover:border-brand-300"
              @click="usePrompt(prompt)"
            >
              {{ prompt }}
            </button>
          </div>
        </div>
      </div>
    </div>

    <!-- 输入区 -->
    <div class="border-t border-line-soft p-4">
      <div class="flex items-end gap-2">
        <textarea
          ref="inputEl"
          v-model="input"
          rows="1"
          placeholder="粘贴原文、描述记忆中的内容，或直接提问…（Enter 发送，Shift+Enter 换行）"
          class="max-h-[7.5rem] min-h-[2.5rem] flex-1 resize-none rounded-xl border border-line bg-card px-3 py-2 text-sm outline-none focus:border-brand-400"
          @input="autoResize"
          @keydown.enter.exact.prevent="send()"
        ></textarea>
        <button
          class="rounded-xl bg-brand px-4 py-2.5 text-sm font-medium text-white hover:bg-brand-800 disabled:opacity-40"
          :disabled="!input.trim() || sending"
          @click="send()"
        >
          {{ sending ? '生成中…' : '发送' }}
        </button>
      </div>
      <p class="mt-1.5 text-[11px] text-ink-4">
        {{ currentStatus || '引用信息仅供参考，请以原文为准。' }}
      </p>
    </div>
    <!-- 历史会话抽屉 -->
    <el-drawer v-model="drawerVisible" title="历史会话" direction="rtl" size="320px">
      <div v-if="sessionsLoading" class="text-xs text-ink-4">加载中…</div>
      <div v-else-if="!sessions.length" class="text-xs text-ink-4">还没有历史会话</div>
      <div v-else class="space-y-2">
        <div
          v-for="session in sessions"
          :key="session.id"
          class="group rounded-xl border border-line-soft bg-card p-3 hover:border-brand-300"
        >
          <button class="w-full text-left" @click="loadSession(session.id)">
            <p class="truncate text-xs font-medium text-ink-2">
              {{ session.title || '未命名会话' }}
            </p>
            <p class="mt-0.5 truncate text-[11px] text-ink-4">{{ session.last_message || '' }}</p>
            <p class="mt-0.5 text-[10px] text-ink-4">
              {{ session.msg_count }} 条消息 · {{ new Date(session.created_at).toLocaleString() }}
            </p>
          </button>
          <div class="mt-1 flex justify-end gap-1 opacity-0 transition group-hover:opacity-100">
            <button
              class="rounded px-1.5 py-0.5 text-[10px] text-ink-4 hover:bg-ink-5/30 hover:text-ink-2"
              @click.stop="renameSession(session.id, session.title || '')"
            >
              重命名
            </button>
            <button
              class="rounded px-1.5 py-0.5 text-[10px] text-rose-400 hover:bg-rose-50"
              @click.stop="deleteSession(session.id)"
            >
              删除
            </button>
          </div>
        </div>
      </div>
    </el-drawer>
  </div>
</template>
