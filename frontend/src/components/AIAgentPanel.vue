<script setup lang="ts">
import { ref, computed, nextTick, onMounted, onUnmounted } from 'vue'
import { marked } from 'marked'
import DiffView from './DiffView.vue'

marked.setOptions({ breaks: true, gfm: true })
function renderMarkdown(text: string): string {
  try { return marked.parse(text) as string } catch { return text }
}

const props = defineProps<{
  model: string
  wsConnected: boolean
  activeFile?: string
  activeFileContent?: string
  selectionContext?: { filePath: string; startLine: number; endLine: number } | null
}>()
const emit = defineEmits<{
  'update:model': [v: string]
  status: [s: string]
  'open-file': [path: string]
  'clear-context': []
  'ppt-generated': [pptData: any]
}>()

const displayModel = computed(() => {
  const m = props.model
  if (!m) return ''
  return m.replace(/^mimo-/, 'MiMo-').replace(/^gpt-/, 'GPT-').replace(/^claude-/, 'Claude-').replace(/-/g, ' ')
})

// Context patterns
const IMPLICIT_FILE_PATTERNS = [
  /这个文件/, /此文件/, /当前文件/, /该文件/,
  /this\s+file/i, /current\s+file/i, /the\s+file/i,
  /给.{0,4}添加注释/, /给.{0,4}加注释/,
  /帮我.{0,6}一下/, /帮我.{0,6}(重构|修改|优化|修复)/,
  /read\s+(and\s+)?explain/i, /refactor\s+this/i, /fix\s+(bugs?\s+)?in/i,
  /add\s+comments?\s+to/i, /explain\s+this/i,
]
const IMPLICIT_SELECTION_PATTERNS = [
  /这个/, /这行/, /这段/, /这段代码/, /这几行/,
  /this\s+code/i, /this\s+line/i, /these\s+lines/i, /the\s+selection/i,
  /选中的/, /选中代码/, /选中行/,
]
function hasImplicitFileRef(text: string): boolean { return IMPLICIT_FILE_PATTERNS.some(p => p.test(text)) }
function hasImplicitSelectionRef(text: string): boolean { return IMPLICIT_SELECTION_PATTERNS.some(p => p.test(text)) }
function hasExplicitFileName(text: string, activeFileName: string): boolean {
  if (!activeFileName) return false
  const lower = text.toLowerCase()
  const name = activeFileName.toLowerCase()
  const filePattern = /[\w\-]+\.(py|js|ts|json|md|html|css|vue|txt|yaml|yml|toml|cfg|ini|sql|rs|go|sh|bat|xml)/gi
  const mentioned = lower.match(filePattern)
  if (!mentioned) return false
  return mentioned.some(f => f !== name)
}

// ---- 单一数据源：所有消息都在 messages 数组里 ----
interface Msg {
  role: 'user' | 'assistant' | 'tool' | 'diff' | 'error' | 'thinking' | 'ppt'
  content: string
  name?: string
  args?: Record<string, unknown>
  result?: string
  done?: boolean
  original?: string
  modified?: string
  filePath?: string
  time?: string
  collapsed?: boolean
  contextLabel?: string
  _showResult?: boolean
  pptData?: PPTData
}

interface PPTData {
  title?: string
  subtitle?: string
  slides_count?: number
  slides?: Array<{ index: number; title: string; content?: string[]; layout?: string; notes?: string; subtitle?: string }>
  success?: boolean
}

// 用于分组展示的结构
interface ToolGroup {
  type: 'tool-group'
  tools: Msg[]
  groupKey: number  // 第一个 tool 在 messages 中的索引，作为稳定标识
}

const messages = ref<Msg[]>([])
const input = ref('')
const isRunning = ref(false)
const chatContainer = ref<HTMLDivElement>()
const isFullscreen = ref(false)
const renderTick = ref(0)
// 用 Map 存储每个 tool group 的折叠状态，key = groupKey
const collapsedMap = ref(new Map<number, boolean>())
// 用 Map 存储每个工具调用的展开状态，key = "groupKey-index"
const toolExpandedMap = ref(new Map<string, boolean>())
// PPT 制作模式
const pptMode = ref(false)

// WebSocket 持久连接管理
const ws = ref<WebSocket | null>(null)
const reconnectTimer = ref<number | null>(null)
const isConnecting = ref(false)
const pendingMessage = ref<string | null>(null)

function connectWebSocket() {
  if (ws.value?.readyState === WebSocket.OPEN || isConnecting.value) return

  isConnecting.value = true
  // 自动检测协议（ws/wss）
  const proto = window.location.protocol === 'https:' ? 'wss:' : 'ws:'
  const socket = new WebSocket(`${proto}//${window.location.host}/ws/chat`)
  
  socket.onopen = () => {
    console.log('[WS] Connected')
    isConnecting.value = false
    if (reconnectTimer.value) {
      clearTimeout(reconnectTimer.value)
      reconnectTimer.value = null
    }
    // 发送待发送的消息
    if (pendingMessage.value) {
      socket.send(pendingMessage.value)
      pendingMessage.value = null
    }
  }
  
  socket.onclose = () => {
    console.log('[WS] Disconnected, will reconnect in 3s...')
    isConnecting.value = false
    ws.value = null
    // 自动重连
    if (!reconnectTimer.value) {
      reconnectTimer.value = window.setTimeout(() => {
        reconnectTimer.value = null
        connectWebSocket()
      }, 3000)
    }
  }
  
  socket.onerror = (err) => {
    console.error('[WS] Error:', err)
    socket.close()
  }
  
  socket.onmessage = (e) => {
    handleWebSocketMessage(e.data)
  }
  
  ws.value = socket
}

function handleWebSocketMessage(data: string) {
  try {
    const msg = JSON.parse(data)
    
    if (msg.type === 'done') {
      isRunning.value = false
      emit('status', 'idle')
      return
    }
    
    if (msg.type === 'token') {
      let last = messages.value[messages.value.length - 1]
      if (last?.role !== 'assistant') {
        messages.value.push({ role: 'assistant', content: '', time: now() })
        last = messages.value[messages.value.length - 1]
      }
      const newContent = last.content + msg.content
      last.content = newContent
      scrollIfNearBottom()
      return
    }
    
    if (msg.type === 'tool_start') {
      // PPT 相关工具不显示在聊天中（由 PPT 看板展示）
      const pptTools = ['generate_ppt', 'update_ppt_slide', 'add_ppt_slide', 'export_ppt']
      if (pptTools.includes(msg.name)) {
        // 标记为 PPT 工具调用，不添加到消息列表
        return
      }
      messages.value.push({
        role: 'tool',
        content: '',
        name: msg.name,
        args: msg.args,
        result: undefined,
        done: false,
        time: now(),
      })
      renderTick.value++
      scrollIfNearBottom()
      return
    }

    if (msg.type === 'tool_end') {
      // PPT 相关工具结果不显示在聊天中
      const pptTools = ['generate_ppt', 'update_ppt_slide', 'add_ppt_slide', 'export_ppt']
      if (pptTools.includes(msg.name)) {
        return
      }
      const idx = findLastUnfinishedToolIdx(msg.name)
      if (idx >= 0) {
        replaceMsg(idx, { result: msg.result, done: true })
      }
      if (msg.name === 'read_file') {
        const p = msg.args?.path as string
        if (p) originalFiles[p] = msg.result
      }
      renderTick.value++
      return
    }
    
    if (msg.type === 'diff') {
      if (!messages.value.find(m => m.role === 'diff' && m.filePath === msg.file))
        messages.value.push({ 
          role: 'diff', 
          content: '', 
          original: msg.original, 
          modified: msg.modified, 
          filePath: msg.file, 
          collapsed: false, 
          time: now() 
        })
      scrollIfNearBottom()
      return
    }
    
    if (msg.type === 'heartbeat') return
    
    if (msg.type === 'ppt_preview') {
      // 验证 PPT 数据完整性
      if (!msg.ppt || !msg.ppt.title) {
        console.warn('[WS] Invalid ppt_preview data:', msg)
        return
      }

      // 确保 slides_count 字段存在
      const pptData = {
        ...msg.ppt,
        slides_count: msg.ppt.slides_count || msg.ppt.slides?.length || 0
      }

      // 查找是否已存在 PPT 消息，如果有则替换
      const existingIdx = messages.value.findIndex(m => m.role === 'ppt')
      if (existingIdx >= 0) {
        messages.value[existingIdx].pptData = pptData
        messages.value[existingIdx].time = now()
      } else {
        messages.value.push({
          role: 'ppt',
          content: '',
          pptData: pptData,
          time: now()
        })
      }

      scrollIfNearBottom()
      // 通知父组件PPT已生成，打开PPT预览
      emit('ppt-generated', pptData)
      return
    }
    
    if (msg.type === 'error') {
      messages.value.push({ 
        role: 'error', 
        content: msg.message.replace(/Traceback.*$/s, '').trim() || msg.message, 
        time: now() 
      })
      scrollIfNearBottom()
    }
  } catch (err) {
    console.error('[WS] Parse error:', err)
  }
}

// 组件挂载时连接，卸载时断开
onMounted(() => {
  connectWebSocket()
})

onUnmounted(() => {
  if (reconnectTimer.value) {
    clearTimeout(reconnectTimer.value)
    reconnectTimer.value = null
  }
  if (ws.value) {
    ws.value.close()
    ws.value = null
  }
})

type DisplayItem = Msg | ToolGroup
function isToolGroup(x: DisplayItem): x is ToolGroup { return (x as any).type === 'tool-group' }

// 把连续的 tool 消息合并成一个 ToolGroup
const displayItems = computed<DisplayItem[]>(() => {
  void renderTick.value
  const src = messages.value
  const out: DisplayItem[] = []
  let i = 0
  while (i < src.length) {
    if (src[i].role === 'tool') {
      // 默认折叠工具组（节省上下文空间）
      const groupKey = i
      if (!collapsedMap.value.has(groupKey)) {
        collapsedMap.value.set(groupKey, true)
      }
      const tools: Msg[] = []
      while (i < src.length && src[i].role === 'tool') {
        tools.push(src[i])
        i++
      }
      out.push({ type: 'tool-group', tools, groupKey })
    } else {
      out.push(src[i])
      i++
    }
  }
  return out
})

function isGroupCollapsed(groupKey: number): boolean {
  return collapsedMap.value.get(groupKey) ?? false
}
function toggleGroup(groupKey: number) {
  const cur = collapsedMap.value.get(groupKey) ?? false
  collapsedMap.value.set(groupKey, !cur)
  renderTick.value++
}

// 工具展开状态管理 - 使用 Map 确保每个工具独立控制
function getToolExpandedKey(groupKey: number, toolIndex: number): string {
  return `${groupKey}-${toolIndex}`
}
function isToolExpanded(groupKey: number, toolIndex: number): boolean {
  return toolExpandedMap.value.get(getToolExpandedKey(groupKey, toolIndex)) ?? false
}
function toggleToolExpanded(groupKey: number, toolIndex: number) {
  const key = getToolExpandedKey(groupKey, toolIndex)
  const cur = toolExpandedMap.value.get(key) ?? false
  toolExpandedMap.value.set(key, !cur)
  renderTick.value++
}

function scrollToBottom() {
  nextTick(() => { if (chatContainer.value) chatContainer.value.scrollTop = chatContainer.value.scrollHeight })
}
function scrollIfNearBottom() {
  nextTick(() => {
    const el = chatContainer.value
    if (!el) return
    if (el.scrollHeight - el.scrollTop - el.clientHeight < 200) {
      el.scrollTop = el.scrollHeight
    }
  })
}
function now() { return new Date().toLocaleTimeString('zh-CN', { hour12: false }) }

// 用 splice 替换 messages 里的某一项，强制 Vue 检测到变化
function replaceMsg(idx: number, patch: Partial<Msg>) {
  const old = messages.value[idx]
  messages.value.splice(idx, 1, { ...old, ...patch })
}

function getToolDisplay(name: string | undefined, args?: Record<string, unknown>) {
  if (name === 'read_file') return { label: '读取文件', color: '#4caf50', icon: 'file', detail: args?.path as string || '' }
  if (name === 'write_file') return { label: '保存文件', color: '#2196f3', icon: 'edit', detail: args?.path as string || '' }
  if (name === 'list_directory') return { label: '查看目录', color: '#ff9800', icon: 'folder', detail: args?.path as string || '.' }
  if (name === 'search_files') return { label: '搜索文件', color: '#9c27b0', icon: 'search', detail: args?.pattern as string || '' }
  if (name === 'execute_command') return { label: '执行命令', color: '#f44336', icon: 'terminal', detail: args?.command as string || '' }
  return { label: name || '工具', color: '#607d8b', icon: 'other', detail: '' }
}

// 找到 messages 中最后一条 role=tool 且 name 匹配且 !done 的索引
function findLastUnfinishedToolIdx(name: string): number {
  for (let j = messages.value.length - 1; j >= 0; j--) {
    const m = messages.value[j]
    if (m.role === 'tool' && m.name === name && !m.done) return j
  }
  return -1
}

async function sendMessage() {
  let text = input.value.trim()
  if (!text || isRunning.value) return
  input.value = ''

  // PPT 模式下自动添加前缀
  if (pptMode.value) {
    text = `帮我制作PPT：${text}`
  }

  let contextLabel = pptMode.value ? 'PPT 制作' : ''
  if (!contextLabel && props.activeFile) {
    const fileName = getFileName(props.activeFile)
    const sel = props.selectionContext
    if (sel && sel.filePath === props.activeFile && sel.startLine !== sel.endLine) {
      contextLabel = `${fileName} (Lines ${sel.startLine}-${sel.endLine})`
    } else if (sel && sel.filePath === props.activeFile && sel.startLine === sel.endLine) {
      contextLabel = `${fileName} (Line ${sel.startLine})`
    } else {
      contextLabel = fileName
    }
  }

  messages.value.push({ role: 'user', content: text, time: now(), contextLabel: contextLabel || undefined })
  scrollToBottom()
  isRunning.value = true
  emit('status', 'thinking')

  let contextFile = '', contextContent = '', contextStartLine = 0, contextEndLine = 0, contextSelectedCode = ''
  if (props.activeFile && props.activeFileContent) {
    const activeFileName = getFileName(props.activeFile)
    const sel = props.selectionContext
    const shouldSendContext = hasImplicitFileRef(text) || hasImplicitSelectionRef(text) || (sel && sel.startLine !== sel.endLine)
    if (shouldSendContext && !hasExplicitFileName(text, activeFileName)) {
      contextFile = props.activeFile
      contextContent = props.activeFileContent
      if (sel && sel.filePath === props.activeFile) {
        contextStartLine = sel.startLine
        contextEndLine = sel.endLine
        const lines = props.activeFileContent.split('\n')
        contextSelectedCode = lines.slice(Math.max(0, sel.startLine - 1), Math.min(lines.length, sel.endLine)).join('\n')
      }
    }
  }

  const payload = JSON.stringify({ 
    message: text, 
    contextFile, 
    contextContent, 
    contextStartLine, 
    contextEndLine, 
    contextSelectedCode 
  })

  // 使用持久连接
  if (ws.value?.readyState === WebSocket.OPEN) {
    ws.value.send(payload)
  } else if (ws.value?.readyState === WebSocket.CONNECTING) {
    // 连接中，等待连接建立后发送
    pendingMessage.value = payload
  } else {
    // 连接断开，重新连接并发送
    pendingMessage.value = payload
    connectWebSocket()
  }
}

const originalFiles: Record<string, string> = {}

function onKeydown(e: KeyboardEvent) { if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); sendMessage() } }
async function applyDiff(msg: Msg) {
  if (!msg.filePath || !msg.modified) return
  try {
    const res = await fetch('/api/file', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ path: msg.filePath, content: msg.modified })
    })
    if (!res.ok) throw new Error(`HTTP ${res.status}`)
    msg.collapsed = true
  } catch (e) {
    console.error('应用 diff 失败:', e)
    alert('应用修改失败，请重试')
  }
}
function revertDiff(msg: Msg) { if (msg.original) msg.modified = msg.original }
function getFileName(path: string): string { return path ? path.split('/').pop() || path : '' }
function dismissContext() { emit('clear-context') }

// PPT 模式切换
function togglePPTMode() {
  pptMode.value = !pptMode.value
  if (pptMode.value) {
    // 开启 PPT 模式时，自动填充提示
    if (!input.value.trim()) {
      input.value = ''
    }
  }
}

// PPT 下载
async function downloadPPT() {
  try {
    const res = await fetch('/api/ppt/export', { method: 'POST' })
    if (!res.ok) throw new Error(`HTTP ${res.status}`)
    const data = await res.json()
    if (data.error) {
      alert(data.error)
      return
    }
    if (!data.download_url || !data.filename) {
      alert('导出失败：服务器返回数据不完整')
      return
    }
    const link = document.createElement('a')
    link.href = data.download_url
    link.download = data.filename
    document.body.appendChild(link)
    link.click()
    document.body.removeChild(link)
  } catch (e) {
    console.error('下载 PPT 失败:', e)
    alert('下载失败，请重试')
  }
}
</script>

<template>
  <div class="ai-panel" :class="{ fullscreen: isFullscreen }">
    <!-- Header -->
    <div class="ai-header">
      <div class="ai-header-left">
        <svg width="18" height="18" viewBox="0 0 20 20" fill="none">
          <circle cx="10" cy="10" r="8" stroke="#4caf50" stroke-width="1.2"/>
          <path d="M7 10c0-2 1.5-3 3-3s3 1 3 3-1.5 3-3 3" stroke="#81c784" stroke-width="1.2" stroke-linecap="round"/>
          <circle cx="10" cy="10" r="1.5" fill="#4caf50"/>
        </svg>
        <span class="ai-title">HaoCode</span>
        <span v-if="displayModel" class="ai-model">{{ displayModel }}</span>
        <span class="ai-dot" :class="wsConnected ? 'on' : 'off'"></span>
      </div>
      <button class="fullscreen-btn" @click="isFullscreen = !isFullscreen" :title="isFullscreen ? '退出全屏' : '全屏'">
        <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5">
          <path v-if="!isFullscreen" d="M8 3H5a2 2 0 00-2 2v3m18 0V5a2 2 0 00-2-2h-3m0 18h3a2 2 0 002-2v-3M3 16v3a2 2 0 002 2h3"/>
          <path v-else d="M8 3v3a2 2 0 01-2 2H3m18 0h-3a2 2 0 01-2-2V3m0 18v-3a2 2 0 012-2h3M3 16h3a2 2 0 012 2v3"/>
        </svg>
      </button>
    </div>

    <!-- Messages -->
    <div ref="chatContainer" class="ai-messages">
      <!-- Empty state -->
      <div v-if="messages.length === 0" class="ai-empty">
        <svg width="40" height="40" viewBox="0 0 24 24" fill="none" stroke="#4caf50" stroke-width="1" opacity="0.4">
          <path d="M21 15a2 2 0 01-2 2H7l-4 4V5a2 2 0 012-2h14a2 2 0 012 2z"/>
        </svg>
        <p>描述你想要的代码修改</p>
      </div>

      <template v-for="(item, i) in displayItems" :key="'d' + renderTick + '-' + i">
        <!-- User -->
        <div v-if="!isToolGroup(item) && item.role === 'user'" class="msg-row msg-user-row">
          <div class="msg-user-col">
            <div class="msg-user-bubble">{{ item.content }}</div>
            <div v-if="item.contextLabel" class="msg-context-hint">{{ item.contextLabel }}</div>
          </div>
          <img src="/user.png" class="msg-avatar" />
        </div>

        <!-- Tool Group — 外层包裹卡片 -->
        <div v-else-if="isToolGroup(item)" class="msg-row msg-tool-group-row">
          <div class="tool-group-outer">
            <!-- 外层：总览 + 整体折叠 -->
            <div class="tool-group-outer-header" @click="toggleGroup(item.groupKey)">
              <svg class="tool-group-chevron" :class="{ open: !isGroupCollapsed(item.groupKey) }" width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M9 5l7 7-7 7"/></svg>
              <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="var(--text-muted)" stroke-width="1.5"><path d="M14.7 6.3a1 1 0 000 1.4l1.6 1.6a1 1 0 001.4 0l3.77-3.77a6 6 0 01-7.94 7.94l-6.91 6.91a2.12 2.12 0 01-3-3l6.91-6.91a6 6 0 017.94-7.94l-3.76 3.76z"/></svg>
              <span class="tool-group-count">{{ item.tools.filter(t => t.done).length }}/{{ item.tools.length }} 个操作</span>
              <span class="tool-group-summary">{{ item.tools.map(t => getToolDisplay(t.name, t.args).label).join('、') }}</span>
              <span v-if="item.tools.some(t => !t.done)" class="tool-group-spinner">
                <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="#94bddb" stroke-width="2"><circle cx="12" cy="12" r="10" opacity="0.3"/><path d="M12 2a10 10 0 0110 10" stroke-linecap="round"><animateTransform attributeName="transform" type="rotate" from="0 12 12" to="360 12 12" dur="1s" repeatCount="indefinite"/></path></svg>
              </span>
              <span v-else class="tool-group-done">
                <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="#4ADE80" stroke-width="2"><path d="M20 6L9 17l-5-5" stroke-linecap="round" stroke-linejoin="round"/></svg>
              </span>
            </div>
            <!-- 内层：每个工具的详情 -->
            <div v-if="!isGroupCollapsed(item.groupKey)" class="tool-group-body">
              <div v-for="(tool, ti) in item.tools" :key="ti" class="tool-call-item">
                <div class="tool-call-header" @click="toggleToolExpanded(item.groupKey, ti)">
                  <span class="tool-call-icon" :style="{ color: getToolDisplay(tool.name, tool.args).color }">
                    <svg v-if="tool.name === 'read_file'" width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M14 2H6a2 2 0 00-2 2v16a2 2 0 002 2h12a2 2 0 002-2V8z"/><path d="M14 2v6h6"/></svg>
                    <svg v-else-if="tool.name === 'write_file'" width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M11 4H4a2 2 0 00-2 2v14a2 2 0 002 2h14a2 2 0 002-2v-7"/><path d="M18.5 2.5a2.121 2.121 0 013 3L12 15l-4 1 1-4 9.5-9.5z"/></svg>
                    <svg v-else-if="tool.name === 'execute_command'" width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><polyline points="4 17 10 11 4 5"/><line x1="12" y1="19" x2="20" y2="19"/></svg>
                    <svg v-else width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="11" cy="11" r="8"/><path d="M21 21l-4.35-4.35"/></svg>
                  </span>
                  <span class="tool-call-label" :style="{ color: getToolDisplay(tool.name, tool.args).color }">{{ getToolDisplay(tool.name, tool.args).label }}</span>
                  <span class="tool-call-detail">{{ getToolDisplay(tool.name, tool.args).detail }}</span>
                  <span class="tool-call-status">
                    <svg v-if="!tool.done" width="10" height="10" viewBox="0 0 24 24" fill="none" stroke="#94bddb" stroke-width="2"><circle cx="12" cy="12" r="10" opacity="0.3"/><path d="M12 2a10 10 0 0110 10" stroke-linecap="round"><animateTransform attributeName="transform" type="rotate" from="0 12 12" to="360 12 12" dur="1s" repeatCount="indefinite"/></path></svg>
                    <svg v-else width="10" height="10" viewBox="0 0 24 24" fill="none" stroke="#4ADE80" stroke-width="2"><path d="M20 6L9 17l-5-5" stroke-linecap="round" stroke-linejoin="round"/></svg>
                  </span>
                </div>
                <!-- execute_command: 点击展开命令和结果 -->
                <div v-if="tool.done && tool.name === 'execute_command' && tool.result && isToolExpanded(item.groupKey, ti)" class="tool-call-result">
                  <pre class="tool-cmd-code"><code>$ {{ tool.args?.command }}</code></pre>
                  <pre class="tool-cmd-output"><code>{{ tool.result }}</code></pre>
                </div>
                <!-- 其他工具: 点击展开结果 -->
                <div v-else-if="tool.done && tool.result && tool.name !== 'execute_command' && isToolExpanded(item.groupKey, ti)" class="tool-call-result">
                  <pre class="tool-result-content"><code>{{ tool.result }}</code></pre>
                </div>
              </div>
            </div>
          </div>
        </div>

        <!-- Assistant -->
        <div v-else-if="!isToolGroup(item) && item.role === 'assistant'" class="msg-row msg-ai-row">
          <img src="/ai.png" class="msg-avatar" />
          <div class="msg-ai-bubble markdown-body" v-html="renderMarkdown(item.content)"></div>
        </div>

        <!-- Diff -->
        <div v-else-if="!isToolGroup(item) && item.role === 'diff'" class="msg-row msg-diff-row">
          <a-card size="small" :bordered="true" class="diff-card-wrap" style="max-width: 90%;">
            <template #title>
              <div style="display: flex; align-items: center; gap: 8px">
                <span>代码对比</span>
                <a-tag size="small" color="arcoblue">{{ item.filePath }}</a-tag>
              </div>
            </template>
            <template #extra>
              <a-space>
                <a-button size="mini" @click="revertDiff(item)">撤销</a-button>
                <a-button type="primary" size="mini" @click="applyDiff(item)">应用</a-button>
              </a-space>
            </template>
            <DiffView :original="item.original || ''" :modified="item.modified || ''" :file-name="item.filePath || ''" />
          </a-card>
        </div>

        <!-- Error -->
        <div v-else-if="!isToolGroup(item) && item.role === 'error'" class="msg-row">
          <a-alert type="error" :content="item.content" show-icon />
        </div>

        <!-- PPT Preview Card -->
        <div v-else-if="!isToolGroup(item) && item.role === 'ppt'" class="msg-row msg-ppt-row">
          <img src="/ai.png" class="msg-avatar" />
          <div class="ppt-preview-card">
            <div class="ppt-card-header">
              <div class="ppt-icon-wrap">
                <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="url(#ppt-icon-grad)" stroke-width="2">
                  <defs>
                    <linearGradient id="ppt-icon-grad" x1="0%" y1="0%" x2="100%" y2="100%">
                      <stop offset="0%" stop-color="#667eea"/>
                      <stop offset="100%" stop-color="#764ba2"/>
                    </linearGradient>
                  </defs>
                  <rect x="2" y="3" width="20" height="14" rx="2" ry="2"/>
                  <line x1="8" y1="21" x2="16" y2="21"/>
                  <line x1="12" y1="17" x2="12" y2="21"/>
                </svg>
              </div>
              <div class="ppt-card-info">
                <h4>{{ item.pptData?.title || 'PPT 演示文稿' }}</h4>
                <span>{{ item.pptData?.slides_count || item.pptData?.slides?.length || 0 }} 页幻灯片</span>
              </div>
            </div>
            <div class="ppt-slides-grid">
              <div v-for="(slide, si) in item.pptData?.slides?.slice(0, 4)" :key="si" class="mini-slide" :class="{ 'is-cover': si === 0 || slide.layout === 'cover' }">
                <div v-if="si === 0 || slide.layout === 'cover'" class="mini-slide-cover">
                  <span>{{ slide.title }}</span>
                </div>
                <div v-else class="mini-slide-content">
                  <h5>{{ slide.title }}</h5>
                  <p v-for="(line, li) in slide.content?.slice(0, 2)" :key="li">{{ line.replace(/^[•\-\*]\s*/, '') }}</p>
                </div>
              </div>
            </div>
            <div class="ppt-card-actions">
              <button @click="downloadPPT()" class="btn-ppt-download">
                <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                  <path d="M21 15v4a2 2 0 01-2 2H5a2 2 0 01-2-2v-4"/>
                  <polyline points="7 10 12 15 17 10"/>
                  <line x1="12" y1="15" x2="12" y2="3"/>
                </svg>
                <span>下载 .pptx</span>
              </button>
            </div>
          </div>
        </div>
      </template>

      <!-- Loading — thinking indicator -->
      <div v-if="isRunning" class="msg-row msg-ai-row">
        <img src="/ai.png" class="msg-avatar" />
        <div class="thinking-indicator">
          <span class="thinking-dot"></span>
          <span class="thinking-dot"></span>
          <span class="thinking-dot"></span>
        </div>
      </div>
    </div>

    <!-- Input -->
    <div class="ai-input-area">
      <!-- Context indicator -->
      <div v-if="props.activeFile || props.selectionContext" class="context-indicator">
        <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M14 2H6a2 2 0 00-2 2v16a2 2 0 002 2h12a2 2 0 002-2V8z"/><path d="M14 2v6h6"/></svg>
        <span class="context-label">上下文:</span>
        <span v-if="props.selectionContext" class="context-file">
          {{ getFileName(props.selectionContext.filePath) }}
          <span v-if="props.selectionContext.startLine !== props.selectionContext.endLine" class="context-lines">({{ props.selectionContext.startLine }}-{{ props.selectionContext.endLine }})</span>
        </span>
        <span v-else-if="props.activeFile" class="context-file">{{ getFileName(props.activeFile) }}</span>
        <button class="context-dismiss" @click="dismissContext" title="移除上下文">
          <svg width="10" height="10" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round"><path d="M18 6L6 18M6 6l12 12"/></svg>
        </button>
      </div>

      <!-- Quick actions -->
      <div class="toolbar-wrap">
        <div class="toolbar-pill">
          <button class="pill-btn" :class="{ active: pptMode }" @click="togglePPTMode">
            <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
              <rect x="2" y="3" width="20" height="14" rx="2" ry="2"/>
              <line x1="8" y1="21" x2="16" y2="21"/>
              <line x1="12" y1="17" x2="12" y2="21"/>
            </svg>
            <span>PPT</span>
          </button>
          <div class="pill-divider"></div>
          <button class="pill-btn" @click="input = '读取并解释 '">
            <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="11" cy="11" r="8"/><path d="M21 21l-4.35-4.35"/></svg>
            <span>读取</span>
          </button>
          <div class="pill-divider"></div>
          <button class="pill-btn" @click="input = '重构 '">
            <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M1 4v6h6"/><path d="M23 20v-6h-6"/><path d="M20.49 9A9 9 0 005.64 5.64L1 10m22 4l-4.64 4.36A9 9 0 013.51 15"/></svg>
            <span>重构</span>
          </button>
          <div class="pill-divider"></div>
          <button class="pill-btn" @click="input = '修复 '">
            <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M14.7 6.3a1 1 0 000 1.4l1.6 1.6a1 1 0 001.4 0l3.77-3.77a6 6 0 01-7.94 7.94l-6.91 6.91a2.12 2.12 0 01-3-3l6.91-6.91a6 6 0 017.94-7.94l-3.76 3.76z"/></svg>
            <span>修复</span>
          </button>
        </div>
      </div>

      <!-- PPT Mode Indicator -->
      <div v-if="pptMode" class="ppt-mode-indicator">
        <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
          <rect x="2" y="3" width="20" height="14" rx="2" ry="2"/>
          <line x1="8" y1="21" x2="16" y2="21"/>
          <line x1="12" y1="17" x2="12" y2="21"/>
        </svg>
        <span>PPT 制作模式已开启</span>
        <button @click="pptMode = false" class="ppt-mode-close">
          <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
            <line x1="18" y1="6" x2="6" y2="18"/>
            <line x1="6" y1="6" x2="18" y2="18"/>
          </svg>
        </button>
      </div>

      <!-- Input + Send -->
      <div class="input-wrap" :class="{ 'ppt-active': pptMode }">
        <textarea 
          v-model="input" 
          @keydown="onKeydown" 
          :disabled="isRunning" 
          :placeholder="pptMode ? '描述你想要的 PPT，例如：关于AI技术发展趋势，专业风格...' : '描述你想要的代码修改...'" 
          rows="2" 
          class="input-textarea"
        ></textarea>
        <button class="send-btn" :disabled="isRunning || !input.trim()" @click="sendMessage">
          <svg v-if="!isRunning" width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
            <line x1="22" y1="2" x2="11" y2="13"/>
            <polygon points="22 2 15 22 11 13 2 9 22 2"/>
          </svg>
          <div v-else class="spinner"></div>
        </button>
      </div>
    </div>
  </div>
</template>

<style scoped>
/* Codex 风格 AI 对话面板 */
.ai-panel {
  width: 100%;
  height: 100%;
  display: flex;
  flex-direction: column;
  background: #FAFBFC;
  border-left: 1px solid #E5E7EB;
  border-radius: 0 16px 0 0;
  overflow: hidden;
  transition: all 0.3s cubic-bezier(0.4, 0, 0.2, 1);
}

.ai-panel.fullscreen {
  position: fixed;
  top: 0;
  left: 0;
  right: 0;
  bottom: 0;
  z-index: 1000;
  border-radius: 0;
}

/* Header - Codex 风格 */
.ai-header {
  height: 52px;
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 0 20px;
  background: rgba(255, 255, 255, 0.95);
  backdrop-filter: blur(12px);
  border-bottom: 1px solid #E5E7EB;
  flex-shrink: 0;
}

.ai-header-left {
  display: flex;
  align-items: center;
  gap: 12px;
}

.ai-title {
  font-size: 15px;
  font-weight: 700;
  color: #111827;
  letter-spacing: -0.3px;
}

.ai-model {
  font-size: 11px;
  font-weight: 500;
  color: #6B7280;
  padding: 3px 10px;
  background: #F3F4F6;
  border-radius: 20px;
  font-family: 'JetBrains Mono', monospace;
}

.ai-dot {
  width: 8px;
  height: 8px;
  border-radius: 50%;
  transition: all 0.2s;
}

.ai-dot.on {
  background: #10B981;
  box-shadow: 0 0 8px rgba(16, 185, 129, 0.4);
}

.ai-dot.off {
  background: #EF4444;
  box-shadow: 0 0 8px rgba(239, 68, 68, 0.3);
}

.fullscreen-btn {
  width: 32px;
  height: 32px;
  display: flex;
  align-items: center;
  justify-content: center;
  border: none;
  background: none;
  color: #9CA3AF;
  cursor: pointer;
  border-radius: 8px;
  transition: all 0.15s;
}

.fullscreen-btn:hover {
  background: #F3F4F6;
  color: #6B7280;
}

/* Messages - Codex 风格 */
.ai-messages {
  flex: 1;
  overflow-y: auto;
  overflow-x: hidden;
  padding: 24px 20px;
  display: flex;
  flex-direction: column;
  gap: 16px;
  min-height: 0;
  scroll-behavior: smooth;
}

.ai-messages::-webkit-scrollbar {
  width: 6px;
}

.ai-messages::-webkit-scrollbar-track {
  background: transparent;
}

.ai-messages::-webkit-scrollbar-thumb {
  background: #D1D5DB;
  border-radius: 3px;
}

.ai-messages::-webkit-scrollbar-thumb:hover {
  background: #9CA3AF;
}

.ai-empty {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 16px;
  color: #9CA3AF;
  font-size: 14px;
  padding: 60px 20px;
  margin: auto 0;
}

.ai-empty svg {
  opacity: 0.3;
}

/* Message rows */
.msg-row {
  display: flex;
  width: 100%;
  animation: fadeIn 0.3s ease;
}

@keyframes fadeIn {
  from { opacity: 0; transform: translateY(8px); }
  to { opacity: 1; transform: translateY(0); }
}

.msg-user-row {
  justify-content: flex-end;
  gap: 12px;
  padding: 0 8px;
}

.msg-ai-row {
  justify-content: flex-start;
  gap: 12px;
  padding: 0 8px;
}

/* Avatars - Codex 风格 */
.msg-avatar {
  width: 36px;
  height: 36px;
  border-radius: 50%;
  object-fit: cover;
  flex-shrink: 0;
  border: 2px solid #E5E7EB;
  box-shadow: 0 2px 4px rgba(0, 0, 0, 0.05);
  transition: transform 0.2s;
}

.msg-avatar:hover {
  transform: scale(1.05);
}

/* User bubble - Codex 渐变风格 */
.msg-user-col {
  width: fit-content;
  max-width: 75%;
}

.msg-user-bubble {
  width: fit-content;
  max-width: 100%;
  background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
  color: #FFFFFF;
  padding: 14px 18px;
  border-radius: 20px 20px 4px 20px;
  font-size: 14px;
  line-height: 1.6;
  white-space: pre-wrap;
  box-shadow: 0 4px 12px rgba(102, 126, 234, 0.3);
  transition: transform 0.2s, box-shadow 0.2s;
}

.msg-user-bubble:hover {
  transform: translateY(-1px);
  box-shadow: 0 6px 16px rgba(102, 126, 234, 0.4);
}

.msg-context-hint {
  font-size: 11px;
  color: #6B7280;
  padding: 4px 10px;
  margin-top: 6px;
  background: rgba(102, 126, 234, 0.1);
  border-radius: 6px;
  font-family: 'JetBrains Mono', monospace;
  display: inline-block;
}

/* AI bubble - Codex 简洁风格 */
.msg-ai-bubble {
  width: fit-content;
  max-width: 85%;
  background: #FFFFFF;
  color: #1F2937;
  padding: 16px 20px;
  border-radius: 4px 20px 20px 20px;
  font-size: 14px;
  line-height: 1.7;
  border: 1px solid #E5E7EB;
  box-shadow: 0 2px 8px rgba(0, 0, 0, 0.04);
  transition: box-shadow 0.2s;
}

.msg-ai-bubble:hover {
  box-shadow: 0 4px 12px rgba(0, 0, 0, 0.08);
}

/* Tool Group - Codex 胶囊风格 */
.msg-tool-group-row {
  justify-content: flex-start;
  padding: 0 8px 0 56px;
}

.tool-group-outer {
  width: 100%;
  max-width: 90%;
  background: #FFFFFF;
  border: 1px solid #E5E7EB;
  border-radius: 16px;
  overflow: hidden;
  box-shadow: 0 2px 8px rgba(0, 0, 0, 0.04);
  transition: box-shadow 0.2s;
}

.tool-group-outer:hover {
  box-shadow: 0 4px 12px rgba(0, 0, 0, 0.08);
}

.tool-group-outer-header {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 12px 16px;
  cursor: pointer;
  transition: background 0.15s;
  user-select: none;
}

.tool-group-outer-header:hover {
  background: #F9FAFB;
}

.tool-group-chevron {
  color: #9CA3AF;
  transition: transform 0.2s cubic-bezier(0.4, 0, 0.2, 1);
  flex-shrink: 0;
}

.tool-group-chevron.open {
  transform: rotate(90deg);
}

.tool-group-count {
  font-size: 12px;
  font-weight: 600;
  color: #6B7280;
  background: #F3F4F6;
  padding: 4px 12px;
  border-radius: 20px;
  font-family: 'JetBrains Mono', monospace;
}

.tool-group-summary {
  font-size: 12px;
  color: #9CA3AF;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.tool-group-spinner {
  display: flex;
  align-items: center;
  margin-left: auto;
}

.tool-group-done {
  display: flex;
  align-items: center;
  margin-left: auto;
}

.tool-group-body {
  border-top: 1px solid #F3F4F6;
  padding: 8px 16px;
}

/* Tool Call Item - Codex 风格 */
.tool-call-item {
  padding: 10px 4px;
  border-bottom: 1px solid #F9FAFB;
  transition: background 0.15s;
}

.tool-call-item:last-child {
  border-bottom: none;
}

.tool-call-item:hover {
  background: #F9FAFB;
  border-radius: 8px;
}

.tool-call-header {
  display: flex;
  align-items: center;
  gap: 10px;
  font-size: 13px;
  cursor: pointer;
  user-select: none;
  padding: 6px 8px;
  border-radius: 8px;
  transition: background 0.15s;
}

.tool-call-header:hover {
  background: #F3F4F6;
}

.tool-call-icon {
  display: flex;
  align-items: center;
  flex-shrink: 0;
  width: 20px;
  height: 20px;
}

.tool-call-label {
  font-weight: 600;
  flex-shrink: 0;
  font-size: 12px;
}

.tool-call-detail {
  color: #9CA3AF;
  font-size: 11px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  font-family: 'JetBrains Mono', monospace;
}

.tool-call-status {
  display: flex;
  align-items: center;
  margin-left: auto;
  flex-shrink: 0;
}

/* Tool Call Result - Codex 深色代码块 */
.tool-call-result {
  margin-top: 8px;
  padding-left: 28px;
}

.tool-cmd-label {
  font-size: 11px;
  color: #9CA3AF;
  margin-bottom: 6px;
  font-weight: 500;
}

.tool-cmd-code {
  background: #1E1E1E;
  color: #569CD6;
  padding: 12px 16px;
  border-radius: 12px 12px 0 0;
  font-family: 'JetBrains Mono', monospace;
  font-size: 13px;
  margin: 0;
  overflow-x: auto;
  border: 1px solid #333333;
  border-bottom: none;
}

.tool-cmd-code code {
  color: #569CD6;
}

.tool-cmd-output {
  background: #0D1117;
  color: #8B949E;
  padding: 12px 16px;
  border-radius: 0 0 12px 12px;
  font-family: 'JetBrains Mono', monospace;
  font-size: 12px;
  margin: 0;
  overflow-x: auto;
  max-height: 250px;
  white-space: pre-wrap;
  word-break: break-all;
  border: 1px solid #21262D;
  border-top: 1px solid #30363D;
}

.tool-result-toggle {
  display: flex;
  align-items: center;
  gap: 6px;
  font-size: 12px;
  color: #9CA3AF;
  cursor: pointer;
  padding: 4px 0;
}

.tool-result-toggle:hover {
  color: #6B7280;
}

.tool-result-toggle svg {
  transition: transform 0.2s cubic-bezier(0.4, 0, 0.2, 1);
}

.tool-result-toggle svg.open {
  transform: rotate(90deg);
}

.tool-result-content {
  background: #0D1117;
  color: #8B949E;
  padding: 12px 16px;
  border-radius: 12px;
  font-family: 'JetBrains Mono', monospace;
  font-size: 12px;
  margin: 8px 0 0 0;
  overflow-x: auto;
  max-height: 200px;
  white-space: pre-wrap;
  word-break: break-all;
  border: 1px solid #21262D;
}

/* Thinking indicator - Codex 优雅动画 */
.thinking-indicator {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 16px 20px;
  background: #FFFFFF;
  border: 1px solid #E5E7EB;
  border-radius: 4px 20px 20px 20px;
  box-shadow: 0 2px 8px rgba(0, 0, 0, 0.04);
}

.thinking-dot {
  width: 8px;
  height: 8px;
  border-radius: 50%;
  background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
  animation: codex-pulse 1.4s infinite ease-in-out;
}

.thinking-dot:nth-child(1) { animation-delay: 0s; }
.thinking-dot:nth-child(2) { animation-delay: 0.2s; }
.thinking-dot:nth-child(3) { animation-delay: 0.4s; }

@keyframes codex-pulse {
  0%, 80%, 100% {
    opacity: 0.3;
    transform: scale(0.8);
  }
  40% {
    opacity: 1;
    transform: scale(1);
  }
}

/* Markdown - Codex 深色代码风格 */
.markdown-body :deep(h1) {
  font-size: 20px;
  font-weight: 700;
  margin: 16px 0 8px;
  color: #111827;
  letter-spacing: -0.3px;
}

.markdown-body :deep(h2) {
  font-size: 18px;
  font-weight: 600;
  margin: 14px 0 6px;
  color: #1F2937;
}

.markdown-body :deep(h3) {
  font-size: 16px;
  font-weight: 600;
  margin: 12px 0 4px;
  color: #374151;
}

.markdown-body :deep(p) {
  margin: 8px 0;
  line-height: 1.7;
  color: #374151;
}

.markdown-body :deep(code) {
  background: #F3F4F6;
  color: #7C3AED;
  padding: 2px 6px;
  border-radius: 4px;
  font-family: 'JetBrains Mono', monospace;
  font-size: 13px;
  font-weight: 500;
}

.markdown-body :deep(pre) {
  background: #1E1E1E;
  border-radius: 12px;
  padding: 16px;
  margin: 12px 0;
  overflow-x: auto;
  border: 1px solid #333333;
}

.markdown-body :deep(pre code) {
  background: none;
  padding: 0;
  color: #D4D4D4;
  font-size: 13px;
  font-weight: 400;
}

.markdown-body :deep(ul),
.markdown-body :deep(ol) {
  padding-left: 24px;
  margin: 8px 0;
}

.markdown-body :deep(li) {
  margin: 4px 0;
  line-height: 1.7;
  color: #374151;
}

.markdown-body :deep(strong) {
  font-weight: 600;
  color: #111827;
}

.markdown-body :deep(table) {
  border-collapse: collapse;
  margin: 12px 0;
  width: 100%;
  font-size: 13px;
  border-radius: 8px;
  overflow: hidden;
  border: 1px solid #E5E7EB;
}

.markdown-body :deep(th),
.markdown-body :deep(td) {
  border: 1px solid #E5E7EB;
  padding: 10px 14px;
  text-align: left;
}

.markdown-body :deep(th) {
  background: #F9FAFB;
  font-weight: 600;
  color: #374151;
}

.markdown-body :deep(blockquote) {
  border-left: 4px solid #667eea;
  padding-left: 16px;
  margin: 12px 0;
  color: #6B7280;
  font-style: italic;
}

/* Input area - Codex 胶囊风格 */
.ai-input-area {
  flex-shrink: 0;
  padding: 16px 20px 20px;
  background: rgba(255, 255, 255, 0.95);
  backdrop-filter: blur(12px);
  border-top: 1px solid #E5E7EB;
  display: flex;
  flex-direction: column;
  gap: 12px;
  align-items: center;
}

/* Diff - Codex 风格 */
.msg-diff-row {
  justify-content: flex-start;
  padding: 0 8px 0 56px;
}

.diff-card-wrap {
  max-width: 95%;
  width: 100%;
  border-radius: 16px;
  overflow: hidden;
  border: 1px solid #E5E7EB;
  box-shadow: 0 2px 8px rgba(0, 0, 0, 0.04);
}

/* Error - Codex 风格 */
.error-bubble {
  background: #FEF2F2;
  border: 1px solid #FECACA;
  color: #DC2626;
  padding: 12px 16px;
  border-radius: 12px;
  font-size: 13px;
}

/* Context indicator - Codex 风格 */
.context-indicator {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 6px 12px;
  background: rgba(102, 126, 234, 0.08);
  border-radius: 10px;
  font-size: 12px;
  color: #6B7280;
  width: fit-content;
  max-width: 100%;
  border: 1px solid rgba(102, 126, 234, 0.15);
}

.context-indicator svg {
  flex-shrink: 0;
  color: #667eea;
}

.context-label {
  font-weight: 500;
  color: #9CA3AF;
}

.context-file {
  font-weight: 600;
  color: #667eea;
  font-family: 'JetBrains Mono', monospace;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.context-lines {
  font-weight: 500;
  color: #9CA3AF;
  margin-left: 4px;
}

.context-dismiss {
  display: flex;
  align-items: center;
  justify-content: center;
  width: 18px;
  height: 18px;
  border: none;
  background: none;
  color: #9CA3AF;
  cursor: pointer;
  border-radius: 50%;
  transition: all 0.15s;
  flex-shrink: 0;
  margin-left: 4px;
}

.context-dismiss:hover {
  background: rgba(102, 126, 234, 0.1);
  color: #667eea;
}

/* Toolbar - Codex 风格 */
.toolbar-wrap {
  display: flex;
  justify-content: center;
}

.toolbar-pill {
  display: inline-flex;
  align-items: center;
  background: #FFFFFF;
  border: 1px solid #E5E7EB;
  border-radius: 24px;
  overflow: hidden;
  box-shadow: 0 2px 8px rgba(0, 0, 0, 0.04);
}

.pill-btn {
  padding: 8px 20px;
  font-size: 13px;
  font-weight: 500;
  color: #6B7280;
  background: none;
  border: none;
  cursor: pointer;
  transition: all 0.15s;
  font-family: inherit;
  display: flex;
  align-items: center;
  gap: 8px;
}

.pill-btn:hover {
  background: rgba(102, 126, 234, 0.08);
  color: #667eea;
}

.pill-btn.active {
  background: linear-gradient(135deg, rgba(102, 126, 234, 0.15), rgba(118, 75, 162, 0.15));
  color: #667eea;
  font-weight: 600;
}

.pill-divider {
  width: 1px;
  height: 20px;
  background: #E5E7EB;
}

/* PPT Mode Indicator */
.ppt-mode-indicator {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 6px 12px;
  background: linear-gradient(135deg, rgba(102, 126, 234, 0.1), rgba(118, 75, 162, 0.1));
  border: 1px solid rgba(102, 126, 234, 0.2);
  border-radius: 8px;
  margin-bottom: 8px;
  font-size: 12px;
  color: #667eea;
  font-weight: 500;
}

.ppt-mode-close {
  margin-left: auto;
  width: 18px;
  height: 18px;
  display: flex;
  align-items: center;
  justify-content: center;
  background: none;
  border: none;
  color: #667eea;
  cursor: pointer;
  border-radius: 4px;
  opacity: 0.7;
}

.ppt-mode-close:hover {
  opacity: 1;
  background: rgba(102, 126, 234, 0.1);
}

/* Input - Codex 胶囊风格 */
.input-wrap {
  display: flex;
  gap: 12px;
  align-items: center;
  width: 100%;
  background: #FFFFFF;
  border: 2px solid #E5E7EB;
  border-radius: 28px;
  padding: 8px 12px;
  transition: all 0.2s cubic-bezier(0.4, 0, 0.2, 1);
  box-shadow: 0 2px 8px rgba(0, 0, 0, 0.04);
}

.input-wrap.ppt-active {
  border-color: #667eea;
  box-shadow: 0 0 0 4px rgba(102, 126, 234, 0.1);
}

.input-wrap:focus-within {
  border-color: #667eea;
  box-shadow: 0 0 0 4px rgba(102, 126, 234, 0.15), 0 4px 12px rgba(0, 0, 0, 0.08);
}

.input-textarea {
  flex: 1;
  padding: 8px 4px;
  background: transparent;
  border: none;
  font-size: 14px;
  color: #1F2937;
  resize: none;
  font-family: inherit;
  outline: none;
  line-height: 1.6;
}

.input-textarea::placeholder {
  color: #9CA3AF;
}

.send-btn {
  width: 44px;
  height: 44px;
  display: flex;
  align-items: center;
  justify-content: center;
  background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
  color: #FFFFFF;
  border: none;
  border-radius: 50%;
  font-size: 14px;
  font-weight: 600;
  cursor: pointer;
  transition: all 0.2s cubic-bezier(0.4, 0, 0.2, 1);
  flex-shrink: 0;
  font-family: inherit;
  box-shadow: 0 4px 12px rgba(102, 126, 234, 0.4);
}

.send-btn:hover {
  transform: scale(1.05);
  box-shadow: 0 6px 16px rgba(102, 126, 234, 0.5);
}

.send-btn:active {
  transform: scale(0.95);
}

.send-btn:disabled {
  opacity: 0.4;
  cursor: not-allowed;
  transform: none;
  box-shadow: none;
}

.send-btn svg {
  width: 20px;
  height: 20px;
}

/* PPT Preview Card */
.msg-ppt-row {
  justify-content: flex-start;
  gap: 12px;
  padding: 0 8px;
}

.ppt-preview-card {
  background: white;
  border: 1px solid #E5E7EB;
  border-radius: 16px;
  padding: 16px;
  max-width: 380px;
  box-shadow: 0 4px 12px rgba(0, 0, 0, 0.05);
  transition: all 0.2s;
}

.ppt-preview-card:hover {
  box-shadow: 0 8px 24px rgba(0, 0, 0, 0.1);
}

.ppt-card-header {
  display: flex;
  align-items: center;
  gap: 12px;
  margin-bottom: 14px;
}

.ppt-icon-wrap {
  width: 40px;
  height: 40px;
  display: flex;
  align-items: center;
  justify-content: center;
  background: linear-gradient(135deg, rgba(102, 126, 234, 0.1), rgba(118, 75, 162, 0.1));
  border-radius: 10px;
}

.ppt-card-info h4 {
  font-size: 14px;
  font-weight: 600;
  color: #1E293B;
  margin: 0 0 2px 0;
}

.ppt-card-info span {
  font-size: 12px;
  color: #94A3B8;
}

.ppt-slides-grid {
  display: grid;
  grid-template-columns: repeat(2, 1fr);
  gap: 8px;
  margin-bottom: 14px;
}

.mini-slide {
  aspect-ratio: 16 / 10;
  background: #F8FAFC;
  border: 1px solid #E5E7EB;
  border-radius: 8px;
  overflow: hidden;
}

.mini-slide-cover {
  background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
  color: white;
  height: 100%;
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 8px;
}

.mini-slide-cover span {
  font-size: 10px;
  font-weight: 600;
  text-align: center;
  line-height: 1.3;
}

.mini-slide-content {
  padding: 8px;
  height: 100%;
  overflow: hidden;
}

.mini-slide-content h5 {
  font-size: 9px;
  font-weight: 600;
  color: #1E293B;
  margin: 0 0 4px 0;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.mini-slide-content p {
  font-size: 7px;
  color: #64748B;
  margin: 0 0 2px 0;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.ppt-card-actions {
  display: flex;
  gap: 8px;
}

.btn-ppt-download {
  flex: 1;
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 6px;
  padding: 8px 12px;
  background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
  color: white;
  border: none;
  border-radius: 8px;
  font-size: 12px;
  font-weight: 500;
  cursor: pointer;
  transition: all 0.2s;
}

.btn-ppt-download:hover {
  transform: translateY(-1px);
  box-shadow: 0 4px 12px rgba(102, 126, 234, 0.4);
}
</style>
