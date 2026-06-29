<script setup lang="ts">
import { ref, onMounted } from 'vue'
import { NMessageProvider } from 'naive-ui'
import EditorPanel from './components/EditorPanel.vue'
import AIPanel from './components/AIPanel.vue'
import StatusBar from './components/StatusBar.vue'

const status = ref('ready')
const wsConnected = ref(false)
const selectedFile = ref('')
const cursorLine = ref(1)
const cursorCol = ref(1)
const selectedModel = ref('mimo-v2.5-pro')

// AI panel width (resizable)
const panelWidth = ref(420)
const isResizing = ref(false)

function onResizeStart(e: MouseEvent) {
  isResizing.value = true
  const startX = e.clientX
  const startWidth = panelWidth.value
  const onMove = (ev: MouseEvent) => {
    const diff = startX - ev.clientX
    panelWidth.value = Math.max(320, Math.min(800, startWidth + diff))
  }
  const onUp = () => {
    isResizing.value = false
    document.removeEventListener('mousemove', onMove)
    document.removeEventListener('mouseup', onUp)
  }
  document.addEventListener('mousemove', onMove)
  document.addEventListener('mouseup', onUp)
}

// Check WebSocket on mount
onMounted(() => {
  const ws = new WebSocket(`ws://${window.location.host}/ws/chat`)
  ws.onopen = () => { wsConnected.value = true; ws.close() }
  ws.onerror = () => { wsConnected.value = false }
})
</script>

<template>
  <n-message-provider>
    <div class="app-root" style="display: flex; flex-direction: column; height: 100vh; background: #1e1e1e; color: #fff; overflow: hidden">
      <!-- Main area: Editor + AI Panel -->
      <div style="flex: 1; display: flex; overflow: hidden; min-height: 0">
        <!-- Left: Editor -->
        <div style="flex: 1; min-width: 0; display: flex; flex-direction: column; border-right: 1px solid #2d2d2d">
          <EditorPanel
            :file-path="selectedFile"
            @status="status = $event"
            @cursor="(l: number, c: number) => { cursorLine = l; cursorCol = c }"
            @open-file="selectedFile = $event"
          />
        </div>

        <!-- Resize handle -->
        <div
          @mousedown="onResizeStart"
          style="width: 4px; cursor: col-resize; background: #2d2d2d; flex-shrink: 0; transition: background 0.15s"
          :style="{ background: isResizing ? '#007acc' : '#2d2d2d' }"
          @mouseenter="($event.target as HTMLElement).style.background = '#007acc'"
          @mouseleave="($event.target as HTMLElement).style.background = isResizing ? '#007acc' : '#2d2d2d'"
        ></div>

        <!-- Right: AI Panel -->
        <div :style="{ width: panelWidth + 'px', flexShrink: 0 }" style="display: flex; flex-direction: column; background: #1e1e1e; overflow: hidden">
          <AIPanel
            v-model:model="selectedModel"
            v-model:status="status"
            :ws-connected="wsConnected"
            @status="status = $event"
          />
        </div>
      </div>

      <!-- Status Bar -->
      <StatusBar
        :status="status"
        :ws-connected="wsConnected"
        :line="cursorLine"
        :col="cursorCol"
        :file="selectedFile"
      />
    </div>
  </n-message-provider>
</template>

<style>
* { margin: 0; padding: 0; box-sizing: border-box; }
html, body, #app { height: 100%; overflow: hidden; }
body { font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif; background: #1e1e1e; color: #fff; }

::-webkit-scrollbar { width: 6px; height: 6px; }
::-webkit-scrollbar-track { background: transparent; }
::-webkit-scrollbar-thumb { background: #404040; border-radius: 3px; }
::-webkit-scrollbar-thumb:hover { background: #555; }
</style>
