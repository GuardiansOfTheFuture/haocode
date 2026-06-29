<script setup lang="ts">
import { ref, watch, onMounted, onUnmounted, nextTick } from 'vue'
import monaco from './MonacoLoader'

const props = defineProps<{ original: string; modified: string }>()

const container = ref<HTMLDivElement>()
let diffEditor: monaco.editor.IStandaloneDiffEditor | null = null

onMounted(async () => {
  await nextTick()
  if (!container.value) return

  diffEditor = monaco.editor.createDiffEditor(container.value, {
    readOnly: true,
    renderSideBySide: true,
    enableSplitViewResizing: true,
    minimap: { enabled: false },
    lineNumbers: 'on',
    scrollBeyondLastLine: false,
    fontSize: 13,
    fontFamily: "'JetBrains Mono', 'Fira Code', Consolas, 'Courier New', monospace",
    lineHeight: 20,
    padding: { top: 8, bottom: 8 },
    automaticLayout: true,
    ignoreTrimWhitespace: false,
    renderIndicators: true,
    scrollBeyondLastColumn: 5,
    wordWrap: 'off',
  })

  updateModels()
})

watch(() => [props.original, props.modified], () => updateModels())

function updateModels() {
  if (!diffEditor) return
  const orig = monaco.editor.createModel(props.original || '', 'plaintext')
  const mod = monaco.editor.createModel(props.modified || '', 'plaintext')
  diffEditor.setModel({ original: orig, modified: mod })
}

onUnmounted(() => diffEditor?.dispose())
</script>

<template>
  <div ref="container" class="w-full h-full"></div>
</template>
