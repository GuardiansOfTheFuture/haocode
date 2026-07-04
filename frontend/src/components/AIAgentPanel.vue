<script setup lang="ts">
import { ref, computed, nextTick } from 'vue'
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
}>()

const displayModel = computed(() => {
  const m = props.model
  if (!m) return ''
  return m
    .replace(/^mimo-/, 'MiMo-')
    .replace(/^gpt-/, 'GPT-')
    .replace(/^claude-/, 'Claude-')
    .replace(/-/g, ' ')
})

// Check if the user's message implicitly references the active file or selection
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

function hasImplicitFileRef(text: string): boolean {
  return IMPLICIT_FILE_PATTERNS.some(p => p.test(text))
}

function hasImplicitSelectionRef(text: string): boolean {
  return IMPLICIT_SELECTION_PATTERNS.some(p => p.test(text))
}

function hasExplicitFileName(text: string, activeFileName: string): boolean {
  if (!activeFileName) return false
  const lower = text.toLowerCase()
  const name = activeFileName.toLowerCase()
  // Check if the message already mentions a different specific filename
  const filePattern = /[\w\-]+\.(py|js|ts|json|md|html|css|vue|txt|yaml|yml|toml|cfg|ini|sql|rs|go|sh|bat|xml)/gi
  const mentioned = lower.match(filePattern)
  if (!mentioned) return false
  // If the only mentioned file is the active file, that's not "a different" file
  return mentioned.some(f => f !== name)
}

interface Msg {
  role: 'user' | 'assistant' | 'tool' | 'diff' | 'error'
  content: string; name?: string; args?: Record<string, unknown>
  result?: string; original?: string; modified?: string
  filePath?: string; time?: string; collapsed?: boolean
  contextLabel?: string
}

const messages = ref<Msg[]>([])
const input = ref('')
const isRunning = ref(false)
const chatContainer = ref<HTMLDivElement>()
const isFullscreen = ref(false)

function scrollToBottom() {
  nextTick(() => { if (chatContainer.value) chatContainer.value.scrollTop = chatContainer.value.scrollHeight })
}
function now() { return new Date().toLocaleTimeString('zh-CN', { hour12: false }) }

async function sendMessage() {
  const text = input.value.trim()
  if (!text || isRunning.value) return
  input.value = ''

  // Build context label for display
  let contextLabel = ''
  if (props.activeFile) {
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

  // Determine context file to send
  let contextFile = ''
  let contextContent = ''
  let contextStartLine = 0
  let contextEndLine = 0
  let contextSelectedCode = ''

  if (props.activeFile && props.activeFileContent) {
    const activeFileName = getFileName(props.activeFile)
    const hasFileRef = hasImplicitFileRef(text)
    const hasSelectionRef = hasImplicitSelectionRef(text)
    const sel = props.selectionContext

    // Send context if: user references the file/selection, or has a selection active
    const shouldSendContext = hasFileRef || hasSelectionRef || (sel && sel.startLine !== sel.endLine)

    if (shouldSendContext && !hasExplicitFileName(text, activeFileName)) {
      contextFile = props.activeFile
      contextContent = props.activeFileContent

      // Include line range and selected code
      if (sel && sel.filePath === props.activeFile) {
        contextStartLine = sel.startLine
        contextEndLine = sel.endLine
        // Extract selected lines from content
        const lines = props.activeFileContent.split('\n')
        const start = Math.max(0, sel.startLine - 1)
        const end = Math.min(lines.length, sel.endLine)
        contextSelectedCode = lines.slice(start, end).join('\n')
      }
    }
  }

  const originalFiles: Record<string, string> = {}
  const ws = new WebSocket(`ws://${window.location.host}/ws/chat`)
  let assistantContent = '' // Track cumulative content to deduplicate

  ws.onopen = () => ws.send(JSON.stringify({
    message: text,
    contextFile,
    contextContent,
    contextStartLine,
    contextEndLine,
    contextSelectedCode,
  }))

  ws.onmessage = (e) => {
    const data = JSON.parse(e.data)
    if (data.type === 'done') { isRunning.value = false; emit('status', 'idle'); ws.close(); scrollToBottom(); return }
    if (data.type === 'token') {
      // Find or create the assistant message
      let last = messages.value[messages.value.length - 1]
      if (last?.role !== 'assistant') {
        messages.value.push({ role: 'assistant', content: '', time: now() })
        last = messages.value[messages.value.length - 1]
        assistantContent = ''
      }
      // Deduplicate: only append if this chunk extends the content
      const newContent = last.content + data.content
      if (newContent.length > assistantContent.length) {
        last.content = newContent
        assistantContent = newContent
      }
      scrollToBottom(); return
    }
    if (data.type === 'tool_start') {
      assistantContent = '' // Reset buffer when tools start
      const existing = messages.value.findIndex(m => m.role === 'tool' && m.name === data.name && m.args?.path === data.args?.path)
      if (existing >= 0) { messages.value[existing].args = data.args; messages.value[existing].time = now() }
      else messages.value.push({ role: 'tool', content: '', name: data.name, args: data.args, collapsed: true, time: now() })
      scrollToBottom(); return
    }
    if (data.type === 'tool_end') {
      assistantContent = '' // Reset buffer when tools end
      const last = [...messages.value].reverse().find(m => m.role === 'tool' && m.name === data.name)
      if (last) last.result = data.result
      if (data.name === 'read_file') { const p = last?.args?.path as string; if (p) originalFiles[p] = data.result }
      scrollToBottom(); return
    }
    if (data.type === 'diff') {
      if (!messages.value.find(m => m.role === 'diff' && m.filePath === data.file))
        messages.value.push({ role: 'diff', content: '', original: data.original, modified: data.modified, filePath: data.file, collapsed: false, time: now() })
      scrollToBottom(); return
    }
    if (data.type === 'error') {
      messages.value.push({ role: 'error', content: data.message.replace(/Traceback.*$/s, '').trim() || data.message, time: now() })
      scrollToBottom()
    }
  }
  ws.onclose = () => { setTimeout(() => { if (isRunning.value) { isRunning.value = false; emit('status', 'idle') } }, 1000) }
}

function onKeydown(e: KeyboardEvent) { if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); sendMessage() } }
async function applyDiff(msg: Msg) { if (!msg.filePath || !msg.modified) return; await fetch('/api/file', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ path: msg.filePath, content: msg.modified }) }); msg.collapsed = true }
function revertDiff(msg: Msg) { if (msg.original) msg.modified = msg.original }
function getFileName(path: string): string { return path ? path.split('/').pop() || path : '' }

// Context display
function dismissContext() {
  emit('clear-context')
}
function cleanContent(content: string): string {
  if (!content) return ''
  return content.replace(/tool_call_id=[^\s]+/g, '').replace(/name='[^']*'/g, '').replace(/\\n/g, '\n').split('\n').map(l => l.trimEnd()).join('\n').trim()
}
</script>

<template>
  <div class="ai-panel" :class="{ fullscreen: isFullscreen }">
    <!-- Header -->
    <div class="ai-header">
      <div class="ai-header-left">
        <svg width="18" height="18" viewBox="0 0 20 20" fill="none">
          <circle cx="10" cy="10" r="8" stroke="#94bddb" stroke-width="1.2"/>
          <path d="M7 10c0-2 1.5-3 3-3s3 1 3 3-1.5 3-3 3" stroke="#D8C8E8" stroke-width="1.2" stroke-linecap="round"/>
          <circle cx="10" cy="10" r="1.5" fill="#94bddb"/>
        </svg>
        <span class="ai-title">Agent</span>
        <span v-if="displayModel" class="ai-model">{{ displayModel }}</span>
        <span class="ai-dot" :class="wsConnected ? 'on' : 'off'"></span>
      </div>
      <button class="fullscreen-btn" @click="isFullscreen = !isFullscreen" :title="isFullscreen ? 'Exit' : 'Fullscreen'">
        <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5">
          <path v-if="!isFullscreen" d="M8 3H5a2 2 0 00-2 2v3m18 0V5a2 2 0 00-2-2h-3m0 18h3a2 2 0 002-2v-3M3 16v3a2 2 0 002 2h3"/>
          <path v-else d="M8 3v3a2 2 0 01-2 2H3m18 0h-3a2 2 0 01-2-2V3m0 18v-3a2 2 0 012-2h3M3 16h3a2 2 0 012 2v3"/>
        </svg>
      </button>
    </div>

    <!-- Messages (scrollable) -->
    <div ref="chatContainer" class="ai-messages">
      <!-- Empty state -->
      <div v-if="messages.length === 0" class="ai-empty">
        <svg width="40" height="40" viewBox="0 0 24 24" fill="none" stroke="#D8DEE6" stroke-width="1">
          <path d="M21 15a2 2 0 01-2 2H7l-4 4V5a2 2 0 012-2h14a2 2 0 012 2z"/>
        </svg>
        <p>Describe your code changes</p>
      </div>

      <template v-for="(msg, i) in messages" :key="i">
        <!-- User -->
        <div v-if="msg.role === 'user'" class="msg-row msg-user-row">
          <div class="msg-user-col">
            <div class="msg-user-bubble">{{ msg.content }}</div>
            <div v-if="msg.contextLabel" class="msg-context-hint">📎 {{ msg.contextLabel }}</div>
          </div>
          <img src="/user.png" class="msg-avatar" />
        </div>

        <!-- Assistant -->
        <div v-else-if="msg.role === 'assistant'" class="msg-row msg-ai-row">
          <img src="/ai.png" class="msg-avatar" />
          <div class="msg-ai-bubble markdown-body" v-html="renderMarkdown(msg.content)"></div>
        </div>

        <!-- Tool -->
        <div v-else-if="msg.role === 'tool'" class="msg-row msg-tool-row">
          <div class="tool-container" :class="{ expanded: !msg.collapsed }" @click="msg.collapsed = !msg.collapsed">
            <div class="tool-header">
              <svg class="tool-arrow" :class="{ open: !msg.collapsed }" width="10" height="10" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
                <path d="M9 5l7 7-7 7"/>
              </svg>
              <span class="tool-name">{{ getFileName(msg.args?.path as string) || msg.name || '' }}</span>
              <span class="tool-type">{{ msg.name }}</span>
              <span class="tool-status" :class="{ done: msg.result }"></span>
            </div>
            <div v-if="!msg.collapsed && msg.result" class="tool-body">
              <div class="tool-preview">
                <div v-for="(line, li) in cleanContent(msg.result).split('\n')" :key="li" class="preview-line">
                  <span class="preview-num">{{ li + 1 }}</span>
                  <span class="preview-text">{{ line }}</span>
                </div>
              </div>
            </div>
          </div>
        </div>

        <!-- Diff -->
        <div v-else-if="msg.role === 'diff'" class="msg-row">
          <a-card size="small" :bordered="true" class="diff-card-wrap">
            <template #title>
              <div style="display: flex; align-items: center; gap: 8px">
                <span>Code Diff</span>
                <a-tag size="small" color="arcoblue">{{ msg.filePath }}</a-tag>
              </div>
            </template>
            <template #extra>
              <a-space>
                <a-button size="mini" @click="revertDiff(msg)">Revert</a-button>
                <a-button type="primary" size="mini" @click="applyDiff(msg)">Apply</a-button>
              </a-space>
            </template>
            <DiffView :original="msg.original || ''" :modified="msg.modified || ''" :file-name="msg.filePath || ''" />
          </a-card>
        </div>

        <!-- Error -->
        <div v-else-if="msg.role === 'error'" class="msg-row">
          <a-alert type="error" :content="msg.content" show-icon />
        </div>
      </template>

      <!-- Loading -->
      <div v-if="isRunning" class="msg-row">
        <a-spin dot />
      </div>
    </div>

    <!-- Input (fixed at bottom) -->
    <div class="ai-input-area">
      <!-- Context indicator -->
      <div v-if="props.activeFile || props.selectionContext" class="context-indicator">
        <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
          <path d="M14 2H6a2 2 0 00-2 2v16a2 2 0 002 2h12a2 2 0 002-2V8z"/><path d="M14 2v6h6"/>
        </svg>
        <span class="context-label">Context:</span>
        <span v-if="props.selectionContext" class="context-file">
          {{ getFileName(props.selectionContext.filePath) }}
          <span v-if="props.selectionContext.startLine !== props.selectionContext.endLine" class="context-lines">
            ({{ props.selectionContext.startLine }}-{{ props.selectionContext.endLine }})
          </span>
        </span>
        <span v-else-if="props.activeFile" class="context-file">
          {{ getFileName(props.activeFile) }}
        </span>
        <button class="context-dismiss" @click="dismissContext" title="Remove from context">
          <svg width="10" height="10" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round">
            <path d="M18 6L6 18M6 6l12 12"/>
          </svg>
        </button>
      </div>

      <!-- Segmented capsule buttons (centered) -->
      <div class="toolbar-wrap">
        <div class="toolbar-pill">
          <button class="pill-btn" @click="input = 'Read and explain '">
            <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
              <circle cx="11" cy="11" r="8"/><path d="M21 21l-4.35-4.35"/>
            </svg>
            <span>Read</span>
          </button>
          <div class="pill-divider"></div>
          <button class="pill-btn" @click="input = 'Refactor '">
            <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
              <path d="M1 4v6h6"/><path d="M23 20v-6h-6"/><path d="M20.49 9A9 9 0 005.64 5.64L1 10m22 4l-4.64 4.36A9 9 0 013.51 15"/>
            </svg>
            <span>Refactor</span>
          </button>
          <div class="pill-divider"></div>
          <button class="pill-btn" @click="input = 'Fix bugs in '">
            <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
              <path d="M14.7 6.3a1 1 0 000 1.4l1.6 1.6a1 1 0 001.4 0l3.77-3.77a6 6 0 01-7.94 7.94l-6.91 6.91a2.12 2.12 0 01-3-3l6.91-6.91a6 6 0 017.94-7.94l-3.76 3.76z"/>
            </svg>
            <span>Fix</span>
          </button>
        </div>
      </div>

      <!-- Input + Send (aligned center axis) -->
      <div class="input-wrap">
        <div class="input-field">
          <textarea
            v-model="input"
            @keydown="onKeydown"
            :disabled="isRunning"
            placeholder="Describe code changes..."
            rows="2"
            class="input-textarea"
          ></textarea>
        </div>
        <button
          class="send-btn"
          :disabled="isRunning || !input.trim()"
          @click="sendMessage"
        >
          Send
        </button>
      </div>
    </div>
  </div>
</template>

<style scoped>
.ai-panel {
  width: 100%;
  height: 100%;
  display: flex;
  flex-direction: column;
  background: #FFFFFF;
  border-left: 1px solid #E8ECF0;
  border-radius: 0 14px 0 0;
  overflow: hidden;
  transition: all 0.3s ease;
}

.ai-panel.fullscreen {
  position: fixed;
  top: 0; left: 0; right: 0; bottom: 0;
  z-index: 1000;
  border-radius: 0;
}

/* Header */
.ai-header {
  height: 44px;
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 0 14px;
  background: #F7F9FC;
  border-bottom: 1px solid #E8ECF0;
  flex-shrink: 0;
}

.ai-header-left {
  display: flex;
  align-items: center;
  gap: 8px;
}

.ai-title { font-size: 13px; font-weight: 600; color: #2E3440; }
.ai-model {
  font-size: 11px;
  font-weight: 500;
  color: #9BA3B5;
  padding: 1px 6px;
  background: rgba(148, 189, 219, 0.1);
  border-radius: 4px;
  font-family: 'JetBrains Mono', monospace;
}
.ai-dot { width: 7px; height: 7px; border-radius: 50%; }
.ai-dot.on { background: #4ADE80; box-shadow: 0 0 6px rgba(74,222,128,0.3); }
.ai-dot.off { background: #F87171; }

.fullscreen-btn {
  width: 28px; height: 28px;
  display: flex; align-items: center; justify-content: center;
  border: none; background: none; color: #9BA3B5;
  cursor: pointer; border-radius: 6px; transition: all 0.15s;
}
.fullscreen-btn:hover { background: rgba(148,189,219,0.12); color: #6D7588; }

/* Messages */
.ai-messages {
  flex: 1;
  overflow-y: auto;
  padding: 16px;
  display: flex;
  flex-direction: column;
  gap: 12px;
  min-height: 0;
}

.ai-empty {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 10px;
  color: #9BA3B5;
  font-size: 13px;
  opacity: 0.6;
  padding: 40px 16px;
  margin: auto 0;
}

/* Message rows */
.msg-row { display: flex; }
.msg-user-row { justify-content: flex-end; gap: 10px; }
.msg-ai-row { justify-content: flex-start; gap: 10px; }

/* Avatars */
.msg-avatar {
  width: 36px;
  height: 36px;
  border-radius: 50%;
  object-fit: cover;
  flex-shrink: 0;
  border: 2px solid #E8ECF0;
}

/* User bubble */
.msg-user-bubble {
  max-width: 80%;
  background: #E8F4F8;
  color: #2E3440;
  padding: 10px 14px;
  border-radius: 10px;
  font-size: 13px;
  line-height: 1.65;
  white-space: pre-wrap;
  border: 1px solid #D0E8F0;
}

.msg-user-col {
  display: flex;
  flex-direction: column;
  align-items: flex-end;
  gap: 4px;
}

.msg-context-hint {
  font-size: 11px;
  color: #9BA3B5;
  padding: 2px 8px;
  background: rgba(155, 163, 181, 0.08);
  border-radius: 4px;
  font-family: 'JetBrains Mono', monospace;
}

/* AI bubble */
.msg-ai-bubble {
  max-width: 80%;
  background: #FFFFFF;
  color: #2E3440;
  padding: 10px 14px;
  border-radius: 10px;
  font-size: 13px;
  line-height: 1.65;
  border: 1px solid #E8ECF0;
}

/* Markdown */
.markdown-body :deep(h1) { font-size: 16px; font-weight: 600; margin: 8px 0 4px; }
.markdown-body :deep(h2) { font-size: 14px; font-weight: 600; margin: 8px 0 4px; }
.markdown-body :deep(p) { margin: 4px 0; }
.markdown-body :deep(code) { background: #F4F6FA; color: #5E81AC; padding: 1px 5px; border-radius: 4px; font-family: 'JetBrains Mono', monospace; font-size: 12px; }
.markdown-body :deep(pre) { background: #F7F9FC; border: 1px solid #E8ECF0; border-radius: 8px; padding: 10px; margin: 8px 0; overflow-x: auto; }
.markdown-body :deep(pre code) { background: none; padding: 0; color: #2E3440; }
.markdown-body :deep(ul), .markdown-body :deep(ol) { padding-left: 20px; margin: 4px 0; }
.markdown-body :deep(table) { border-collapse: collapse; margin: 8px 0; width: 100%; font-size: 12px; }
.markdown-body :deep(th), .markdown-body :deep(td) { border: 1px solid #E8ECF0; padding: 6px 10px; }
.markdown-body :deep(th) { background: #F7F9FC; font-weight: 600; }

/* Tool containers */
.msg-tool-row { justify-content: flex-start; }

.tool-container {
  width: 100%;
  max-width: 90%;
  background: #F5F5F5;
  border: 1px solid #E0E0E0;
  border-radius: 8px;
  overflow: hidden;
  cursor: pointer;
  transition: background 0.1s;
}

.tool-container:hover {
  background: #EFEFEF;
}

.tool-header {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 8px 12px;
  min-height: 32px;
}

.tool-arrow {
  flex-shrink: 0;
  color: #9BA3B5;
  transition: transform 0.15s;
}

.tool-arrow.open {
  transform: rotate(90deg);
}

.tool-name {
  font-size: 12px;
  font-weight: 600;
  color: #2E3440;
  font-family: 'JetBrains Mono', monospace;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.tool-type {
  font-size: 11px;
  color: #9BA3B5;
  margin-left: auto;
  flex-shrink: 0;
}

.tool-status {
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: #D8DEE6;
  flex-shrink: 0;
}

.tool-status.done {
  background: #4ADE80;
  box-shadow: 0 0 4px rgba(74, 222, 128, 0.3);
}

.tool-body {
  border-top: 1px solid #E0E0E0;
}

.tool-preview {
  max-height: 300px;
  overflow-x: auto;
  overflow-y: auto;
  background: #FFFFFF;
  padding: 4px 0;
}

.preview-line { display: flex; min-height: 20px; line-height: 20px; }
.preview-num { width: 36px; text-align: right; padding-right: 8px; color: #C4CAD4; font-size: 11px; user-select: none; flex-shrink: 0; border-right: 1px solid #E8ECF0; background: #F8F8F8; }
.preview-text { flex: 1; min-width: 0; padding: 0 10px; font-family: 'JetBrains Mono', monospace; font-size: 12px; color: #2E3440; white-space: pre; }

/* Diff card */
.diff-card-wrap { border-radius: 10px; }

/* Input area - FIXED at bottom */
.ai-input-area {
  flex-shrink: 0;
  padding: 12px 16px 16px;
  background: rgba(247, 249, 252, 0.8);
  backdrop-filter: blur(8px);
  border-top: 1px solid #E8ECF0;
  display: flex;
  flex-direction: column;
  gap: 10px;
  align-items: center;
}

/* Context indicator */
.context-indicator {
  display: flex;
  align-items: center;
  gap: 6px;
  padding: 4px 10px;
  background: rgba(184, 212, 227, 0.12);
  border-radius: 8px;
  font-size: 11px;
  color: #6D7588;
  width: fit-content;
  max-width: 100%;
}

.context-indicator svg {
  flex-shrink: 0;
  color: #94bddb;
}

.context-label {
  font-weight: 500;
  color: #9BA3B5;
}

.context-file {
  font-weight: 600;
  color: #2E3440;
  font-family: 'JetBrains Mono', monospace;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.context-lines {
  font-weight: 500;
  color: #6D7588;
  margin-left: 2px;
}

.context-dismiss {
  display: flex;
  align-items: center;
  justify-content: center;
  width: 16px;
  height: 16px;
  border: none;
  background: none;
  color: #9BA3B5;
  cursor: pointer;
  border-radius: 4px;
  transition: all 0.15s;
  flex-shrink: 0;
  margin-left: 2px;
}

.context-dismiss:hover {
  background: rgba(148, 189, 219, 0.2);
  color: #6D7588;
}

/* Segmented capsule toolbar (centered) */
.toolbar-wrap {
  display: flex;
  justify-content: center;
}

.toolbar-pill {
  display: inline-flex;
  align-items: center;
  background: #FFFFFF;
  border: 1px solid #E8ECF0;
  border-radius: 20px;
  overflow: hidden;
  box-shadow: 0 1px 4px rgba(0,0,0,0.04);
}

.pill-btn {
  padding: 6px 16px;
  font-size: 12px;
  font-weight: 500;
  color: #6D7588;
  background: none;
  border: none;
  cursor: pointer;
  transition: all 0.15s;
  font-family: inherit;
}

.pill-btn:hover {
  background: rgba(148, 189, 219, 0.12);
  color: #2E3440;
}

.pill-divider {
  width: 1px;
  height: 16px;
  background: #E8ECF0;
}

/* Input + Send row (aligned center axis) */
.input-wrap {
  display: flex;
  gap: 10px;
  align-items: center;
  width: 100%;
}

.input-field {
  flex: 1;
  display: flex;
  align-items: center;
}

.input-textarea {
  width: 100%;
  padding: 10px 14px;
  background: rgba(255, 255, 255, 0.8);
  backdrop-filter: blur(6px);
  border: 1px solid #E8ECF0;
  border-radius: 16px;
  font-size: 13px;
  color: #2E3440;
  resize: none;
  font-family: inherit;
  outline: none;
  transition: border-color 0.15s, box-shadow 0.15s;
  line-height: 1.5;
  box-shadow: inset 0 1px 3px rgba(0,0,0,0.03);
}

.input-textarea:focus {
  border-color: #B8D4E3;
  box-shadow: 0 0 0 2px rgba(184, 212, 227, 0.15);
}

.input-textarea::placeholder {
  color: #9BA3B5;
}

/* Send button (soft capsule, no blue border) */
.send-btn {
  width: 64px;
  height: 38px;
  display: flex;
  align-items: center;
  justify-content: center;
  background: #B8D4E3;
  color: #FFFFFF;
  border: none;
  border-radius: 19px;
  font-size: 13px;
  font-weight: 600;
  cursor: pointer;
  transition: all 0.15s;
  flex-shrink: 0;
  box-shadow: 0 2px 6px rgba(184, 212, 227, 0.25);
  font-family: inherit;
}

.send-btn:hover {
  background: #9FC5DA;
  box-shadow: 0 2px 8px rgba(184, 212, 227, 0.35);
}

.send-btn:disabled {
  opacity: 0.4;
  cursor: not-allowed;
  box-shadow: none;
}
</style>
