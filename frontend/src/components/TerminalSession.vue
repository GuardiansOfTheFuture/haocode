<script setup lang="ts">
import { nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { FitAddon } from '@xterm/addon-fit'
import { WebLinksAddon } from '@xterm/addon-web-links'
import { Terminal } from '@xterm/xterm'
import '@xterm/xterm/css/xterm.css'
import { Eraser, RotateCcw } from 'lucide-vue-next'

const props = defineProps<{ root: string; active: boolean }>()
const emit = defineEmits<{ changed: [] }>()
const container = ref<HTMLDivElement>()
const status = ref<'connecting' | 'ready' | 'closed'>('connecting')
const fit = new FitAddon()
const terminal = new Terminal({
  fontFamily: 'Consolas, "SFMono-Regular", monospace',
  fontSize: 13,
  lineHeight: 1.25,
  cursorBlink: true,
  scrollback: 5000,
  allowTransparency: false,
})
let socket: WebSocket | undefined
let awaitingOutput = false
let idle: number | undefined

function applyTheme() {
  const dark = document.documentElement.dataset.theme === 'dark'
  const background = getComputedStyle(container.value!).backgroundColor
  const foreground = dark ? '#e4e4e7' : '#26262b'
  terminal.options.theme = {
    background,
    foreground,
    cursor: foreground,
    cursorAccent: background,
    selectionBackground: dark ? '#56618a' : '#cfdef4',
    blue: dark ? '#8bb4ff' : '#2454b2',
    green: dark ? '#73d39c' : '#197547',
    yellow: dark ? '#e5c16b' : '#916000',
    cyan: dark ? '#75d0dc' : '#16717b',
  }
}

function size() {
  if (container.value?.clientWidth && container.value.clientHeight) fit.fit()
}

function send(event: object) {
  if (socket?.readyState === WebSocket.OPEN) socket.send(JSON.stringify(event))
}

function connect() {
  status.value = 'connecting'
  const url = new URL('/ws/terminal', window.location.href)
  url.protocol = location.protocol === 'https:' ? 'wss:' : 'ws:'
  url.searchParams.set('root', props.root)
  const ws = new WebSocket(url)
  socket = ws
  ws.onopen = () => {
    status.value = 'ready'
    size()
    send({ type: 'resize', rows: terminal.rows, cols: terminal.cols })
    if (props.active) terminal.focus()
  }
  ws.onmessage = (event) => {
    terminal.write(event.data)
    if (awaitingOutput) {
      clearTimeout(idle)
      idle = window.setTimeout(() => {
        awaitingOutput = false
        emit('changed')
      }, 400)
    }
  }
  ws.onclose = (event) => {
    if (socket !== ws) return
    status.value = 'closed'
    terminal.writeln(
      event.wasClean && event.code === 1000
        ? '\r\n终端已退出'
        : '\r\n终端连接已断开，请检查项目和本地服务。',
    )
    emit('changed')
  }
}

const resize = new ResizeObserver(size)
const theme = new MutationObserver(applyTheme)
onMounted(() => {
  applyTheme()
  terminal.loadAddon(fit)
  terminal.loadAddon(
    new WebLinksAddon((event, uri) => {
      if ((event.ctrlKey || event.metaKey) && /^https?:\/\//i.test(uri)) {
        window.open(uri, '_blank', 'noopener,noreferrer')
      }
    }),
  )
  terminal.open(container.value!)
  terminal.onResize(({ rows, cols }) => send({ type: 'resize', rows, cols }))
  terminal.onData((data) => {
    send({ type: 'input', data })
    if (/[\r\n\x03]/.test(data)) awaitingOutput = true
  })
  resize.observe(container.value!)
  theme.observe(document.documentElement, { attributes: true, attributeFilter: ['data-theme'] })
  connect()
})

watch(
  () => props.active,
  async (active) => {
    if (active) {
      await nextTick()
      size()
      terminal.focus()
    }
  },
)

onBeforeUnmount(() => {
  resize.disconnect()
  theme.disconnect()
  clearTimeout(idle)
  socket?.close()
  socket = undefined
  terminal.dispose()
})
</script>

<template>
  <div class="terminal-session">
    <div ref="container" class="console"></div>
    <div class="actions">
      <span v-if="status === 'connecting'">正在连接…</span>
      <button v-if="status === 'closed'" @click="connect"><RotateCcw :size="13" />重新连接</button>
      <button title="清屏" aria-label="清屏" @click="terminal.clear()"><Eraser :size="13" /></button>
    </div>
  </div>
</template>

<style scoped>
.terminal-session {
  flex: 1;
  display: flex;
  min-height: 0;
  min-width: 0;
  position: relative;
  padding: 3px 9px 7px 12px;
}
.console {
  flex: 1;
  background: var(--bg);
  overflow: hidden;
}
.actions {
  position: absolute;
  right: 10px;
  bottom: 6px;
  display: flex;
  align-items: center;
  gap: 4px;
  font-size: 12px;
  color: var(--muted);
}
button {
  display: flex;
  align-items: center;
  gap: 5px;
  border: none;
  border-radius: 6px;
  color: inherit;
  font-size: inherit;
  background: var(--surface);
  padding: 6px;
  cursor: pointer;
}
button:hover {
  color: var(--text);
  background: var(--hover);
}
</style>
