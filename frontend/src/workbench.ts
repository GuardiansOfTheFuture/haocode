import { ref } from 'vue'
import { Bot, ListChecks, MessageCircle, ScanSearch } from 'lucide-vue-next'

export const modes = {
  agent: { title: '执行', icon: Bot, note: '编辑代码、运行命令和测试' },
  ask: { title: '提问', icon: MessageCircle, note: '只读探索项目，解释代码' },
  plan: { title: '计划', icon: ListChecks, note: '先设计方案，确认后再实施' },
  review: { title: '审查', icon: ScanSearch, note: '只读检查本地 Git 变更' },
}
export type Mode = keyof typeof modes
export const engines = {
  codex: 'Codex CLI',
  mimo: 'MiMo',
  openai: 'OpenAI',
  anthropic: 'Anthropic',
  ollama: 'Ollama',
}
export type Provider = keyof typeof engines
export interface Options {
  provider: Provider
  model: string
  effort: '' | 'low' | 'medium' | 'high' | 'xhigh'
  mode: Mode
}
export interface Settings {
  project_root: string
  projects: string[]
  ready: Record<Provider, boolean>
  models: Record<Provider, string[]>
  provider: Provider
  model: string
}
export interface Thread {
  id: string
  title: string
  updated: number
  archived: number
  pinned: number
  status: string
}
export interface Attachment {
  path: string
  content: string
  startLine?: number
  endLine?: number
  selectedCode?: string
}
export interface Skill {
  name: string
  path: string
  description: string
}
export interface Spec extends Options {
  message: string
  attachments: Attachment[]
  skill: string
}
export interface Schedule {
  id: string
  name: string
  minutes: number
  due: number
  enabled: number
  last_thread: string
  spec: Spec
}
export interface Turn extends Spec {
  id: string
  started: number
  ended?: number
  content: string
  error: string
  status: string
  steps: { text: string; status: string }[]
  tools: { name: string; args: Record<string, unknown>; result?: string; duration?: number }[]
  approval?: { id: string; name: string; args: Record<string, unknown> }
  usage?: { input: number; output: number }
}
export interface GitStatus {
  is_repo: boolean
  branch: string
  files: unknown[]
  additions: number
  deletions: number
}

export const project = ref('')
export const basename = (path: string) => path.split(/[/\\]/).filter(Boolean).pop() || path
export const busy = (status?: string) => status === 'running' || status === 'waiting'
export const notice = ref('')
let hide = 0
export function toast(message: string) {
  notice.value = message
  clearTimeout(hide)
  hide = window.setTimeout(() => {
    notice.value = ''
  }, 5000)
}
export function report(error: unknown) {
  toast(error instanceof Error ? error.message : String(error))
}
export async function api<T = { id: string }>(
  path: string,
  body?: unknown,
  method = body === undefined ? 'GET' : 'POST',
): Promise<T> {
  const res = await fetch('/api/' + path, {
    method,
    headers: { 'X-HaoCode-Root': encodeURIComponent(project.value), 'Content-Type': 'application/json' },
    body: body === undefined ? undefined : JSON.stringify(body),
  })
  const data = await res.json().catch(() => ({ error: '本地服务响应无效' }))
  if (!res.ok || data.error) throw new Error(data.error || data.detail || res.statusText)
  return data
}
export function stamp(time: number) {
  const elapsed = Math.max(0, (Date.now() / 1000 - time) / 60)
  if (elapsed < 1) return '刚刚'
  if (elapsed < 60) return Math.floor(elapsed) + ' 分钟'
  if (elapsed < 1440) return Math.floor(elapsed / 60) + ' 小时'
  return new Date(time * 1000).toLocaleDateString('zh-CN', { month: 'short', day: 'numeric' })
}
export async function copy(value: string) {
  try {
    await navigator.clipboard.writeText(value)
    toast('已复制')
  } catch {
    toast('无法访问剪贴板，请手动复制')
  }
}
