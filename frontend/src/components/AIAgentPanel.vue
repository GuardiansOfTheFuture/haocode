<script setup lang="ts">
import { ref, nextTick } from 'vue'
import { marked } from 'marked'
import DiffView from './DiffView.vue'

marked.setOptions({ breaks: true, gfm: true })
function renderMarkdown(text: string): string {
  try { return marked.parse(text) as string } catch { return text }
}

const props = defineProps<{ model: string; wsConnected: boolean }>()
const emit = defineEmits<{
  'update:model': [v: string]
  status: [s: string]
  'open-file': [path: string]
}>()

interface Msg {
  role: 'user' | 'assistant' | 'tool' | 'diff' | 'error'
  content: string; name?: string; args?: Record<string, unknown>
  result?: string; original?: string; modified?: string
  filePath?: string; time?: string; collapsed?: boolean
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
  messages.value.push({ role: 'user', content: text, time: now() })
  scrollToBottom()
  isRunning.value = true
  emit('status', 'thinking')

  const originalFiles: Record<string, string> = {}
  const ws = new WebSocket(`ws://${window.location.host}/ws/chat`)
  ws.onopen = () => ws.send(JSON.stringify({ message: text }))

  ws.onmessage = (e) => {
    const data = JSON.parse(e.data)
    if (data.type === 'done') { isRunning.value = false; emit('status', 'idle'); ws.close(); scrollToBottom(); return }
    if (data.type === 'token') {
      const last = messages.value[messages.value.length - 1]
      if (last?.role === 'assistant') last.content += data.content
      else messages.value.push({ role: 'assistant', content: data.content, time: now() })
      scrollToBottom(); return
    }
    if (data.type === 'tool_start') {
      const existing = messages.value.findIndex(m => m.role === 'tool' && m.name === data.name && m.args?.path === data.args?.path)
      if (existing >= 0) { messages.value[existing].args = data.args; messages.value[existing].time = now() }
      else messages.value.push({ role: 'tool', content: '', name: data.name, args: data.args, collapsed: true, time: now() })
      scrollToBottom(); return
    }
    if (data.type === 'tool_end') {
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
          <div class="msg-user-bubble">{{ msg.content }}</div>
          <img src="/user.png" class="msg-avatar" />
        </div>

        <!-- Assistant -->
        <div v-else-if="msg.role === 'assistant'" class="msg-row msg-ai-row">
          <img src="/ai.png" class="msg-avatar" />
          <div class="msg-ai-bubble markdown-body" v-html="renderMarkdown(msg.content)"></div>
        </div>

        <!-- Tool -->
        <div v-else-if="msg.role === 'tool'" class="msg-row">
          <a-collapse :bordered="false" class="tool-collapse">
            <a-collapse-item :header="getFileName(msg.args?.path as string) || msg.name || ''">
              <template #extra>
                <a-badge v-if="msg.result" status="success" />
                <span style="font-size: 11px; color: #9BA3B5; margin-left: 8px">{{ msg.name }}</span>
              </template>
              <div v-if="msg.result" class="tool-preview">
                <div v-for="(line, li) in cleanContent(msg.result).split('\n')" :key="li" class="preview-line">
                  <span class="preview-num">{{ li + 1 }}</span>
                  <span class="preview-text">{{ line }}</span>
                </div>
              </div>
            </a-collapse-item>
          </a-collapse>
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
      <!-- Segmented capsule buttons (centered) -->
      <div class="toolbar-wrap">
        <div class="toolbar-pill">
          <button class="pill-btn" @click="input = 'Read and explain '">Read</button>
          <div class="pill-divider"></div>
          <button class="pill-btn" @click="input = 'Refactor '">Refactor</button>
          <div class="pill-divider"></div>
          <button class="pill-btn" @click="input = 'Fix bugs in '">Fix</button>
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
  flex: 1;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 10px;
  color: #9BA3B5;
  font-size: 13px;
  opacity: 0.6;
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

/* Tool collapse */
.tool-collapse { background: transparent; }
.tool-collapse :deep(.arco-collapse-item) { border: 1px solid #E8ECF0; border-radius: 10px; margin-bottom: 8px; background: rgba(255,255,255,0.7); }
.tool-collapse :deep(.arco-collapse-item-header) { background: transparent; border: none; font-size: 13px; }
.tool-collapse :deep(.arco-collapse-item-content) { background: transparent; border: none; padding: 0; }

.tool-preview { max-height: 200px; overflow-y: auto; background: #F7F9FC; border-radius: 6px; padding: 4px 0; }
.preview-line { display: flex; min-height: 20px; line-height: 20px; }
.preview-num { width: 36px; text-align: right; padding-right: 8px; color: #C4CAD4; font-size: 11px; user-select: none; flex-shrink: 0; border-right: 1px solid #E8ECF0; background: #F4F6FA; }
.preview-text { flex: 1; padding: 0 10px; font-family: 'JetBrains Mono', monospace; font-size: 12px; color: #2E3440; white-space: pre; }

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
