<script setup lang="ts">
import { computed, defineAsyncComponent, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import {
  ArrowUpRight,
  BookOpen,
  ChevronDown,
  Files,
  GitCompare,
  ListChecks,
  Maximize2,
  Minimize2,
  PanelLeft,
  ScanSearch,
  SquareTerminal,
  X,
} from 'lucide-vue-next'
import Sidebar from './components/Sidebar.vue'
import Dialogs from './components/Dialogs.vue'
import Composer from './components/Composer.vue'
import Transcript from './components/Transcript.vue'
import { api, basename, busy, notice, project, report, toast } from './workbench'
import type { Attachment, GitStatus, Options, Settings, Skill, Thread, Turn } from './workbench'

const WorkspacePanel = defineAsyncComponent(() => import('./components/WorkspacePanel.vue'))
const TerminalPanel = defineAsyncComponent(() => import('./components/TerminalPanel.vue'))
const GitPanel = defineAsyncComponent(() => import('./components/GitPanel.vue'))
const editor = ref<InstanceType<typeof WorkspacePanel>>()
const composer = ref<InstanceType<typeof Composer>>()
type Modal = InstanceType<typeof Dialogs>['$props']['kind']
const dialog = ref<Modal>()
const selected = ref<Thread>()
const compact = matchMedia('(max-width: 880px)')
const small = ref(compact.matches)
const sidebar = ref(!small.value)
const panel = ref<'' | 'files' | 'git'>('')
const editorLoaded = ref(false)
const pendingFile = ref('')
const expanded = ref(false)
const dirty = ref(false)
const term = ref(false)
const termLoaded = ref(false)
const termHeight = ref(255)
const panelWidth = ref(540)
const revision = ref(0)
const settings = ref<Settings>()
const failure = ref('')
const git = ref<GitStatus>()
const threads = ref<Thread[]>([])
const current = ref('')
const info = ref<Thread>()
const turns = ref<Turn[]>([])
type Queued = { id: string; message: string; mode: Options['mode'] }
const queue = ref<Queued[]>([])
const draft = ref('')
const files = ref<Attachment[]>([])
const skill = ref<Skill | null>(null)
const sending = ref(false)
const running = computed(() => busy(turns.value.at(-1)?.status))
const full = computed(() => !!panel.value && (expanded.value || small.value))
const options = ref<Options>({ provider: 'codex', model: '', mode: 'agent', effort: '' })
const theme = ref(localStorage.getItem('hao:theme') || 'system')
const dark = matchMedia('(prefers-color-scheme: dark)')
const starts = [
  {
    icon: BookOpen,
    title: '了解项目',
    text: '梳理架构与运行方式',
    mode: 'ask',
    prompt: '请带我了解这个项目的目录结构、技术栈、核心流程和本地启动方式。',
  },
  {
    icon: ListChecks,
    title: '制定计划',
    text: '拆解需求与实现步骤',
    mode: 'plan',
    prompt: '请结合现有代码制定实施计划，列出影响范围和验收步骤。我的需求是',
  },
  {
    icon: ScanSearch,
    title: '审查变更',
    text: '检查未提交的代码',
    mode: 'review',
    prompt: '审查当前工作区的 Git 变更，优先找出可能导致回归的问题，并指出缺失的测试。',
  },
] as const
function applyTheme() {
  document.documentElement.dataset.theme =
    theme.value === 'system' ? (dark.matches ? 'dark' : 'light') : theme.value
  localStorage.setItem('hao:theme', theme.value)
}
watch(theme, applyTheme, { immediate: true })
watch(
  options,
  (v) => {
    if (settings.value) localStorage.setItem('hao:options', JSON.stringify(v))
  },
  { deep: true },
)
let generation = 0,
  threadRequest = 0,
  gitRequest = 0
let socket: WebSocket | undefined
let poll = 0
const drafts = new Map<string, { draft: string; files: Attachment[]; skill: Skill | null }>()
const draftKey = () => project.value + '\n' + current.value
function stash() {
  if (draft.value || files.value.length || skill.value)
    drafts.set(draftKey(), { draft: draft.value, files: files.value, skill: skill.value })
  else drafts.delete(draftKey())
}
function restore() {
  const saved = drafts.get(draftKey())
  draft.value = saved?.draft || ''
  files.value = saved?.files || []
  skill.value = saved?.skill || null
}
function openDialog(kind: Modal, t?: Thread) {
  selected.value = t
  dialog.value = kind
}
function disconnect() {
  generation++
  socket?.close()
  socket = undefined
}
async function refreshThreads() {
  const root = project.value
  const seq = ++threadRequest
  try {
    const data = await api<Thread[]>('threads')
    if (seq !== threadRequest || root !== project.value) return
    const finished = data.some(
      (t) => !busy(t.status) && threads.value.some((old) => old.id === t.id && busy(old.status)),
    )
    threads.value = data
    if (finished) changed()
    const latest = data.find((t) => t.id === current.value)
    if (!latest && current.value && !sending.value) newChat()
    if (latest) {
      const updated = latest.updated !== (info.value?.updated || 0)
      info.value = latest
      if (!socket && (busy(latest.status) || running.value || updated)) await select(latest.id, true)
    }
  } catch (e) {
    report(e)
  }
}
async function refreshConfig() {
  settings.value = await api<Settings>('config')
}
async function refreshGit() {
  const seq = ++gitRequest
  try {
    const data = await api<GitStatus>('git/status')
    if (seq === gitRequest) git.value = data
  } catch {
    if (seq === gitRequest) git.value = undefined
  }
}
function changed() {
  revision.value++
  refreshGit()
}
function newChat() {
  stash()
  disconnect()
  info.value = undefined
  turns.value = []
  queue.value = []
  current.value = ''
  localStorage.removeItem('hao:thread:' + project.value)
  restore()
  dialog.value = undefined
  if (small.value) sidebar.value = false
  expanded.value = false
  nextTick(() => composer.value?.focus())
}
async function openProject(path: string) {
  if (!path || sending.value) return
  if (path === project.value) {
    dialog.value = undefined
    return
  }
  if (editor.value?.hasUnsaved()) {
    dialog.value = undefined
    showPanel('files')
    return toast('请先保存或关闭未保存的文件')
  }
  try {
    const data = await api<{ project_root: string }>('project/open', { path })
    stash()
    disconnect()
    current.value = ''
    project.value = data.project_root
    localStorage.setItem('hao:project', project.value)
    editorLoaded.value = term.value = termLoaded.value = dirty.value = expanded.value = false
    panel.value = ''
    threads.value = []
    info.value = git.value = undefined
    turns.value = []
    queue.value = []
    restore()
    dialog.value = undefined
    if (small.value) sidebar.value = false
    await Promise.all([refreshConfig(), refreshThreads(), refreshGit()])
  } catch (e) {
    report(e)
  }
}
async function boot() {
  failure.value = ''
  try {
    project.value = ''
    const data = await api<Settings>('config')
    project.value = data.project_root
    const stored = localStorage.getItem('hao:options')
    if (stored) {
      try {
        const parsed = JSON.parse(stored)
        if (parsed.provider in data.models) options.value = parsed
      } catch {
        localStorage.removeItem('hao:options')
      }
    } else options.value = { ...options.value, provider: data.provider, model: data.model }
    settings.value = data
    const prev = localStorage.getItem('hao:project')
    if (prev && data.projects.includes(prev) && prev !== project.value) await openProject(prev)
    if (project.value === data.project_root) await Promise.all([refreshThreads(), refreshGit()])
    const last = localStorage.getItem('hao:thread:' + project.value)
    if (last && threads.value.some((t) => t.id === last)) await select(last)
    clearInterval(poll)
    poll = window.setInterval(() => {
      if (!document.hidden) refreshThreads()
    }, 4000)
  } catch (e) {
    failure.value = '本地服务连接失败。请确认 HaoCode 后端已启动。' + String(e)
  }
}
function subscribe(id: string, version: number) {
  const ws = new WebSocket(
    (location.protocol === 'https:' ? 'wss://' : 'ws://') +
      location.host +
      '/ws/chat?' +
      new URLSearchParams({ root: project.value, thread: id }),
  )
  socket = ws
  ws.onmessage = (event) => {
    if (version !== generation) return
    const data = JSON.parse(event.data)
    if (data.type === 'queue') queue.value = data.queue
    if (data.type === 'history') turns.value = data.turns
    if (data.type !== 'turn') return
    const t: Turn = data.turn
    const last = turns.value.at(-1)
    if (last?.id === t.id) turns.value[turns.value.length - 1] = t
    else turns.value.push(t)
    if (!busy(t.status)) {
      changed()
      refreshThreads()
    }
  }
  ws.onclose = () => {
    if (ws !== socket || version !== generation) return
    socket = undefined
    if (running.value)
      window.setTimeout(() => {
        if (generation === version) select(id, true)
      }, 1600)
  }
}
async function select(id: string, background = false) {
  disconnect()
  const version = generation
  try {
    const data = await api<Thread & { turns: Turn[]; queue: Queued[] }>('threads/' + id)
    if (version !== generation) return
    if (current.value !== id) {
      stash()
      current.value = id
      localStorage.setItem('hao:thread:' + project.value, id)
      restore()
    }
    info.value = data
    turns.value = data.turns
    queue.value = data.queue
    if (!background) {
      dialog.value = undefined
      if (small.value) sidebar.value = false
      expanded.value = false
    }
    if (running.value) subscribe(id, version)
  } catch (e) {
    report(e)
  }
}
async function update(id: string, data: Partial<Thread>) {
  try {
    await api('threads/' + id, data, 'PATCH')
    dialog.value = undefined
    if (current.value === id && data.archived) newChat()
    await refreshThreads()
  } catch (e) {
    report(e)
  }
}
async function remove(id: string) {
  try {
    await api('threads/' + id, undefined, 'DELETE')
    if (current.value === id) newChat()
    drafts.delete(project.value + '\n' + id)
    dialog.value = undefined
    await refreshThreads()
  } catch (e) {
    report(e)
  }
}
async function fork(through = '', key = current.value) {
  try {
    const { id } = await api('threads/' + key + '/fork?through=' + through, {})
    await select(id)
    refreshThreads()
  } catch (e) {
    report(e)
  }
}
async function dequeue(id: string) {
  const key = current.value
  try {
    const list = await api<Queued[]>('threads/' + key + '/queue/' + id, undefined, 'DELETE')
    if (current.value === key) queue.value = list
  } catch (e) {
    report(e)
  }
}
async function send() {
  if (!draft.value.trim() || sending.value) return
  if (!settings.value?.ready[options.value.provider]) {
    openDialog('settings')
    return toast('请先配置所选模型服务')
  }
  sending.value = true
  const key = draftKey()
  try {
    const message = draft.value.trim()
    const spec = { ...options.value, message, attachments: files.value, skill: skill.value?.path || '' }
    if (running.value) {
      const queued = await api<Queued[]>('threads/' + current.value + '/queue', spec)
      if (key === draftKey()) {
        queue.value = queued
        if (draft.value.trim() === message) draft.value = ''
        files.value = []
        skill.value = null
      }
      return
    }
    const { id } = await api('run?thread=' + current.value, spec)
    if (draftKey() === key) {
      if (draft.value.trim() === message) draft.value = ''
      files.value = []
      skill.value = null
      await select(id)
    }
    await refreshThreads()
    if (!running.value) changed()
  } catch (e) {
    report(e)
  } finally {
    sending.value = false
  }
}
async function respond(id?: string, allow?: boolean) {
  try {
    const key = current.value
    await api('threads/' + key + (id ? '/approve' : '/cancel'), id ? { id, allow } : {})
    if (key === current.value && !socket) await select(key, true)
  } catch (e) {
    report(e)
  }
}
function edit(turn: Turn) {
  draft.value = turn.message
  options.value = { provider: turn.provider, model: turn.model, mode: turn.mode, effort: turn.effort }
  if (turn.attachments.length || turn.skill) toast('请重新确认要附加的文件或技能')
  composer.value?.focus()
}
function retry(turn: Turn) {
  if (running.value || draft.value) return toast('请先处理当前任务或草稿')
  edit(turn)
  if (!turn.attachments.length && !turn.skill) send()
}
function implement() {
  if (draft.value) return toast('请先处理当前草稿')
  if (files.value.length || skill.value) return toast('请先确认已附加的文件和技能')
  options.value.mode = 'agent'
  draft.value = '请按上面的计划实施，完成后运行相关测试并报告结果。'
  send()
}
function showPanel(id: 'files' | 'git') {
  if (id === 'files') editorLoaded.value = true
  panel.value = id
}
function togglePanel(id: 'files' | 'git') {
  if (panel.value === id) {
    panel.value = ''
    expanded.value = false
  } else showPanel(id)
}
function terminal() {
  termLoaded.value = true
  term.value = !term.value
}
function attach(file: Attachment) {
  const content = file.selectedCode || file.content
  if (content.length > 120000) return toast('文件过长，请选取代码片段')
  files.value = [...files.value, { ...file, content }]
  expanded.value = false
  if (small.value) panel.value = ''
  composer.value?.focus()
}
function openFile(path: string) {
  showPanel('files')
  if (editor.value) editor.value.openFile(path)
  else pendingFile.value = path
}
watch(editor, (e) => {
  if (e && pendingFile.value) {
    e.openFile(pendingFile.value)
    pendingFile.value = ''
  }
})
function resize(e: PointerEvent, vertical = false) {
  e.preventDefault()
  const move = (ev: PointerEvent) => {
    if (vertical) termHeight.value = Math.min(innerHeight * 0.65, Math.max(145, innerHeight - ev.clientY))
    else panelWidth.value = Math.max(350, Math.min(innerWidth * 0.72, innerWidth - ev.clientX))
  }
  window.addEventListener('pointermove', move)
  window.addEventListener('pointerup', () => window.removeEventListener('pointermove', move), {
    once: true,
  })
}
function onWidth() {
  small.value = compact.matches
  sidebar.value = !small.value
}
function shortcuts(e: KeyboardEvent) {
  if (dialog.value || e.defaultPrevented) return
  if (e.target instanceof Element && e.target.closest('.xterm, .monaco-editor') && e.code !== 'Backquote')
    return
  if (e.key === 'Escape' && small.value) sidebar.value = false
  if (!e.ctrlKey && !e.metaKey) return
  const key = e.key.toLowerCase()
  if (key === 'k') openDialog('search')
  else if (key === 'n') newChat()
  else if (key === 'b') sidebar.value = !sidebar.value
  else if (key === 'o') openDialog('project')
  else if (key === 'p') showPanel('files')
  else if (e.code === 'Backquote') terminal()
  else return
  e.preventDefault()
}
function focus() {
  if (settings.value) {
    refreshThreads()
    refreshGit()
  }
}
onMounted(() => {
  dark.addEventListener('change', applyTheme)
  compact.addEventListener('change', onWidth)
  window.addEventListener('keydown', shortcuts)
  window.addEventListener('focus', focus)
  boot()
})
onBeforeUnmount(() => {
  disconnect()
  clearInterval(poll)
  dark.removeEventListener('change', applyTheme)
  compact.removeEventListener('change', onWidth)
  window.removeEventListener('keydown', shortcuts)
  window.removeEventListener('focus', focus)
})
</script>

<template>
  <div v-if="!settings" class="boot">
    {{ failure || '正在打开 HaoCode…' }}<button v-if="failure" class="outline" @click="boot">重试</button>
  </div>
  <div v-else class="shell">
    <div v-if="small && sidebar" class="mobile-shade" @click="sidebar = false"></div>
    <Sidebar
      v-if="sidebar"
      :threads="threads"
      :current="current"
      :projects="settings.projects"
      @new="newChat"
      @hide="sidebar = false"
      @select="select"
      @open="openProject"
      @dialog="openDialog"
      @update="update"
      @fork="fork"
    />
    <main>
      <header class="toolbar">
        <button v-if="!sidebar" class="icon" title="展开侧栏" @click="sidebar = true"><PanelLeft /></button>
        <button class="title-button" title="切换项目" @click="openDialog('project')">
          <span class="ellipsis">{{ basename(project) }}</span
          ><ChevronDown class="down" />
        </button>
        <span class="separator">/</span
        ><span class="title-text ellipsis">{{ info?.title || '新建会话' }}</span>
        <div class="spacer"></div>
        <button
          class="tool"
          :class="{ on: panel === 'files' }"
          title="文件与编辑器 · Ctrl P"
          @click="togglePanel('files')"
        >
          <Files /><span>文件{{ dirty ? ' •' : '' }}</span>
        </button>
        <button
          class="tool"
          :class="{ on: panel === 'git' }"
          title="Git 分支与变更"
          @click="togglePanel('git')"
        >
          <GitCompare /><span>变更</span><small v-if="git?.files.length">{{ git.files.length }}</small>
        </button>
        <i></i>
        <button class="icon" :class="{ on: term }" title="终端 · Ctrl &#96;" @click="terminal">
          <SquareTerminal />
        </button>
      </header>
      <div class="work">
        <section v-show="!full" class="chat" :class="{ home: !current }">
          <Transcript
            v-if="current"
            :turns="turns"
            :thread="current"
            :archived="!!info?.archived"
            @answer="respond"
            @fork="fork"
            @edit="edit"
            @retry="retry"
            @implement="implement"
          />
          <div class="column compose-area">
            <div v-if="!current" class="intro">
              <svg class="hero-mark" viewBox="0 0 64 52" fill="none" aria-hidden="true">
                <path
                  d="M19 11 5 26l14 15m26-30 14 15-14 15"
                  stroke="currentColor"
                  stroke-width="5"
                  stroke-linecap="round"
                  stroke-linejoin="round"
                />
                <path d="M37 5 27 47" stroke="var(--accent)" stroke-width="5" stroke-linecap="round" />
              </svg>
              <h1>今天想做点什么？</h1>
            </div>
            <div v-if="queue.length" class="pending">
              <div v-for="item in queue" :key="item.id" class="row">
                <span>排队中</span
                ><span class="grow ellipsis" :title="item.message">{{ item.message }}</span>
                <button class="icon" title="取消排队" @click="dequeue(item.id)"><X /></button>
              </div>
            </div>
            <div v-if="info?.archived" class="archived row">
              此会话已归档<button class="outline" @click="update(current, { archived: 0 })">
                恢复会话
              </button>
            </div>
            <Composer
              v-else
              ref="composer"
              v-model:options="options"
              v-model:draft="draft"
              v-model:files="files"
              v-model:skill="skill"
              :settings="settings"
              :branch="git?.branch || ''"
              :running="running"
              :sending="sending"
              :home="!current"
              @send="send"
              @stop="respond()"
              @settings="openDialog('settings')"
              @project="openDialog('project')"
              @git="togglePanel('git')"
              @skills="openDialog('skills')"
            />
            <div v-if="!current" class="starters">
              <button
                v-for="s of starts"
                :key="s.mode"
                @click="
                  () => {
                    if (!draft) {
                      options.mode = s.mode
                      draft = s.prompt
                      composer?.focus()
                    } else toast('请先处理当前草稿')
                  }
                "
              >
                <component :is="s.icon" /><span
                  >{{ s.title }}<small>{{ s.text }}</small></span
                ><ArrowUpRight class="end" />
              </button>
            </div>
          </div>
        </section>
        <section v-show="panel" class="side-panel" :class="{ full }" :style="{ width: panelWidth + 'px' }">
          <div v-if="!full" class="drag-x" @pointerdown="resize"></div>
          <div class="panel-head row">
            <button :class="{ on: panel === 'files' }" @click="showPanel('files')">文件</button
            ><button :class="{ on: panel === 'git' }" @click="showPanel('git')">Git 变更</button>
            <div class="spacer"></div>
            <button v-if="!small" class="icon" title="切换面板大小" @click="expanded = !expanded">
              <Minimize2 v-if="expanded" /><Maximize2 v-else />
            </button>
            <button
              class="icon"
              title="关闭面板"
              @click="
                () => {
                  panel = ''
                  expanded = false
                }
              "
            >
              <X />
            </button>
          </div>
          <WorkspacePanel
            v-if="editorLoaded"
            v-show="panel === 'files'"
            :key="project"
            ref="editor"
            :root="project"
            :revision="revision"
            @attach="attach"
            @changed="changed"
            @dirty="dirty = $event"
          />
          <GitPanel
            v-if="panel === 'git'"
            :root="project"
            :revision="revision"
            :can-switch="!dirty && !threads.some((t) => busy(t.status))"
            @changed="changed"
            @open-file="openFile"
            @open-project="openProject"
          />
        </section>
      </div>
      <section v-if="termLoaded" v-show="term" class="term" :style="{ height: termHeight + 'px' }">
        <div class="drag-y" @pointerdown="resize($event, true)"></div>
        <TerminalPanel :key="project" :root="project" @changed="changed" />
        <button class="icon close-term" title="隐藏终端" @click="term = false"><X /></button>
      </section>
    </main>
    <Dialogs
      v-if="dialog"
      :key="dialog"
      v-model:options="options"
      v-model:theme="theme"
      :kind="dialog"
      :settings="settings"
      :selected="selected"
      @close="dialog = undefined"
      @refresh="refreshConfig"
      @open-project="openProject"
      @thread="select"
      @skill="
        ($event) => {
          skill = $event
          dialog = undefined
          composer?.focus()
        }
      "
      @update="update"
      @remove="remove"
    />
    <div v-if="notice && !dialog" role="status" class="toast">{{ notice }}</div>
  </div>
</template>
