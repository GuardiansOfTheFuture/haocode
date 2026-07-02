<script setup lang="ts">
import { ref, onMounted } from 'vue'
import { NMessageProvider, NDrawer, NDrawerContent, NForm, NFormItem, NSelect, NInput, NButton, NSpace } from 'naive-ui'
import EditorPanel from './components/EditorPanel.vue'
import AIPanel from './components/AIPanel.vue'
import TerminalPanel from './components/TerminalPanel.vue'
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

// Terminal
const showTerminal = ref(false)

// Settings
const showSettings = ref(false)
const settingsForm = ref({
  provider: 'mimo',
  model: 'mimo-v2.5-pro',
  apiKey: '',
})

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

  // Keyboard shortcuts
  document.addEventListener('keydown', (e) => {
    // Ctrl+` toggle terminal
    if (e.ctrlKey && e.key === '`') {
      e.preventDefault()
      showTerminal.value = !showTerminal.value
    }
    // Ctrl+, settings
    if (e.ctrlKey && e.key === ',') {
      e.preventDefault()
      showSettings.value = true
    }
  })
})
</script>

<template>
  <n-message-provider>
    <div style="display: flex; flex-direction: column; height: 100vh; background: #1e1e1e; color: #fff; overflow: hidden">
      <!-- Main area: Editor + AI Panel -->
      <div style="flex: 1; display: flex; overflow: hidden; min-height: 0">
        <!-- Left: Editor + Terminal -->
        <div style="flex: 1; min-width: 0; display: flex; flex-direction: column; border-right: 1px solid #2d2d2d">
          <div style="flex: 1; overflow: hidden">
            <EditorPanel
              :file-path="selectedFile"
              @status="status = $event"
              @cursor="(l: number, c: number) => { cursorLine = l; cursorCol = c }"
              @open-file="selectedFile = $event"
            />
          </div>
          <!-- Terminal -->
          <TerminalPanel v-model:visible="showTerminal" />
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
        :show-terminal="showTerminal"
        @toggle-terminal="showTerminal = !showTerminal"
        @toggle-settings="showSettings = true"
      />

      <!-- Settings Drawer -->
      <n-drawer v-model:show="showSettings" :width="400" placement="right">
        <n-drawer-content title="Settings">
          <n-form label-placement="left" label-width="80">
            <n-form-item label="Provider">
              <n-select v-model:value="settingsForm.provider" :options="[
                { label: 'MiMo', value: 'mimo' },
                { label: 'OpenAI', value: 'openai' },
                { label: 'Anthropic', value: 'anthropic' },
                { label: 'Ollama', value: 'ollama' },
              ]" />
            </n-form-item>
            <n-form-item label="Model">
              <n-select v-model:value="settingsForm.model" :options="[
                { label: 'MiMo-v2.5-Pro', value: 'mimo-v2.5-pro' },
                { label: 'MiMo-v2.5', value: 'mimo-v2.5' },
                { label: 'GPT-4o', value: 'gpt-4o' },
                { label: 'Claude Sonnet', value: 'claude-sonnet-4-20250514' },
              ]" />
            </n-form-item>
            <n-form-item label="API Key">
              <n-input v-model:value="settingsForm.apiKey" type="password" placeholder="Enter API key" show-password-on="click" />
            </n-form-item>
          </n-form>
          <template #footer>
            <n-space>
              <n-button @click="showSettings = false">Cancel</n-button>
              <n-button type="primary" @click="showSettings = false">Save</n-button>
            </n-space>
          </template>
        </n-drawer-content>
      </n-drawer>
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
