<script setup lang="ts">
import { ref, nextTick } from 'vue'
import {
  NButton, NIcon, NSelect, NInput, NTag, NSpin, NText,
  NTooltip, NCollapse, NCollapseItem, NEmpty, NScrollbar
} from 'naive-ui'
import {
  SendOutline, TrashOutline, BulbOutline,
  DocumentTextOutline, CreateOutline,
  GitCompareOutline, CheckmarkOutline, CloseOutline,
  ChevronDownOutline, ChevronUpOutline
} from '@vicons/ionicons5'
import DiffView from './DiffView.vue'

const props = defineProps<{ model: string; status: string; wsConnected: boolean }>()
const emit = defineEmits<{ 'update:model': [v: string]; 'update:status': [v: string]; status: [s: string] }>()

interface ChatMsg {
  role: 'user' | 'assistant' | 'tool_call' | 'tool_result' | 'error' | 'diff'
  content: string
  name?: string
  args?: Record<string, unknown>
  result?: string
  original?: string
  modified?: string
  filePath?: string
  collapsed?: boolean
  time?: string
  duration?: number
}

const messages = ref<ChatMsg[]>([])
const input = ref('')
const isRunning = ref(false)
const chatContainer = ref<HTMLDivElement>()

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

function now() {
  return new Date().toLocaleTimeString('zh-CN', { hour12: false })
}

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

    if (data.type === 'done') {
      isRunning.value = false
      emit('status', 'ready')
      ws.close()
      scrollToBottom()
      return
    }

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

    if (data.type === 'tool_start') {
      messages.value.push({
        role: 'tool_call', content: '', name: data.name, args: data.args,
        collapsed: data.name === 'read_file', time: now()
      })
      scrollToBottom()
      return
    }

    if (data.type === 'tool_end') {
      const lastTool = [...messages.value].reverse().find(m => m.role === 'tool_call' && m.name === data.name)
      if (lastTool) {
        lastTool.result = data.result
        lastTool.duration = data.duration
      }
      if (data.name === 'read_file') {
        const filePath = lastTool?.args?.path as string
        if (filePath) originalFiles[filePath] = data.result
      }
      scrollToBottom()
      return
    }

    if (data.type === 'diff') {
      messages.value.push({
        role: 'diff', content: '', name: 'diff',
        original: data.original, modified: data.modified,
        filePath: data.file, collapsed: false, time: now()
      })
      scrollToBottom()
      return
    }

    if (data.type === 'error') {
      messages.value.push({ role: 'error', content: data.message, time: now() })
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
}

function onKeydown(e: KeyboardEvent) {
  if (e.key === 'Enter' && !e.shiftKey) {
    e.preventDefault()
    sendMessage()
  }
}

function clearChat() { messages.value = [] }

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
  <div style="display: flex; flex-direction: column; height: 100%; overflow: hidden; background: #0F172A">
    <!-- Header -->
    <div style="height: 44px; background: #1E293B; border-bottom: 1px solid #334155; display: flex; align-items: center; padding: 0 12px; gap: 8px; flex-shrink: 0">
      <n-select
        :value="model"
        @update:value="emit('update:model', $event)"
        :options="modelOptions"
        size="tiny"
        style="width: 150px"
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
      <div style="display: flex; align-items: center; gap: 4px; font-size: 11px; color: #64748B">
        <div :style="{ width: '6px', height: '6px', borderRadius: '50%', background: wsConnected ? '#22C55E' : '#EF4444' }"></div>
        {{ wsConnected ? 'Online' : 'Offline' }}
      </div>
    </div>

    <!-- Messages -->
    <div ref="chatContainer" style="flex: 1; overflow-y: auto; padding: 12px; display: flex; flex-direction: column; gap: 12px">
      <!-- Empty state -->
      <div v-if="messages.length === 0" style="flex: 1; display: flex; align-items: center; justify-content: center">
        <n-empty description="Describe your code changes">
          <template #extra>
            <n-text depth="3" style="font-size: 13px; color: #64748B">
              AI will read, modify and show diffs
            </n-text>
          </template>
        </n-empty>
      </div>

      <!-- Messages -->
      <template v-for="(msg, i) in messages" :key="i">
        <!-- User -->
        <div v-if="msg.role === 'user'" style="display: flex; justify-content: flex-end; gap: 8px">
          <div style="max-width: 85%; background: #22C55E; color: #0F172A; padding: 10px 14px; border-radius: 16px 16px 4px 16px; font-size: 14px; line-height: 1.6; white-space: pre-wrap; font-weight: 500">
            {{ msg.content }}
          </div>
        </div>

        <!-- Assistant -->
        <div v-else-if="msg.role === 'assistant'" style="display: flex; gap: 8px">
          <div style="max-width: 85%; background: #1E293B; color: #E2E8F0; padding: 10px 14px; border-radius: 16px 16px 16px 4px; font-size: 14px; line-height: 1.6; white-space: pre-wrap; border: 1px solid #334155">
            {{ msg.content }}
          </div>
        </div>

        <!-- Tool call -->
        <div v-else-if="msg.role === 'tool_call'" style="margin-left: 8px">
          <div @click="msg.collapsed = !msg.collapsed"
            style="display: flex; align-items: center; gap: 6px; padding: 6px 10px; background: #1E293B; border-radius: 8px; cursor: pointer; font-size: 12px; border: 1px solid #334155; transition: border-color 0.2s"
            :style="{ borderLeftColor: msg.name === 'read_file' ? '#475569' : '#22C55E', borderLeftWidth: '3px' }">
            <n-icon :size="14" :color="msg.name === 'read_file' ? '#64748B' : '#22C55E'">
              <DocumentTextOutline v-if="msg.name === 'read_file'" />
              <CreateOutline v-else />
            </n-icon>
            <span :style="{ color: msg.name === 'read_file' ? '#94A3B8' : '#22C55E', fontWeight: 500 }">
              {{ msg.name === 'read_file' ? 'Read' : msg.name === 'write_file' ? 'Write' : msg.name }}
            </span>
            <span style="color: #64748B; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; font-size: 11px">{{ msg.args?.path }}</span>
            <n-icon :size="12" style="margin-left: auto; color: #475569">
              <component :is="msg.collapsed ? ChevronDownOutline : ChevronUpOutline" />
            </n-icon>
          </div>
        </div>

        <!-- Diff -->
        <div v-else-if="msg.role === 'diff'" style="margin-left: 8px; border: 1px solid #334155; border-radius: 8px; overflow: hidden; border-left: 3px solid #22C55E">
          <div @click="msg.collapsed = !msg.collapsed"
            style="display: flex; align-items: center; gap: 6px; padding: 8px 12px; background: #1E293B; cursor: pointer; font-size: 12px; border-bottom: 1px solid #334155">
            <n-icon :size="14" color="#22C55E"><GitCompareOutline /></n-icon>
            <span style="color: #F8FAFC; font-weight: 600">Code Diff</span>
            <span style="color: #64748B; margin-left: 4px; font-size: 11px">{{ msg.filePath }}</span>
            <n-icon :size="12" style="margin-left: auto; color: #475569">
              <component :is="msg.collapsed ? ChevronDownOutline : ChevronUpOutline" />
            </n-icon>
          </div>
          <div v-if="!msg.collapsed" style="height: 300px">
            <DiffView :original="msg.original || ''" :modified="msg.modified || ''" />
          </div>
          <div v-if="!msg.collapsed" style="display: flex; gap: 6px; padding: 8px 12px; background: #1E293B; border-top: 1px solid #334155">
            <n-button size="small" @click="revertDiff(msg)">
              <template #icon><n-icon><CloseOutline /></n-icon></template>
              Revert All
            </n-button>
            <n-button type="primary" size="small" @click="applyDiff(msg)">
              <template #icon><n-icon><CheckmarkOutline /></n-icon></template>
              Apply All
            </n-button>
          </div>
        </div>

        <!-- Error -->
        <div v-else-if="msg.role === 'error'" style="margin-left: 8px; padding: 8px 12px; background: #451A2A; border: 1px solid #7F1D1D; border-radius: 8px; font-size: 13px; color: #FCA5A5">
          {{ msg.content }}
        </div>
      </template>

      <!-- Loading -->
      <div v-if="isRunning" style="display: flex; gap: 8px; align-items: center; padding: 4px 0">
        <n-spin :size="14" />
        <span style="font-size: 13px; color: #64748B">Thinking...</span>
      </div>
    </div>

    <!-- Input -->
    <div style="border-top: 1px solid #334155; padding: 12px; background: #1E293B; flex-shrink: 0">
      <div style="display: flex; gap: 8px">
        <n-input
          v-model:value="input"
          @keydown="onKeydown"
          :disabled="isRunning"
          placeholder="Describe code changes... (Enter to send)"
          type="textarea"
          :rows="2"
          :autosize="{ minRows: 2, maxRows: 6 }"
        />
        <n-button type="primary" :disabled="isRunning || !input.trim()" @click="sendMessage" style="align-self: flex-end">
          <template #icon><n-icon><SendOutline /></n-icon></template>
        </n-button>
      </div>
      <div style="display: flex; gap: 6px; margin-top: 8px">
        <n-button size="tiny" quaternary @click="input = 'Read and explain '">
          <template #icon><n-icon :size="12"><DocumentTextOutline /></n-icon></template>
          Read
        </n-button>
        <n-button size="tiny" quaternary @click="input = 'Refactor '">
          <template #icon><n-icon :size="12"><BulbOutline /></n-icon></template>
          Refactor
        </n-button>
        <n-button size="tiny" quaternary @click="input = 'Fix bugs in '">
          <template #icon><n-icon :size="12"><CreateOutline /></n-icon></template>
          Fix
        </n-button>
      </div>
    </div>
  </div>
</template>
