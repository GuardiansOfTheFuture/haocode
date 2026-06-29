<script setup lang="ts">
import { ref, watch, onUnmounted, nextTick } from 'vue'
import monaco from './MonacoLoader'
import FileExplorer from './FileExplorer.vue'

const props = defineProps<{ filePath: string }>()
const emit = defineEmits<{
  status: [s: string]
  cursor: [line: number, col: number]
  'open-file': [path: string]
}>()

// Sidebar
const showSidebar = ref(true)
const sidebarTab = ref<'explorer' | 'search'>('explorer')

// Tabs
interface Tab { path: string; name: string; content: string; lang: string }
const tabs = ref<Tab[]>([])
const activeTab = ref('')

// Monaco
const editorContainer = ref<HTMLDivElement>()
let editor: monaco.editor.IStandaloneCodeEditor | null = null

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
  } catch (e) { return `[Error] ${e}` }
}

function isBinary(path: string): boolean {
  const ext = path.split('.').pop()?.toLowerCase() || ''
  return ['png','jpg','jpeg','gif','bmp','ico','mp3','mp4','wav','zip','rar','exe','dll','so'].includes(ext)
}

// File open
watch(() => props.filePath, async (path) => {
  if (!path) return
  let tab = tabs.value.find(t => t.path === path)
  if (!tab) {
    const content = isBinary(path) ? '[Binary file]' : await loadFile(path)
    tab = { path, name: path.split('/').pop() || path, content, lang: getLang(path) }
    tabs.value.push(tab)
  }
  activeTab.value = path
})

// Tab switch
watch(activeTab, async (path) => {
  if (!path) return
  const tab = tabs.value.find(t => t.path === path)
  if (!tab) return
  if (!tab.content || tab.content === '[Binary file]') return

  await nextTick()
  await nextTick()

  if (editor) {
    const cur = editor.getDomNode()?.parentElement
    if (cur !== editorContainer.value) { editor.dispose(); editor = null }
  }

  if (!editorContainer.value) return

  if (!editor) {
    try {
      editor = monaco.editor.create(editorContainer.value, {
        theme: 'vs-dark', fontSize: 13,
        fontFamily: "'Consolas','Courier New',monospace",
        lineHeight: 22, minimap: { enabled: false },
        lineNumbers: 'on', scrollBeyondLastLine: false,
        automaticLayout: true, tabSize: 4, wordWrap: 'on',
        padding: { top: 12, bottom: 12 },
        renderLineHighlight: 'line', cursorBlinking: 'smooth',
        smoothScrolling: true, folding: true,
      })
      editor.onDidChangeCursorPosition(e => emit('cursor', e.position.lineNumber, e.position.column))
    } catch (e) { return }
  }

  const old = editor.getModel()
  const model = monaco.editor.createModel(tab.content, tab.lang)
  editor.setModel(model)
  if (old) old.dispose()
  editor.layout()
  editor.focus()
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
</script>

<template>
  <div style="display: flex; height: 100%; overflow: hidden">
    <!-- Activity Bar -->
    <div style="width: 48px; background: #333; display: flex; flex-direction: column; align-items: center; padding-top: 8px; flex-shrink: 0">
      <button @click="showSidebar = !showSidebar; sidebarTab = 'explorer'"
        style="width: 48px; height: 48px; display: flex; align-items: center; justify-content: center; border: none; background: none; cursor: pointer; position: relative"
        :style="{ color: showSidebar && sidebarTab === 'explorer' ? '#fff' : '#858585' }">
        <div v-if="showSidebar && sidebarTab === 'explorer'" style="position: absolute; left: 0; top: 50%; transform: translateY(-50%); width: 2px; height: 24px; background: #fff"></div>
        <svg width="24" height="24" fill="none" stroke="currentColor" stroke-width="1.5" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" d="M3 7v10a2 2 0 002 2h14a2 2 0 002-2V9a2 2 0 00-2-2h-6l-2-2H5a2 2 0 00-2 2z"/></svg>
      </button>
      <button @click="showSidebar = !showSidebar; sidebarTab = 'search'"
        style="width: 48px; height: 48px; display: flex; align-items: center; justify-content: center; border: none; background: none; cursor: pointer; position: relative"
        :style="{ color: showSidebar && sidebarTab === 'search' ? '#fff' : '#858585' }">
        <svg width="24" height="24" fill="none" stroke="currentColor" stroke-width="1.5" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" d="M21 21l-6-6m2-5a7 7 0 11-14 0 7 7 0 0114 0z"/></svg>
      </button>
    </div>

    <!-- Sidebar -->
    <div v-if="showSidebar" style="width: 240px; background: #252526; border-right: 1px solid #2d2d2d; display: flex; flex-direction: column; flex-shrink: 0; overflow: hidden">
      <div style="padding: 8px 16px; font-size: 11px; font-weight: 600; text-transform: uppercase; letter-spacing: 0.5px; color: #bbb">
        {{ sidebarTab === 'explorer' ? 'Explorer' : 'Search' }}
      </div>
      <div style="flex: 1; overflow: hidden">
        <FileExplorer v-if="sidebarTab === 'explorer'" @select="emit('open-file', $event)" />
        <div v-else style="padding: 8px">
          <input placeholder="Search files..." style="width: 100%; background: #3c3c3c; color: #fff; border: 1px solid #3c3c3c; border-radius: 4px; padding: 6px 8px; font-size: 13px; outline: none" />
        </div>
      </div>
    </div>

    <!-- Editor Area -->
    <div style="flex: 1; display: flex; flex-direction: column; min-width: 0; overflow: hidden">
      <!-- Tabs -->
      <div v-if="tabs.length > 0" style="height: 35px; background: #252526; display: flex; align-items: flex-end; overflow-x: auto; border-bottom: 1px solid #2d2d2d; flex-shrink: 0">
        <div v-for="tab in tabs" :key="tab.path" @click="activeTab = tab.path"
          style="display: flex; align-items: center; gap: 6px; padding: 0 12px; height: 35px; font-size: 12px; cursor: pointer; border-right: 1px solid #1e1e1e; min-width: 100px; max-width: 160px; flex-shrink: 0"
          :style="{ background: activeTab === tab.path ? '#1e1e1e' : '#2d2d2d', color: activeTab === tab.path ? '#fff' : '#969696', borderTop: activeTab === tab.path ? '2px solid #007acc' : '2px solid transparent' }">
          <span style="overflow: hidden; text-overflow: ellipsis; white-space: nowrap">{{ tab.name }}</span>
          <button @click.stop="closeTab(tab.path)" style="margin-left: auto; background: none; border: none; color: #969696; cursor: pointer; padding: 2px; display: flex; align-items: center">
            <svg width="12" height="12" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" d="M6 18L18 6M6 6l12 12"/></svg>
          </button>
        </div>
      </div>

      <!-- Editor / Empty -->
      <div v-if="activeTab" ref="editorContainer" style="flex: 1; overflow: hidden; min-height: 0"></div>
      <div v-else style="flex: 1; display: flex; align-items: center; justify-content: center; color: #666">
        <div style="text-align: center">
          <svg width="64" height="64" fill="none" stroke="currentColor" stroke-width="1" viewBox="0 0 24 24" style="opacity: 0.2; margin-bottom: 16px"><path stroke-linecap="round" stroke-linejoin="round" d="M10 20l4-16m4 4l4 4-4 4M6 16l-4-4 4-4"/></svg>
          <p style="font-size: 16px; margin-bottom: 4px">AI Coding Agent</p>
          <p style="font-size: 13px; color: #555">Open a file from the explorer</p>
        </div>
      </div>
    </div>
  </div>
</template>
