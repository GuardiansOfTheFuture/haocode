<script setup lang="ts">
import { ref, watch, onMounted, onUnmounted, nextTick } from 'vue'
import monaco from './MonacoLoader'

const props = defineProps<{ filePath: string }>()
const emit = defineEmits<{
  status: [s: string]
  'selection-change': [ctx: { filePath: string; startLine: number; endLine: number } | null]
}>()

export interface SelectionContext {
  filePath: string
  startLine: number
  endLine: number
}

interface Tab { path: string; name: string; content: string; lang: string }
const tabs = ref<Tab[]>([])
const activeTab = ref('')
const editorContainer = ref<HTMLDivElement>()
let editor: monaco.editor.IStandaloneCodeEditor | null = null

function getLang(path: string): string {
  const ext = path.split('.').pop()?.toLowerCase() || ''
  const map: Record<string, string> = {
    py: 'python', js: 'javascript', ts: 'typescript', json: 'json',
    html: 'html', css: 'css', md: 'markdown', sql: 'sql',
    rs: 'rust', go: 'go', vue: 'html', toml: 'toml',
  }
  return map[ext] || 'plaintext'
}

async function loadFile(path: string): Promise<string> {
  try {
    const res = await fetch(`/api/file?path=${encodeURIComponent(path)}`)
    const data = await res.json()
    return data.content ?? ''
  } catch { return '' }
}

// Define custom light theme
monaco.editor.defineTheme('haocode-light', {
  base: 'vs',
  inherit: true,
  rules: [],
  colors: {
    'editor.background': '#FFFFFF',
    'editor.foreground': '#1E1E1E',
    'editor.lineHighlightBackground': '#F5F5F5',
    'editorLineNumber.foreground': '#999999',
    'editorLineNumber.activeForeground': '#1E1E1E',
    'editorGutter.background': '#F8F8F8',
    'editor.selectionBackground': '#ADD6FF',
    'editor.inactiveSelectionBackground': '#D6EBFF',
    'editorCursor.foreground': '#000000',
    'editorWidget.background': '#F8F8F8',
    'editorWidget.border': '#E0E0E0',
    'minimap.background': '#FAFAFA',
    'scrollbarSlider.background': '#E0E0E099',
    'scrollbarSlider.hoverBackground': '#C0C0C099',
    'scrollbarSlider.activeBackground': '#A0A0A099',
    'editorIndentGuide.background': '#E8E8E8',
    'editorIndentGuide.activeBackground': '#D0D0D0',
  },
})

// Initialize editor on mount
onMounted(async () => {
  await nextTick()
  if (!editorContainer.value) return

  editor = monaco.editor.create(editorContainer.value, {
    value: '',
    language: 'plaintext',
    theme: 'haocode-light',
    fontSize: 14,
    fontFamily: "'JetBrains Mono', 'Consolas', monospace",
    lineHeight: 22,
    minimap: { enabled: false },
    lineNumbers: 'on',
    scrollBeyondLastLine: false,
    automaticLayout: true,
    tabSize: 4,
    wordWrap: 'on',
    padding: { top: 16, bottom: 16 },
    renderLineHighlight: 'line',
    cursorBlinking: 'smooth',
    smoothScrolling: true,
    folding: true,
  })

  // Multi-line selection: position cursor at end of selection
  let adjustingSelection = false
  editor.onDidChangeCursorSelection((e) => {
    const sel = e.selection
    emit('selection-change', {
      filePath: activeTab.value,
      startLine: sel.startLineNumber,
      endLine: sel.endLineNumber,
    })

    if (adjustingSelection) return
    if (sel.startLineNumber !== sel.endLineNumber) {
      adjustingSelection = true
      const endPos = e.selection.getEndPosition()
      editor!.setPosition(endPos)
      adjustingSelection = false
    }
  })
})

// Open file when filePath changes
watch(() => props.filePath, async (path) => {
  if (!path || !editor) return

  // Check if already open
  let tab = tabs.value.find(t => t.path === path)
  if (!tab) {
    const content = await loadFile(path)
    tab = { path, name: path.split('/').pop() || path, content, lang: getLang(path) }
    tabs.value.push(tab)
  }
  activeTab.value = path

  // Update editor
  const oldModel = editor.getModel()
  const newModel = monaco.editor.createModel(tab.content, tab.lang)
  editor.setModel(newModel)
  if (oldModel) oldModel.dispose()
  editor.focus()
})

// Switch tab
watch(activeTab, async (path) => {
  if (!path || !editor) return
  const tab = tabs.value.find(t => t.path === path)
  if (!tab) return

  const oldModel = editor.getModel()
  const newModel = monaco.editor.createModel(tab.content, tab.lang)
  editor.setModel(newModel)
  if (oldModel) oldModel.dispose()
  editor.focus()
})

function closeTab(path: string) {
  const idx = tabs.value.findIndex(t => t.path === path)
  tabs.value.splice(idx, 1)
  if (activeTab.value === path) {
    const next = tabs.value[idx] || tabs.value[idx - 1]
    activeTab.value = next?.path || ''
    if (!next) {
      // No tabs left — clear selection context
      emit('selection-change', null)
    }
  }
}

onUnmounted(() => editor?.dispose())
</script>

<template>
  <div class="code-canvas">
    <!-- Tabs -->
    <div v-if="tabs.length > 0" class="canvas-tabs">
      <div
        v-for="tab in tabs"
        :key="tab.path"
        @click="activeTab = tab.path"
        class="tab-item"
        :class="{ active: activeTab === tab.path }"
      >
        <span class="tab-name">{{ tab.name }}</span>
        <button @click.stop="closeTab(tab.path)" class="tab-close">&times;</button>
      </div>
    </div>

    <!-- Editor (always mounted) -->
    <div ref="editorContainer" class="editor-container" :style="{ display: tabs.length > 0 ? 'block' : 'none' }"></div>

    <!-- Empty State -->
    <div v-if="tabs.length === 0" class="empty-state">
      <div class="empty-card">
        <div class="empty-icon-wrap">
          <svg class="empty-icon" viewBox="0 0 64 64" fill="none">
            <circle cx="32" cy="32" r="28" stroke="url(#grad)" stroke-width="1.5" fill="none" opacity="0.5"/>
            <path d="M32 14a12 12 0 0112 12c0 4-2 7-5 9.5S36 39 36 44" stroke="#94bddb" stroke-width="1.5" fill="none" stroke-linecap="round"/>
            <path d="M32 14a12 12 0 00-12 12c0 4 2 7 5 9.5S28 39 28 44" stroke="#D8C8E8" stroke-width="1.5" fill="none" stroke-linecap="round"/>
            <circle cx="32" cy="26" r="3" fill="#94bddb" opacity="0.7"/>
            <defs>
              <linearGradient id="grad" x1="0" y1="0" x2="64" y2="64">
                <stop offset="0%" stop-color="#94bddb"/>
                <stop offset="100%" stop-color="#D8C8E8"/>
              </linearGradient>
            </defs>
          </svg>
        </div>
        <p class="empty-title">Open a file to start</p>
        <p class="empty-hint">Select a file from the explorer or ask Agent to create one</p>
        <div class="empty-actions">
          <button class="empty-btn empty-btn-primary">
            <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5"><path d="M12 5v14M5 12h14"/></svg>
            New File
          </button>
          <button class="empty-btn empty-btn-secondary" title="Upload local documents or connect a knowledge base for AI reference.">
            <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5"><path d="M4 19.5A2.5 2.5 0 016.5 17H20"/><path d="M6.5 2H20v20H6.5A2.5 2.5 0 014 19.5v-15A2.5 2.5 0 016.5 2z"/></svg>
            Load Knowledge
          </button>
        </div>
      </div>
    </div>
  </div>
</template>

<style scoped>
.code-canvas {
  flex: 1;
  display: flex;
  flex-direction: column;
  background: var(--bg-panel);
  border-radius: 14px 0 0 0;
  overflow: hidden;
}

.canvas-tabs {
  display: flex;
  align-items: flex-end;
  height: 32px;
  background: var(--bg-panel-alt);
  border-bottom: 1px solid var(--border-light);
  overflow-x: auto;
  flex-shrink: 0;
}

.tab-item {
  display: flex;
  align-items: center;
  gap: 6px;
  height: 32px;
  padding: 0 14px;
  font-size: 12px;
  color: var(--text-muted);
  cursor: pointer;
  border-bottom: 2px solid transparent;
  transition: all 0.15s;
  white-space: nowrap;
}

.tab-item:hover { color: var(--text-primary); background: var(--bg-panel); }
.tab-item.active { color: var(--text-primary); border-bottom-color: var(--accent, #94bddb); background: var(--bg-panel); }

.tab-name { max-width: 120px; overflow: hidden; text-overflow: ellipsis; }

.tab-close {
  width: 16px; height: 16px;
  display: flex; align-items: center; justify-content: center;
  border: none; background: none; color: var(--text-muted);
  cursor: pointer; border-radius: 4px; font-size: 14px; line-height: 1;
}
.tab-close:hover { background: rgba(148,189,219,0.12); color: var(--text-primary); }

.editor-container { flex: 1; overflow: hidden; }

.empty-state {
  flex: 1;
  display: flex;
  align-items: center;
  justify-content: center;
  background: var(--bg-primary);
  background-image:
    linear-gradient(rgba(216,222,230,0.25) 1px, transparent 1px),
    linear-gradient(90deg, rgba(216,222,230,0.25) 1px, transparent 1px);
  background-size: 48px 48px;
}

.empty-card {
  text-align: center;
  background: rgba(255,255,255,0.7);
  backdrop-filter: blur(16px);
  padding: 48px 64px;
  border-radius: 18px;
  box-shadow: 0 4px 24px rgba(0,0,0,0.04);
  border: 1px solid rgba(255,255,255,0.6);
}

.empty-icon-wrap {
  margin: 0 auto 24px;
  width: 80px; height: 80px;
  display: flex; align-items: center; justify-content: center;
  background: radial-gradient(circle, rgba(148,189,219,0.12) 0%, transparent 70%);
  border-radius: 50%;
}

.empty-icon { width: 56px; height: 56px; }
.empty-title { font-size: 16px; font-weight: 600; color: var(--text-primary); margin-bottom: 8px; }
.empty-hint { font-size: 13px; color: var(--text-muted); margin-bottom: 24px; }

.empty-actions { display: flex; gap: 10px; justify-content: center; }

.empty-btn {
  display: flex; align-items: center; gap: 6px;
  padding: 8px 18px; font-size: 12px; font-weight: 600;
  border-radius: 10px;
  cursor: pointer; transition: all 0.15s; font-family: inherit;
}

.empty-btn-primary {
  color: #FFFFFF;
  background: #B8D4E3;
  border: 1px solid #9FC5DA;
  box-shadow: 0 2px 6px rgba(184, 212, 227, 0.25);
}
.empty-btn-primary:hover {
  background: #9FC5DA;
  border-color: #8AB8CE;
  box-shadow: 0 2px 10px rgba(184, 212, 227, 0.4);
}

.empty-btn-secondary {
  color: #2E3440;
  background: #FFFFFF;
  border: 1px solid #C4CAD4;
  box-shadow: 0 1px 3px rgba(0,0,0,0.06);
}
.empty-btn-secondary:hover {
  background: #F7F9FC;
  border-color: #94BDDb;
  box-shadow: 0 2px 8px rgba(148,189,219,0.18);
}
</style>
