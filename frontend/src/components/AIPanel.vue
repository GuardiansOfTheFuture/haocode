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

  let currentDiff: ChatMsg | null = null

  const ws = new WebSocket(`ws://${window.location.host}/ws/chat`)
  ws.onopen = () => ws.send(JSON.stringify({ message: text }))

  ws.onmessage = (e) => {
    const data = JSON.parse(e.data)

    if (data.type === 'status' && data.status === 'done') {
      isRunning.value = false
      emit('status', 'ready')
      ws.close()
      scrollToBottom()
      return
    }

    if (data.type === 'tool_call') {
      if (data.name === 'read_file') {
        messages.value.push({
          role: 'tool_call', content: '', name: 'read_file', args: data.args,
          collapsed: false, time: now()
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
        // Create diff entry
        currentDiff = {
          role: 'diff', content: '', name: 'read_file',
          original: data.content, modified: data.content,
          filePath: messages.value.find(m => m.role === 'tool_call' && m.name === 'read_file')?.args?.path as string || '',
          collapsed: false, time: now()
        }
        messages.value.push(currentDiff)
      }
    }

    if (data.type === 'assistant') {
      messages.value.push({ role: 'assistant', content: data.content, time: now() })
    }

    scrollToBottom()
  }

  ws.onclose = () => { isRunning.value = false; emit('status', 'ready') }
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

        <!-- Tool call -->
        <div v-else-if="msg.role === 'tool_call'" style="margin-left: 8px">
          <div @click="msg.collapsed = !msg.collapsed"
            style="display: flex; align-items: center; gap: 6px; padding: 4px 8px; background: #252526; border-radius: 4px; cursor: pointer; font-size: 12px; border-left: 3px solid #f0ad4e">
            <n-icon :size="12" color="#f0ad4e"><CreateOutline /></n-icon>
            <span style="color: #f0ad4f">{{ msg.name === 'read_file' ? 'Read' : 'Edit' }}</span>
            <span style="color: #888; overflow: hidden; text-overflow: ellipsis; white-space: nowrap">{{ msg.args?.path }}</span>
            <n-icon :size="10" style="margin-left: auto; color: #666">
              <component :is="msg.collapsed ? ChevronDownOutline : ChevronUpOutline" />
            </n-icon>
          </div>
        </div>

        <!-- Diff view (inline in chat) -->
        <div v-else-if="msg.role === 'diff'" style="margin-left: 8px; border: 1px solid #2d2d2d; border-radius: 6px; overflow: hidden">
          <!-- Header -->
          <div @click="msg.collapsed = !msg.collapsed"
            style="display: flex; align-items: center; gap: 6px; padding: 6px 10px; background: #252526; cursor: pointer; font-size: 12px; border-bottom: 1px solid #2d2d2d">
            <n-icon :size="14" color="#c09553"><GitCompareOutline /></n-icon>
            <span style="color: #fff; font-weight: 500">Code Diff</span>
            <span style="color: #888; margin-left: 4px">{{ msg.filePath }}</span>
            <n-icon :size="10" style="margin-left: auto; color: #666">
              <component :is="msg.collapsed ? ChevronDownOutline : ChevronUpOutline" />
            </n-icon>
          </div>

          <!-- Diff content -->
          <div v-if="!msg.collapsed" style="height: 250px">
            <DiffView :original="msg.original || ''" :modified="msg.modified || ''" />
          </div>

          <!-- Actions -->
          <div v-if="!msg.collapsed" style="display: flex; gap: 6px; padding: 6px 10px; background: #252526; border-top: 1px solid #2d2d2d">
            <n-button size="tiny" @click="revertDiff(msg)">Revert</n-button>
            <n-button type="primary" size="tiny" @click="applyDiff(msg)">
              <template #icon><n-icon><CheckmarkOutline /></n-icon></template>
              Apply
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
