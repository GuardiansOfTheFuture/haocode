<script setup lang="ts">
import { ref, nextTick } from 'vue'
import {
  NButton, NIcon, NSelect, NInput, NScrollbar, NTag, NSpin, NText,
  NDivider, NPopover, NCollapse, NCollapseItem, NTooltip
} from 'naive-ui'
import {
  SendOutline, AddOutline, TrashOutline, DownloadOutline,
  ChevronDownOutline, ChevronUpOutline, BulbOutline,
  DocumentTextOutline, CreateOutline, CodeSlashOutline,
  GitCompareOutline, CheckmarkOutline, CloseOutline
} from '@vicons/ionicons5'
import DiffView from './DiffView.vue'

const props = defineProps<{ model: string; status: string; wsConnected: boolean }>()
const emit = defineEmits<{ 'update:model': [v: string]; 'update:status': [v: string]; status: [s: string] }>()

// Chat messages
interface ChatMsg {
  role: 'user' | 'assistant' | 'tool_call' | 'tool_result' | 'error' | 'diff'
  content: string
  name?: string
  args?: Record<string, unknown>
  original?: string
  modified?: string
  filePath?: string
  collapsed?: boolean
  time?: string
}

const messages = ref<ChatMsg[]>([])
const input = ref('')
const isRunning = ref(false)
const chatContainer = ref<HTMLDivElement>()

// Model options
const modelOptions = [
  { label: 'MiMo-v2.5-Pro', value: 'mimo-v2.5-pro' },
  { label: 'MiMo-v2.5', value: 'mimo-v2.5' },
  { label: 'GPT-4o', value: 'gpt-4o' },
  { label: 'Claude Sonnet', value: 'claude-sonnet-4-20250514' },
]

function scrollToBottom() {
  nextTick(() => {
    if (chatContainer.value) chatContainer.value.scrollTop = chatContainer.value.scrollHeight
  })
}

async function sendMessage() {
  const text = input.value.trim()
  if (!text || isRunning.value) return
  input.value = ''

  messages.value.push({ role: 'user', content: text, time: now() })
  scrollToBottom()

  isRunning.value = true
  emit('status', 'thinking')

  // Track original files for diff
  const originalFiles: Record<string, string> = {}

  // Create WebSocket connection
  const ws = new WebSocket(`ws://${window.location.host}/ws/chat`)

  ws.onopen = () => {
    ws.send(JSON.stringify({ message: text }))
  }

  ws.onmessage = (e) => {
    const data = JSON.parse(e.data)

    // Done
    if (data.type === 'done') {
      isRunning.value = false
      emit('status', 'ready')
      ws.close()
      scrollToBottom()
      return
    }

    // Streaming token
    if (data.type === 'token') {
      const last = messages.value[messages.value.length - 1]
      if (last && last.role === 'assistant') {
        last.content += data.content
      } else {
        messages.value.push({ role: 'assistant', content: data.content, time: now() })
      }
      scrollToBottom()
      return
    }

    // Thinking
    if (data.type === 'thinking') {
      const last = messages.value[messages.value.length - 1]
      if (last && last.role === 'assistant') {
        last.thinking = (last.thinking || '') + data.content
      }
      return
    }

    // Tool start
    if (data.type === 'tool_start') {
      messages.value.push({
        role: 'tool_call', content: '', name: data.name, args: data.args,
        collapsed: data.name === 'read_file', time: now()
      })
      scrollToBottom()
      return
    }

    // Tool end
    if (data.type === 'tool_end') {
      // Update the last tool_call message with result
      const lastTool = [...messages.value].reverse().find(m => m.role === 'tool_call' && m.name === data.name)
      if (lastTool) {
        lastTool.result = data.result
        lastTool.duration = data.duration
      }

      // Store original content for diff
      if (data.name === 'read_file') {
        const filePath = lastTool?.args?.path as string
        if (filePath) {
          originalFiles[filePath] = data.result
        }
      }

      scrollToBottom()
      return
    }

    // Diff
    if (data.type === 'diff') {
      messages.value.push({
        role: 'diff', content: '', name: 'diff',
        original: data.original, modified: data.modified,
        filePath: data.file, collapsed: false, time: now()
      })
      scrollToBottom()
      return
    }

    // Error
    if (data.type === 'error') {
      messages.value.push({
        role: 'error', content: data.message, time: now()
      })
      scrollToBottom()
      return
    }
  }

  ws.onclose = () => {
    setTimeout(() => {
      if (isRunning.value) {
        isRunning.value = false
        emit('status', 'ready')
      }
    }, 1000)
  }

  ws.onmessage = (e) => {
    const data = JSON.parse(e.data)

    if (data.type === 'status' && data.status === 'done') {
      // After AI finishes, create diffs for any modified files
      for (const [path, original] of Object.entries(originalFiles)) {
        if (original) {
          // Read current file to get modified version
          fetch(`/api/file?path=${encodeURIComponent(path)}`)
            .then(r => r.json())
            .then(fileData => {
              if (fileData.content && fileData.content !== original) {
                messages.value.push({
                  role: 'diff', content: '', name: 'read_file',
                  original: original, modified: fileData.content,
                  filePath: path, collapsed: false, time: now()
                })
                scrollToBottom()
              }
            })
        }
      }
      isRunning.value = false
      emit('status', 'ready')
      ws.close()
      scrollToBottom()
      return
    }

    // Streaming token
    if (data.type === 'token') {
      const last = messages.value[messages.value.length - 1]
      if (last && last.role === 'assistant') {
        last.content += data.content
      } else {
        messages.value.push({ role: 'assistant', content: data.content, time: now() })
      }
      scrollToBottom()
      return
    }

    if (data.type === 'tool_call') {
      if (data.name === 'read_file') {
        // Read tool - collapsed by default
        messages.value.push({
          role: 'tool_call', content: '', name: 'read_file', args: data.args,
          collapsed: true, time: now()
        })
      } else if (data.name === 'write_file') {
        messages.value.push({
          role: 'tool_call', content: '', name: 'write_file', args: data.args,
          collapsed: false, time: now()
        })
      }
    }

    if (data.type === 'tool_result') {
      if (data.name === 'read_file') {
        // Store original content for later diff
        const filePath = messages.value.find(m => m.role === 'tool_call' && m.name === 'read_file')?.args?.path as string
        if (filePath) {
          originalFiles[filePath] = data.content
        }
      }
    }

    scrollToBottom()
  }

  ws.onclose = () => {
    // Fallback if status:done wasn't received
    setTimeout(() => {
      if (isRunning.value) {
        isRunning.value = false
        emit('status', 'ready')
      }
    }, 1000)
  }
}

function now() {
  return new Date().toLocaleTimeString('zh-CN', { hour12: false })
}

function onKeydown(e: KeyboardEvent) {
  if (e.key === 'Enter' && !e.shiftKey) {
    e.preventDefault()
    sendMessage()
  }
}

function clearChat() {
  messages.value = []
}

async function applyDiff(msg: ChatMsg) {
  if (!msg.filePath || !msg.modified) return
  await fetch('/api/file', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ path: msg.filePath, content: msg.modified }),
  })
  msg.collapsed = true
}

function revertDiff(msg: ChatMsg) {
  if (msg.original) msg.modified = msg.original
}
</script>

<template>
  <div style="display: flex; flex-direction: column; height: 100%; overflow: hidden">
    <!-- Header: Session control -->
    <div style="height: 44px; background: #252526; border-bottom: 1px solid #2d2d2d; display: flex; align-items: center; padding: 0 12px; gap: 8px; flex-shrink: 0">
      <n-select
        :value="model"
        @update:value="emit('update:model', $event)"
        :options="modelOptions"
        size="tiny"
        style="width: 150px"
        :theme-overrides="{ peers: { InternalSelection: { border: '1px solid #404040' } } }"
      />
      <div style="flex: 1"></div>
      <n-tooltip trigger="hover">
        <template #trigger>
          <n-button text size="tiny" @click="clearChat">
            <template #icon><n-icon><TrashOutline /></n-icon></template>
          </n-button>
        </template>
        Clear chat
      </n-tooltip>
      <div style="display: flex; align-items: center; gap: 4px; font-size: 11px; color: #888">
        <div :style="{ width: '6px', height: '6px', borderRadius: '50%', background: wsConnected ? '#73c991' : '#f97583' }"></div>
        {{ wsConnected ? 'Online' : 'Offline' }}
      </div>
    </div>

    <!-- Chat messages -->
    <div ref="chatContainer" style="flex: 1; overflow-y: auto; padding: 12px; display: flex; flex-direction: column; gap: 8px">
      <div v-if="messages.length === 0" style="flex: 1; display: flex; align-items: center; justify-content: center; color: #666; font-size: 13px; text-align: center">
        <div>
          <svg width="48" height="48" fill="none" stroke="currentColor" stroke-width="1" viewBox="0 0 24 24" style="opacity: 0.3; margin-bottom: 12px"><path stroke-linecap="round" stroke-linejoin="round" d="M8 12h.01M12 12h.01M16 12h.01M21 12c0 4.418-4.03 8-9 8a9.863 9.863 0 01-4.255-.949L3 20l1.395-3.72C3.512 15.042 3 13.574 3 12c0-4.418 4.03-8 9-8s9 3.582 9 8z"/></svg>
          <p>Describe your code changes</p>
          <p style="font-size: 12px; color: #555; margin-top: 4px">AI will read, modify and show diffs</p>
        </div>
      </div>

      <!-- Messages -->
      <template v-for="(msg, i) in messages" :key="i">
        <!-- User message -->
        <div v-if="msg.role === 'user'" style="display: flex; justify-content: flex-end; gap: 8px">
          <div style="max-width: 85%; background: #0078d4; color: #fff; padding: 8px 12px; border-radius: 12px 12px 4px 12px; font-size: 13px; line-height: 1.5; white-space: pre-wrap">{{ msg.content }}</div>
        </div>

        <!-- Assistant message -->
        <div v-else-if="msg.role === 'assistant'" style="display: flex; gap: 8px">
          <div style="max-width: 85%; background: #2d2d2d; color: #e0e0e0; padding: 8px 12px; border-radius: 12px 12px 12px 4px; font-size: 13px; line-height: 1.5; white-space: pre-wrap">{{ msg.content }}</div>
        </div>

        <!-- Tool call (collapsed by default for Read) -->
        <div v-else-if="msg.role === 'tool_call'" style="margin-left: 8px">
          <div @click="msg.collapsed = !msg.collapsed"
            style="display: flex; align-items: center; gap: 6px; padding: 4px 8px; background: #252526; border-radius: 4px; cursor: pointer; font-size: 12px; border-left: 3px solid #586069"
            :style="{ borderLeftColor: msg.name === 'read_file' ? '#586069' : '#f0ad4e' }">
            <n-icon :size="12" :color="msg.name === 'read_file' ? '#8b949e' : '#f0ad4e'">
              <DocumentTextOutline v-if="msg.name === 'read_file'" />
              <CreateOutline v-else />
            </n-icon>
            <span :style="{ color: msg.name === 'read_file' ? '#8b949e' : '#f0ad4e' }">
              {{ msg.name === 'read_file' ? 'Read' : 'Edit' }}
            </span>
            <span style="color: #666; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; font-size: 11px">{{ msg.args?.path }}</span>
            <n-icon :size="10" style="margin-left: auto; color: #555">
              <component :is="msg.collapsed ? ChevronDownOutline : ChevronUpOutline" />
            </n-icon>
          </div>
        </div>

        <!-- Code Diff (expanded by default, prominent) -->
        <div v-else-if="msg.role === 'diff'" style="margin-left: 8px; border: 1px solid #2d2d2d; border-radius: 6px; overflow: hidden; border-left: 3px solid #007acc">
          <!-- Header -->
          <div @click="msg.collapsed = !msg.collapsed"
            style="display: flex; align-items: center; gap: 6px; padding: 6px 10px; background: #1a1a2e; cursor: pointer; font-size: 12px; border-bottom: 1px solid #2d2d2d">
            <n-icon :size="14" color="#3b82f6"><GitCompareOutline /></n-icon>
            <span style="color: #fff; font-weight: 600">Code Diff</span>
            <span style="color: #8b949e; margin-left: 4px; font-size: 11px">{{ msg.filePath }}</span>
            <n-icon :size="10" style="margin-left: auto; color: #666">
              <component :is="msg.collapsed ? ChevronDownOutline : ChevronUpOutline" />
            </n-icon>
          </div>

          <!-- Diff content -->
          <div v-if="!msg.collapsed" style="height: 300px">
            <DiffView
              :original="msg.original || ''"
              :modified="msg.modified || ''"
              @apply-all="applyDiff(msg)"
              @revert-all="revertDiff(msg)"
            />
          </div>

          <!-- Actions -->
          <div v-if="!msg.collapsed" style="display: flex; gap: 6px; padding: 6px 10px; background: #1a1a2e; border-top: 1px solid #2d2d2d">
            <n-button size="tiny" @click="revertDiff(msg)">
              <template #icon><n-icon><CloseOutline /></n-icon></template>
              Revert All
            </n-button>
            <n-button type="primary" size="tiny" @click="applyDiff(msg)">
              <template #icon><n-icon><CheckmarkOutline /></n-icon></template>
              Apply All
            </n-button>
          </div>
        </div>

        <!-- Error -->
        <div v-else-if="msg.role === 'error'" style="margin-left: 8px; padding: 6px 10px; background: #5a1d1d; border: 1px solid #e74c3c; border-radius: 4px; font-size: 12px; color: #e74c3c">
          {{ msg.content }}
        </div>
      </template>

      <!-- Loading -->
      <div v-if="isRunning" style="display: flex; gap: 8px; align-items: center; padding: 4px 0">
        <n-spin :size="14" />
        <span style="font-size: 12px; color: #888">Thinking...</span>
      </div>
    </div>

    <!-- Input area -->
    <div style="border-top: 1px solid #2d2d2d; padding: 10px 12px; background: #252526; flex-shrink: 0">
      <div style="display: flex; gap: 6px">
        <n-input
          v-model:value="input"
          @keydown="onKeydown"
          :disabled="isRunning"
          placeholder="Describe code changes... (Enter to send)"
          type="textarea"
          :rows="2"
          :autosize="{ minRows: 2, maxRows: 6 }"
          size="small"
        />
        <n-button type="primary" :disabled="isRunning || !input.trim()" @click="sendMessage" style="align-self: flex-end">
          <template #icon><n-icon><SendOutline /></n-icon></template>
        </n-button>
      </div>
      <div style="display: flex; gap: 6px; margin-top: 6px">
        <n-button size="tiny" quaternary @click="input = 'Read and explain '">
          <template #icon><n-icon :size="12"><DocumentTextOutline /></n-icon></template>
          Read
        </n-button>
        <n-button size="tiny" quaternary @click="input = 'Refactor '">
          <template #icon><n-icon :size="12"><CodeSlashOutline /></n-icon></template>
          Refactor
        </n-button>
        <n-button size="tiny" quaternary @click="input = 'Fix bugs in '">
          <template #icon><n-icon :size="12"><BulbOutline /></n-icon></template>
          Fix
        </n-button>
      </div>
    </div>
  </div>
</template>
