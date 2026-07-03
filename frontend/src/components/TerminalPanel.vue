<script setup lang="ts">
import { ref, onMounted, onUnmounted, nextTick, watch } from 'vue'
import { Terminal } from '@xterm/xterm'
import { FitAddon } from '@xterm/addon-fit'
import { WebLinksAddon } from '@xterm/addon-web-links'
import '@xterm/xterm/css/xterm.css'

const props = defineProps<{
  visible: boolean
}>()

const emit = defineEmits<{
  'update:visible': [v: boolean]
}>()

const terminalContainer = ref<HTMLDivElement>()
let terminal: Terminal | null = null
let fitAddon: FitAddon | null = null
let ws: WebSocket | null = null
let initialized = false

// Watch visibility changes
watch(() => props.visible, (newVal) => {
  if (newVal && !initialized) {
    nextTick(() => initTerminal())
  } else if (newVal && terminal) {
    nextTick(() => fitAddon?.fit())
  }
})

function initTerminal() {
  if (!terminalContainer.value || terminal) return

  terminal = new Terminal({
    theme: {
      background: '#1e1e1e',
      foreground: '#cccccc',
      cursor: '#ffffff',
      cursorAccent: '#1e1e1e',
      selectionBackground: '#264f78',
      black: '#000000',
      red: '#cd3131',
      green: '#0dbc79',
      yellow: '#e5e510',
      blue: '#2472c8',
      magenta: '#bc3fbc',
      cyan: '#11a8cd',
      white: '#e5e5e5',
    },
    fontSize: 14,
    fontFamily: "'Consolas', 'Courier New', monospace",
    cursorBlink: true,
    cursorStyle: 'bar',
    scrollback: 1000,
    rows: 15,
  })

  initialized = true

  fitAddon = new FitAddon()
  terminal.loadAddon(fitAddon)
  terminal.loadAddon(new WebLinksAddon())

  terminal.open(terminalContainer.value)
  fitAddon.fit()

  // Connect to backend
  connectWebSocket()

  // Handle user input
  terminal.onData((data) => {
    if (ws && ws.readyState === WebSocket.OPEN) {
      ws.send(data)
    }
  })

  // Handle resize
  terminal.onResize(({ cols, rows }) => {
    if (ws && ws.readyState === WebSocket.OPEN) {
      ws.send(JSON.stringify({ type: 'resize', cols, rows }))
    }
  })

  // Resize observer
  const resizeObserver = new ResizeObserver(() => {
    if (fitAddon && terminal) {
      fitAddon.fit()
    }
  })
  resizeObserver.observe(terminalContainer.value)
}

function connectWebSocket() {
  const protocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:'
  ws = new WebSocket(`${protocol}//${window.location.host}/ws/terminal`)

  ws.onopen = () => {
    terminal?.writeln('\x1b[32mConnected to terminal\x1b[0m')
  }

  ws.onmessage = (e) => {
    terminal?.write(e.data)
  }

  ws.onclose = () => {
    terminal?.writeln('\r\n\x1b[31mDisconnected\x1b[0m')
  }

  ws.onerror = () => {
    terminal?.writeln('\r\n\x1b[31mConnection error\x1b[0m')
  }
}

function disconnect() {
  if (ws) {
    ws.close()
    ws = null
  }
}

onMounted(() => {
  nextTick(() => {
    if (props.visible) {
      initTerminal()
    }
  })
})

onUnmounted(() => {
  disconnect()
  terminal?.dispose()
})

// Watch visibility
function toggle() {
  const newVisible = !props.visible
  emit('update:visible', newVisible)
  if (newVisible) {
    nextTick(() => initTerminal())
  }
}

defineExpose({ toggle })
</script>

<template>
  <div v-show="visible" style="height: 200px; background: #1e1e1e; border-top: 1px solid #2d2d2d; display: flex; flex-direction: column">
    <!-- Header -->
    <div style="height: 28px; background: #252526; display: flex; align-items: center; padding: 0 12px; border-bottom: 1px solid #2d2d2d; flex-shrink: 0">
      <span style="font-size: 11px; color: #888; text-transform: uppercase; letter-spacing: 0.5px">Terminal</span>
      <div style="flex: 1"></div>
      <button @click="emit('update:visible', false)" style="background: none; border: none; color: #888; cursor: pointer; padding: 2px 4px; font-size: 12px">✕</button>
    </div>
    <!-- Terminal -->
    <div ref="terminalContainer" style="flex: 1; overflow: hidden; padding: 4px"></div>
  </div>
</template>
