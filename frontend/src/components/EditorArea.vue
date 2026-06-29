<script setup lang="ts">
import { ref, watch, onUnmounted, nextTick } from 'vue'
import {
  NButton, NIcon, NSpin, NText, NEmpty, NSpace, NTag
} from 'naive-ui'
import {
  CodeSlashOutline, GitCompareOutline, CloseOutline
} from '@vicons/ionicons5'
import monaco from './MonacoLoader'
import DiffView from './DiffView.vue'
import LogPanel from './LogPanel.vue'
import SummaryBar from './SummaryBar.vue'
import InputBar from './InputBar.vue'

const props = defineProps<{ filePath: string }>()
const emit = defineEmits<{ status: [s: string]; cursor: [line: number, col: number] }>()

interface Tab { path: string; name: string; content: string; lang: string; modified: boolean }
const tabs = ref<Tab[]>([])
const activeTab = ref('')
const showDiff = ref(false)

const editorContainer = ref<HTMLDivElement>()
let editor: monaco.editor.IStandaloneCodeEditor | null = null

const originalCode = ref('')
const modifiedCode = ref('')
const logs = ref<Array<{ type: string; text: string; time: string; loading?: boolean }>>([])
const summary = ref('')
const isRunning = ref(false)

function getLang(path: string): string {
  const ext = path.split('.').pop()?.toLowerCase() || ''
  const map: Record<string, string> = {
    py: 'python', js: 'javascript', ts: 'typescript', json: 'json',
    html: 'html', css: 'css', md: 'markdown', sql: 'sql',
    rs: 'rust', go: 'go', vue: 'html', toml: 'toml', yaml: 'yaml',
  }
  return map[ext] || 'plaintext'
}

async function loadFile(path: string): Promise<string> {
  try {
    const res = await fetch(`/api/file?path=${encodeURIComponent(path)}`)
    const data = await res.json()
    if (data.error) return `[Error] ${data.error}`
    return data.content ?? ''
  } catch (e) {
    return `[Error] Failed to load: ${e}`
  }
}

function isBinaryFile(path: string): boolean {
  const ext = path.split('.').pop()?.toLowerCase() || ''
  return ['png', 'jpg', 'jpeg', 'gif', 'bmp', 'ico', 'svg', 'mp3', 'mp4', 'wav', 'avi', 'mov', 'zip', 'rar', '7z', 'exe', 'dll', 'so', 'dylib'].includes(ext)
}

// File open
watch(() => props.filePath, async (path) => {
  if (!path) return

  // Binary files - show in tab but don't open editor
  if (isBinaryFile(path)) {
    let tab = tabs.value.find(t => t.path === path)
    if (!tab) {
      tab = { path, name: path.split('/').pop() || path, content: '[Binary file]', lang: 'plaintext', modified: false }
      tabs.value.push(tab)
    }
    activeTab.value = path
    showDiff.value = false
    return
  }

  showDiff.value = false
  let tab = tabs.value.find(t => t.path === path)
  if (!tab) {
    const content = await loadFile(path)
    tab = { path, name: path.split('/').pop() || path, content, lang: getLang(path), modified: false }
    tabs.value.push(tab)
  }
  activeTab.value = path
})

// Tab switch - create/update editor
watch(activeTab, async (path) => {
  if (!path) return
  showDiff.value = false

  const tab = tabs.value.find(t => t.path === path)
  if (!tab) return
  if (!tab.content || tab.content === '[Binary file]') {
    if (!isBinaryFile(tab.path)) {
      tab.content = await loadFile(tab.path)
    }
  }

  // Wait for DOM to render editor container
  await nextTick()
  await nextTick()

  // Destroy old editor if container changed
  if (editor) {
    const currentContainer = editor.getDomNode()?.parentElement
    if (currentContainer !== editorContainer.value) {
      editor.dispose()
      editor = null
    }
  }

  if (!editorContainer.value) return

  if (!editor) {
    try {
      editor = monaco.editor.create(editorContainer.value, {
        theme: 'vs-dark',
        fontSize: 13,
        fontFamily: "'Consolas', 'Courier New', monospace",
        lineHeight: 22,
        minimap: { enabled: false },
        lineNumbers: 'on',
        scrollBeyondLastLine: false,
        automaticLayout: true,
        tabSize: 4,
        wordWrap: 'on',
        padding: { top: 12, bottom: 12 },
        readOnly: false,
        renderLineHighlight: 'line',
        cursorBlinking: 'smooth',
        smoothScrolling: true,
        folding: true,
      })
      editor.onDidChangeCursorPosition((e) => {
        emit('cursor', e.position.lineNumber, e.position.column)
      })
    } catch (e) {
      console.error('Failed to create editor:', e)
      return
    }
  }

  try {
    const lang = tab.lang || 'plaintext'
    const oldModel = editor.getModel()
    const newModel = monaco.editor.createModel(tab.content, lang)
    editor.setModel(newModel)
    if (oldModel) oldModel.dispose()
    editor.layout()
    editor.focus()
  } catch (e) {
    console.error('Failed to set model:', e)
  }
})

function closeTab(path: string) {
  const idx = tabs.value.findIndex(t => t.path === path)
  tabs.value.splice(idx, 1)
  if (activeTab.value === path) {
    const next = tabs.value[idx] || tabs.value[idx - 1]
    activeTab.value = next?.path || ''
  }
}

onUnmounted(() => editor?.dispose())

// AI
async function onSubmit(prompt: string) {
  showDiff.value = true
  activeTab.value = ''
  logs.value = []
  originalCode.value = ''
  modifiedCode.value = ''
  summary.value = ''
  isRunning.value = true
  emit('status', 'thinking')

  const ws = new WebSocket(`ws://${window.location.host}/ws/chat`)
  ws.onopen = () => ws.send(JSON.stringify({ message: prompt }))

  ws.onmessage = (e) => {
    const data = JSON.parse(e.data)
    const now = new Date().toLocaleTimeString('zh-CN', { hour12: false })

    if (data.type === 'status' && data.status === 'done') {
      isRunning.value = false
      emit('status', 'ready')
      ws.close()
      return
    }

    if (data.type === 'tool_call') {
      if (data.name === 'read_file') {
        logs.value.push({ type: 'read', text: data.args.path, time: now })
      } else if (data.name === 'write_file') {
        logs.value.push({ type: 'edit', text: data.args.path, time: now, loading: true })
      }
    }

    if (data.type === 'tool_result') {
      const lastEdit = [...logs.value].reverse().find(l => l.type === 'edit' && l.loading)
      if (lastEdit) lastEdit.loading = false
      if (data.name === 'read_file') {
        originalCode.value = data.content
        modifiedCode.value = data.content
      }
    }

    if (data.type === 'assistant') {
      logs.value.push({ type: 'thought', text: data.content.slice(0, 300), time: now })
      summary.value = data.content
    }
  }

  ws.onclose = () => { isRunning.value = false; emit('status', 'ready') }
}

async function onApply() {
  const path = logs.value.find(l => l.type === 'edit')?.text || logs.value.find(l => l.type === 'read')?.text
  if (!path || !modifiedCode.value) return
  await fetch('/api/file', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ path, content: modifiedCode.value }),
  })
}

function onRevert() {
  modifiedCode.value = originalCode.value
}

function triggerAiAnalyze(path: string) {
  onSubmit(`Analyze and explain the file: ${path}`)
}

defineExpose({ triggerAiAnalyze })
</script>

<template>
  <div style="display: flex; flex-direction: column; height: 100%">
    <!-- Tabs -->
    <div v-if="tabs.length > 0 || showDiff" style="height: 35px; background: #252526; display: flex; align-items: flex-end; overflow-x: auto; border-bottom: 1px solid #2d2d2d">
      <div
        v-for="tab in tabs"
        :key="tab.path"
        @click="activeTab = tab.path"
        style="display: flex; align-items: center; gap: 6px; padding: 0 12px; height: 35px; font-size: 12px; cursor: pointer; border-right: 1px solid #1e1e1e; min-width: 120px; max-width: 180px; flex-shrink: 0"
        :style="{
          background: activeTab === tab.path && !showDiff ? '#1e1e1e' : '#2d2d2d',
          color: activeTab === tab.path && !showDiff ? '#fff' : '#969696',
          borderTop: activeTab === tab.path && !showDiff ? '2px solid #007acc' : '2px solid transparent'
        }"
      >
        <n-icon :size="14" :color="tab.lang === 'python' ? '#3572A5' : '#6d8086'"><CodeSlashOutline /></n-icon>
        <span style="overflow: hidden; text-overflow: ellipsis; white-space: nowrap">{{ tab.name }}</span>
        <n-button text size="tiny" @click.stop="closeTab(tab.path)" style="margin-left: auto">
          <template #icon><n-icon :size="12"><CloseOutline /></n-icon></template>
        </n-button>
      </div>

      <div
        v-if="showDiff"
        @click="activeTab = ''"
        style="display: flex; align-items: center; gap: 6px; padding: 0 12px; height: 35px; font-size: 12px; cursor: pointer; border-right: 1px solid #1e1e1e; min-width: 120px; flex-shrink: 0"
        :style="{
          background: showDiff && !activeTab ? '#1e1e1e' : '#2d2d2d',
          color: showDiff && !activeTab ? '#fff' : '#969696',
          borderTop: showDiff && !activeTab ? '2px solid #007acc' : '2px solid transparent'
        }"
      >
        <n-icon :size="14" color="#c09553"><GitCompareOutline /></n-icon>
        <span>Diff View</span>
      </div>
    </div>

    <!-- Content -->
    <div style="flex: 1; overflow: hidden; display: flex; flex-direction: column">
      <!-- Diff -->
      <template v-if="showDiff && !activeTab">
        <LogPanel :logs="logs" :is-running="isRunning" />
        <div style="flex: 1; overflow: hidden; position: relative">
          <DiffView :original="originalCode" :modified="modifiedCode" />
          <div style="position: absolute; bottom: 16px; right: 16px; display: flex; gap: 8px; z-index: 10">
            <n-button size="small" @click="onRevert">Revert</n-button>
            <n-button type="primary" size="small" @click="onApply">Apply</n-button>
          </div>
        </div>
        <SummaryBar :summary="summary" :is-running="isRunning" />
      </template>

      <!-- Editor -->
      <template v-else-if="activeTab">
        <div ref="editorContainer" style="flex: 1; overflow: hidden; min-height: 0"></div>
      </template>

      <!-- Empty -->
      <template v-else>
        <div style="flex: 1; display: flex; align-items: center; justify-content: center">
          <n-empty description="Open a file from the explorer or use AI Chat to modify code">
            <template #extra>
              <n-space vertical align="center" style="margin-top: 16px">
                <n-text depth="3" style="font-size: 13px">Double-click a file in the explorer to open it</n-text>
                <n-text depth="3" style="font-size: 13px">Right-click a file for AI Analyze</n-text>
              </n-space>
            </template>
          </n-empty>
        </div>
      </template>
    </div>

    <InputBar @submit="onSubmit" :disabled="isRunning" />
  </div>
</template>
