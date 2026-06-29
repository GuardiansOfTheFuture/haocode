<script setup lang="ts">
import { ref, nextTick } from 'vue'

const emit = defineEmits<{
  status: [status: string]
}>()

interface Message {
  role: 'user' | 'assistant' | 'tool_call' | 'tool_result' | 'error'
  content: string
  name?: string
  args?: Record<string, unknown>
}

const messages = ref<Message[]>([])
const input = ref('')
const isLoading = ref(false)
const chatContainer = ref<HTMLDivElement>()

function scrollToBottom() {
  nextTick(() => {
    if (chatContainer.value) {
      chatContainer.value.scrollTop = chatContainer.value.scrollHeight
    }
  })
}

async function sendMessage() {
  const text = input.value.trim()
  if (!text || isLoading.value) return

  input.value = ''
  messages.value.push({ role: 'user', content: text })
  scrollToBottom()

  isLoading.value = true
  emit('status', 'thinking')

  try {
    const ws = new WebSocket(`ws://${window.location.host}/ws/chat`)

    ws.onopen = () => {
      ws.send(JSON.stringify({ message: text }))
    }

    ws.onmessage = (event) => {
      const data = JSON.parse(event.data)

      if (data.type === 'tool_call') {
        messages.value.push({
          role: 'tool_call',
          content: '',
          name: data.name,
          args: data.args,
        })
      } else if (data.type === 'tool_result') {
        messages.value.push({
          role: 'tool_result',
          content: data.content,
          name: data.name,
        })
      } else if (data.type === 'assistant') {
        messages.value.push({ role: 'assistant', content: data.content })
      } else if (data.type === 'error') {
        messages.value.push({ role: 'error', content: data.content })
      } else if (data.type === 'status' && data.status === 'done') {
        ws.close()
      }

      scrollToBottom()
    }

    ws.onclose = () => {
      isLoading.value = false
      emit('status', 'ready')
    }

    ws.onerror = () => {
      isLoading.value = false
      emit('status', 'ready')
      messages.value.push({ role: 'error', content: 'WebSocket connection failed' })
    }
  } catch (e) {
    isLoading.value = false
    emit('status', 'ready')
    messages.value.push({ role: 'error', content: String(e) })
  }
}

function onKeydown(e: KeyboardEvent) {
  if (e.key === 'Enter' && !e.shiftKey) {
    e.preventDefault()
    sendMessage()
  }
}
</script>

<template>
  <div class="flex flex-col h-full bg-primary border-t border-border">
    <!-- Header -->
    <div class="px-4 py-2 border-b border-border flex items-center gap-2">
      <svg class="w-4 h-4 text-accent" fill="none" stroke="currentColor" viewBox="0 0 24 24">
        <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2"
          d="M8 10h.01M12 10h.01M16 10h.01M9 16H5a2 2 0 01-2-2V6a2 2 0 012-2h14a2 2 0 012 2v8a2 2 0 01-2 2h-5l-5 5v-5z" />
      </svg>
      <span class="text-sm font-semibold text-text-dim">AI Chat</span>
    </div>

    <!-- Messages -->
    <div ref="chatContainer" class="flex-1 overflow-y-auto p-4 space-y-4">
      <div v-if="messages.length === 0" class="flex items-center justify-center h-full text-text-dim text-sm">
        Start a conversation...
      </div>

      <template v-for="(msg, i) in messages" :key="i">
        <!-- User message -->
        <div v-if="msg.role === 'user'" class="flex justify-end gap-3">
          <div class="max-w-[75%] bg-accent text-white px-4 py-2.5 rounded-2xl rounded-tr-md text-sm leading-relaxed">
            {{ msg.content }}
          </div>
          <img src="/user.png" class="w-8 h-8 rounded-full shrink-0" />
        </div>

        <!-- Assistant message -->
        <div v-else-if="msg.role === 'assistant'" class="flex gap-3">
          <img src="/ai.png" class="w-8 h-8 rounded-full shrink-0" />
          <div class="max-w-[75%] bg-card text-text px-4 py-2.5 rounded-2xl rounded-tl-md text-sm leading-relaxed whitespace-pre-wrap">
            {{ msg.content }}
          </div>
        </div>

        <!-- Tool call -->
        <div v-else-if="msg.role === 'tool_call'" class="flex gap-3 ml-11">
          <div class="bg-yellow-900/30 border border-yellow-700/40 px-3 py-2 rounded-lg text-xs">
            <span class="text-yellow-400 font-semibold">Tool Call:</span>
            <code class="text-green-400 ml-1">{{ msg.name }}</code>
            <span class="text-text-dim ml-1">({{ JSON.stringify(msg.args) }})</span>
          </div>
        </div>

        <!-- Tool result -->
        <div v-else-if="msg.role === 'tool_result'" class="flex gap-3 ml-11">
          <div class="bg-blue-900/20 border border-blue-700/30 px-3 py-2 rounded-lg text-xs">
            <span class="text-blue-400 font-semibold">{{ msg.name }}:</span>
            <pre class="text-text-dim mt-1 whitespace-pre-wrap max-h-[150px] overflow-y-auto">{{ msg.content }}</pre>
          </div>
        </div>

        <!-- Error -->
        <div v-else-if="msg.role === 'error'" class="flex gap-3 ml-11">
          <div class="bg-red-900/30 border border-red-700/40 px-3 py-2 rounded-lg text-xs text-red-400">
            {{ msg.content }}
          </div>
        </div>
      </template>

      <!-- Loading indicator -->
      <div v-if="isLoading" class="flex gap-3 ml-11">
        <div class="bg-card px-4 py-2.5 rounded-2xl rounded-tl-md">
          <div class="flex gap-1">
            <div class="w-2 h-2 bg-accent rounded-full animate-bounce" style="animation-delay: 0ms"></div>
            <div class="w-2 h-2 bg-accent rounded-full animate-bounce" style="animation-delay: 150ms"></div>
            <div class="w-2 h-2 bg-accent rounded-full animate-bounce" style="animation-delay: 300ms"></div>
          </div>
        </div>
      </div>
    </div>

    <!-- Input -->
    <div class="p-3 border-t border-border">
      <div class="flex gap-2">
        <input
          v-model="input"
          @keydown="onKeydown"
          :disabled="isLoading"
          placeholder="Type a message... (Enter to send)"
          class="flex-1 bg-card text-text border border-border rounded-xl px-4 py-2.5 text-sm
                 focus:outline-none focus:border-accent transition-colors
                 disabled:opacity-50 placeholder:text-text-dim"
        />
        <button
          @click="sendMessage"
          :disabled="isLoading || !input.trim()"
          class="bg-accent hover:bg-accent-hover disabled:opacity-50 disabled:cursor-not-allowed
                 text-white px-5 py-2.5 rounded-xl text-sm font-semibold transition-colors"
        >
          Send
        </button>
      </div>
    </div>
  </div>
</template>
