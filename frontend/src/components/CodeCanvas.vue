<script setup lang="ts">
import { onBeforeUnmount, onMounted, ref, watch } from 'vue'
import monaco from './MonacoLoader'
import type { Attachment, EditorTab } from './workspace'

const props = defineProps<{
  tab: EditorTab
  tabs: EditorTab[]
  readOnly: boolean
  target: { path: string; line?: number }
  disk?: string
}>()
const emit = defineEmits<{
  save: []
  selection: [range: string]
  attach: [value: Attachment]
}>()

interface DocumentState {
  model: monaco.editor.ITextModel
  view: monaco.editor.ICodeEditorViewState | null
}

const container = ref<HTMLDivElement>()
const comparison = ref<HTMLDivElement>()
const documents = new Map<EditorTab, DocumentState>()
let editor: monaco.editor.IStandaloneCodeEditor
let current: DocumentState | undefined
let diff: monaco.editor.IStandaloneDiffEditor | undefined
let baseline: monaco.editor.ITextModel | undefined
const theme = new MutationObserver(setTheme)

function setTheme() {
  monaco.editor.setTheme(document.documentElement.dataset.theme === 'dark' ? 'vs-dark' : 'vs')
}

function attach() {
  const source = props.disk !== undefined && diff ? diff.getModifiedEditor() : editor
  const selection = source.getSelection()
  const { path, content } = props.tab
  if (selection && !selection.isEmpty()) {
    emit('attach', {
      path,
      content: '',
      startLine: selection.startLineNumber,
      endLine: selection.endLineNumber - Number(selection.endColumn === 1),
      selectedCode: source.getModel()!.getValueInRange(selection),
    })
  } else emit('attach', { path, content })
}

function showFile() {
  if (!editor) return
  const { tab } = props
  const next = documents.get(tab)
  if (current && current !== next) current.view = editor.saveViewState()
  if (!next) {
    const uri = monaco.Uri.from({ scheme: 'file', path: '/' + tab.path })
    const language = tab.path.endsWith('.vue') ? 'html' : undefined
    const model = monaco.editor.createModel(tab.content, language, uri)
    documents.set(tab, { model, view: null })
    model.onDidChangeContent(() => {
      tab.content = model.getValue(undefined, true)
    })
  }
  current = documents.get(tab)!
  if (editor.getModel() !== current.model) {
    editor.setModel(current.model)
    if (current.view) editor.restoreViewState(current.view)
  }
  const { path, line } = props.target
  if (path === tab.path && line && line > 0) {
    editor.setPosition({ lineNumber: line, column: 1 })
    editor.revealLineInCenter(line)
  }
  editor.focus()
}

watch(
  () => props.tabs.map((tab) => tab.path),
  () => {
    for (const [tab, state] of documents) {
      if (!props.tabs.includes(tab) || state.model.uri.path !== '/' + tab.path) {
        if (current === state) {
          clearComparison()
          editor.setModel(null)
          current = undefined
        }
        state.model.dispose()
        documents.delete(tab)
      }
    }
    if (!current) showFile()
  },
)
watch(() => props.target, showFile, { flush: 'post' })
watch(
  () => props.tab.content,
  (content) => {
    const model = documents.get(props.tab)?.model
    if (model && model.getValue(undefined, true) !== content) model.setValue(content)
  },
)
watch(
  () => props.readOnly,
  (readOnly) => {
    editor.updateOptions({ readOnly })
    diff?.updateOptions({ readOnly })
  },
)

function connect(source: monaco.editor.IStandaloneCodeEditor) {
  source.addCommand(monaco.KeyMod.CtrlCmd | monaco.KeyCode.KeyS, () => emit('save'))
  source.addAction({
    id: 'haocode.attach',
    label: '附加到对话',
    contextMenuGroupId: 'navigation',
    keybindings: [monaco.KeyMod.CtrlCmd | monaco.KeyCode.KeyL],
    run: attach,
  })
  source.onDidChangeCursorSelection(({ selection }) => {
    if ((source === editor) !== (props.disk === undefined)) return
    const end = selection.endLineNumber - Number(selection.endColumn === 1)
    const start = selection.startLineNumber
    emit('selection', selection.isEmpty() ? '' : 'L' + start + (end > start ? '–' + end : ''))
  })
}

const options: monaco.editor.IStandaloneEditorConstructionOptions = {
  automaticLayout: true,
  fontSize: 13,
  lineHeight: 21,
  fontFamily: 'Consolas, "SFMono-Regular", monospace',
  minimap: { enabled: false },
  lineNumbersMinChars: 3,
  scrollBeyondLastLine: false,
  padding: { top: 12, bottom: 12 },
  renderLineHighlight: 'gutter',
  wordWrap: 'off',
  fixedOverflowWidgets: true,
  occurrencesHighlight: 'off', // Avoid stale highlight requests during fast tab changes.
}

function clearComparison() {
  diff?.setModel(null)
  baseline?.dispose()
  baseline = undefined
}

function compareDisk() {
  clearComparison()
  emit('selection', '')
  if (props.disk === undefined || !current) return
  baseline = monaco.editor.createModel(props.disk, current.model.getLanguageId())
  if (!diff) {
    diff = monaco.editor.createDiffEditor(comparison.value!, {
      ...options,
      readOnly: props.readOnly,
      renderSideBySide: true,
      renderSideBySideInlineBreakpoint: 760,
      originalEditable: false,
    })
    connect(diff.getModifiedEditor())
  }
  diff.setModel({ original: baseline, modified: current.model })
  diff.getModifiedEditor().focus()
}

watch(() => props.disk, compareDisk, { flush: 'post' })
onMounted(() => {
  editor = monaco.editor.create(container.value!, { ...options, model: null, readOnly: props.readOnly })
  connect(editor)
  theme.observe(document.documentElement, { attributes: true, attributeFilter: ['data-theme'] })
  setTheme()
  showFile()
  if (props.disk !== undefined) compareDisk()
})

onBeforeUnmount(() => {
  theme.disconnect()
  clearComparison()
  diff?.dispose()
  editor.dispose()
  for (const state of documents.values()) state.model.dispose()
})

defineExpose({ attach })
</script>

<template>
  <div v-show="disk === undefined" ref="container" class="editor-host"></div>
  <div v-show="disk !== undefined" ref="comparison" class="editor-host"></div>
</template>

<style scoped>
.editor-host {
  flex: 1;
  min-height: 0;
  min-width: 0;
  overflow: hidden;
}
</style>
