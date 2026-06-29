<script setup lang="ts">
import { ref, watch, onMounted, onUnmounted, nextTick } from 'vue'
import monaco from './MonacoLoader'

const props = defineProps<{
  original: string
  modified: string
  filePath: string
}>()

const emit = defineEmits<{ 'update:modified': [value: string] }>()

const container = ref<HTMLDivElement>()
let diffEditor: monaco.editor.IStandaloneDiffEditor | null = null

function getLang(path: string): string {
  const ext = path.split('.').pop()?.toLowerCase() || ''
  const map: Record<string, string> = {
    py: 'python', js: 'javascript', ts: 'typescript', tsx: 'typescript',
    jsx: 'javascript', json: 'json', html: 'html', css: 'css',
    md: 'markdown', rs: 'rust', go: 'go', sql: 'sql', vue: 'html',
  }
  return map[ext] || 'plaintext'
}

onMounted(async () => {
  await nextTick()
  if (!container.value) return

  diffEditor = monaco.editor.createDiffEditor(container.value, {
    readOnly: true,
    renderSideBySide: true,
    enableSplitViewResizing: true,
    renderOverviewRuler: true,
    minimap: { enabled: false },
    lineNumbers: 'on',
    scrollBeyondLastLine: false,
    fontSize: 13,
    fontFamily: "'JetBrains Mono', 'Fira Code', Consolas, monospace",
    lineHeight: 20,
    padding: { top: 8, bottom: 8 },
    automaticLayout: true,
    ignoreTrimWhitespace: false,
    renderIndicators: true,
  })

  updateModels()
})

watch(() => [props.original, props.modified, props.filePath], () => {
  updateModels()
})

function updateModels() {
  if (!diffEditor) return
  const lang = getLang(props.filePath)

  const originalModel = monaco.editor.createModel(props.original, lang)
  const modifiedModel = monaco.editor.createModel(props.modified, lang)

  diffEditor.setModel({ original: originalModel, modified: modifiedModel })

  // Scroll sync is automatic in Monaco DiffEditor
}

onUnmounted(() => {
  diffEditor?.dispose()
})
</script>

<template>
  <div ref="container" class="w-full h-full"></div>
</template>
