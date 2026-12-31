<script setup lang="ts">
import { computed, defineAsyncComponent, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { Check, Circle, FileDiff, PanelLeftOpen, Paperclip, RotateCw, Save, X } from 'lucide-vue-next'
import FileExplorer from './FileExplorer.vue'
import { contains, filename, isDirty, message, request, type Attachment, type EditorTab } from './workspace'

const CodeCanvas = defineAsyncComponent(() => import('./CodeCanvas.vue'))
const props = defineProps<{ root: string; revision: number }>()
const emit = defineEmits<{
  attach: [value: Attachment]
  changed: []
  dirty: [value: boolean]
}>()
const panel = ref<HTMLDivElement>()
const tabStrip = ref<HTMLDivElement>()
const editor = ref<InstanceType<typeof CodeCanvas>>()
const tabs = ref<EditorTab[]>([])
const target = ref<{ path: string; line?: number }>({ path: '' })
const active = computed(() => tabs.value.find((tab) => tab.path === target.value.path))
const disk = ref<string>()
const conflict = computed(() => disk.value !== undefined && disk.value !== active.value?.original)
const protectedPaths = computed(() =>
  tabs.value.filter((tab) => isDirty(tab) || tab.saving).map((tab) => tab.path),
)
const hasUnsaved = () => !!protectedPaths.value.length
const selection = ref('')
const error = ref('')
const loading = ref(false)
const busy = ref(false)
const confirm = ref<{ action: 'close' | 'reload'; tab: EditorTab }>()
const compact = ref(false)
const showFiles = ref(true)
const filesVisible = computed(() => !active.value || showFiles.value)
const resize = new ResizeObserver(([entry]) => {
  if (!entry || !entry.contentRect.width) return
  const narrow = entry.contentRect.width < 620
  if (compact.value !== narrow) showFiles.value = !narrow || !active.value
  compact.value = narrow
})
let navigation = 0
let readVersion = 0

function read(path: string) {
  return request<{ content: string }>(props.root, '/api/file?path=' + encodeURIComponent(path))
}

async function openFile(path: string, line?: number) {
  const token = ++navigation
  disk.value = undefined
  readVersion++
  error.value = ''
  confirm.value = undefined
  const existing = tabs.value.find((tab) => tab.path === path)
  loading.value = !existing
  if (!existing) {
    try {
      const { content } = await read(path)
      if (token !== navigation) return
      if (typeof content !== 'string' || content.includes('\0')) throw new Error('无法编辑二进制文件')
      tabs.value.push({ path, content, original: content })
    } catch (cause) {
      if (token === navigation) error.value = message(cause)
      return
    } finally {
      if (token === navigation) loading.value = false
    }
  }
  if (active.value?.path !== path) selection.value = ''
  target.value = { path, line }
  if (compact.value || (panel.value?.clientWidth ?? 0) < 620) showFiles.value = false
  await nextTick()
  tabStrip.value?.querySelector('.current')?.scrollIntoView({ block: 'nearest', inline: 'nearest' })
  if (existing) await checkDisk(existing)
}

// A disk update can arrive during editing or saving. Never replace a changed buffer.
async function checkDisk(tab: EditorTab, reload = false) {
  if (tab.saving || disk.value !== undefined) return
  const version = ++readVersion
  const { path, original, content: snapshot } = tab
  try {
    const { content } = await read(path)
    if (
      version !== readVersion ||
      tab.saving ||
      tab.path !== path ||
      original !== tab.original ||
      active.value !== tab
    )
      return
    if (typeof content !== 'string' || content.includes('\0')) throw new Error('无法编辑二进制文件')
    if (isDirty(tab) && (!reload || tab.content !== snapshot)) {
      tab.warning = original === content ? '' : '磁盘上的文件已更改，当前编辑尚未保存。'
      return
    }
    tab.content = tab.original = content
    tab.warning = ''
  } catch (cause) {
    if (version === readVersion && tab.path === path) tab.warning = message(cause)
  }
}

async function compare(tab: EditorTab) {
  if (disk.value !== undefined) {
    disk.value = undefined
    return
  }
  const version = ++readVersion
  try {
    const file = await read(tab.path)
    if (version === readVersion && active.value === tab) disk.value = file.content
  } catch (cause) {
    if (version === readVersion) tab.warning = message(cause)
  }
}

async function save(merge = false) {
  const tab = active.value
  if (!tab || busy.value || tab.saving || !isDirty(tab)) return
  if (conflict.value && !merge) {
    tab.warning = '请检查磁盘差异，确认无误后点击「保存合并结果」'
    return
  }
  const { path, content } = tab
  const original = merge ? disk.value : tab.original
  if (original === undefined) return
  error.value = ''
  confirm.value = undefined
  tab.saving = true
  readVersion++
  try {
    await request(props.root, '/api/file', 'POST', { path, content, original })
    tab.original = content
    tab.warning = ''
    if (active.value === tab) disk.value = undefined
    emit('changed')
  } catch (cause) {
    tab.warning = message(cause)
  } finally {
    tab.saving = false
  }
}

function discard(tab: EditorTab, action: 'close' | 'reload', confirmed = false) {
  if (tab.saving) return
  if (isDirty(tab) && !confirmed) {
    confirm.value = { action, tab }
    return
  }
  confirm.value = undefined
  if (action === 'reload') {
    disk.value = undefined
    void checkDisk(tab, true)
    return
  }
  const index = tabs.value.indexOf(tab)
  if (index < 0) return
  const selected = active.value === tab
  tabs.value.splice(index, 1)
  if (selected) {
    disk.value = undefined
    const next = tabs.value[index] ?? tabs.value[index - 1]
    if (next) void openFile(next.path)
    else {
      target.value = { path: '' }
      showFiles.value = true
    }
  }
}

function changed(from?: string, to?: string) {
  if (from) {
    navigation++
    readVersion++
    disk.value = undefined
    confirm.value = undefined
    loading.value = false
    const previous = active.value
    for (const tab of tabs.value.filter((tab) => contains(from, tab.path))) {
      if (to) tab.path = to + tab.path.slice(from.length)
      else tabs.value.splice(tabs.value.indexOf(tab), 1)
    }
    if (previous && contains(from, target.value.path)) {
      target.value = { path: to ? previous.path : (tabs.value[0]?.path ?? '') }
    }
  }
  emit('changed')
}

function beforeUnload(event: BeforeUnloadEvent) {
  if (hasUnsaved()) event.preventDefault()
}

watch(
  () => props.revision,
  () => {
    if (active.value) void checkDisk(active.value)
  },
)
watch(hasUnsaved, (value) => emit('dirty', value))
onMounted(() => {
  resize.observe(panel.value!)
  window.addEventListener('beforeunload', beforeUnload)
})
onBeforeUnmount(() => {
  navigation++
  readVersion++
  resize.disconnect()
  window.removeEventListener('beforeunload', beforeUnload)
  emit('dirty', false)
})

defineExpose({ openFile, hasUnsaved })
</script>

<template>
  <div ref="panel" class="workspace-panel" :class="{ split: active && !compact }">
    <div v-if="error" class="notice" role="alert">
      <span>{{ error }}</span
      ><button title="关闭" @click="error = ''"><X /></button>
    </div>
    <div v-if="loading" class="progress" role="status">正在打开文件…</div>
    <div class="body">
      <FileExplorer
        v-show="filesVisible"
        class="files"
        :root="root"
        :revision="revision"
        :selected="active?.path"
        :protected-paths="protectedPaths"
        @select="openFile"
        @busy="busy = $event"
        @hide="showFiles = false"
        @changed="changed"
      />
      <section v-if="active" v-show="!compact || !filesVisible" class="document" aria-label="代码编辑器">
        <header>
          <button
            v-if="!filesVisible"
            class="reveal"
            title="显示文件树"
            aria-label="显示文件树"
            @click="showFiles = true"
          >
            <PanelLeftOpen />
          </button>
          <div ref="tabStrip" class="tabs">
            <div v-for="tab in tabs" :key="tab.path" :class="{ current: active === tab }" class="tab">
              <button :title="tab.path" @click="openFile(tab.path)">
                <Circle v-if="isDirty(tab)" class="dot" aria-label="未保存" />{{ filename(tab.path) }}
              </button>
              <button
                :aria-label="'关闭 ' + tab.path"
                :disabled="tab.saving"
                @click="discard(tab, 'close')"
              >
                <X />
              </button>
            </div>
          </div>
        </header>
        <div v-if="confirm" class="notice" role="alert">
          <span>放弃 {{ filename(confirm.tab.path) }} 的未保存更改？</span>
          <button @click="confirm = undefined">取消</button>
          <button class="danger" @click="discard(confirm.tab, confirm.action, true)">放弃更改</button>
        </div>
        <div v-if="active.warning" class="notice" role="alert">{{ active.warning }}</div>
        <div class="tools">
          <span :title="active.path">{{ active.path }}</span>
          <button
            title="对比磁盘版本"
            aria-label="对比磁盘版本"
            :aria-pressed="disk !== undefined"
            :disabled="active.saving"
            @click="compare(active)"
          >
            <FileDiff />
          </button>
          <button
            title="重新从磁盘读取"
            aria-label="重新从磁盘读取"
            :disabled="active.saving"
            @click="discard(active, 'reload')"
          >
            <RotateCw />
          </button>
          <button
            v-if="!conflict"
            title="保存 (Ctrl+S)"
            :disabled="!isDirty(active) || busy || active.saving"
            @click="save()"
          >
            <Save v-if="isDirty(active)" /><Check v-else />
            {{ active.saving ? '正在保存' : isDirty(active) ? '保存' : '已保存' }}
          </button>
          <button class="attach" title="附加到对话 (Ctrl+L)" :disabled="!editor" @click="editor?.attach()">
            <Paperclip />{{ selection ? '附加 ' + selection : '附加文件' }}
          </button>
        </div>
        <div v-if="disk !== undefined" class="tools">
          <span>磁盘版本 → 当前编辑</span>
          <button
            v-if="conflict"
            :disabled="busy || active.saving || !isDirty(active)"
            title="用当前编辑结果替换对比中显示的磁盘版本"
            class="attach"
            @click="save(true)"
          >
            <Save />保存合并结果
          </button>
          <button aria-label="关闭差异" @click="disk = undefined"><X /></button>
        </div>
        <CodeCanvas
          ref="editor"
          :tab="active"
          :tabs="tabs"
          :target="target"
          :read-only="busy"
          :disk="disk"
          @save="save()"
          @attach="emit('attach', $event)"
          @selection="selection = $event"
        />
      </section>
    </div>
  </div>
</template>

<style scoped>
.workspace-panel {
  height: 100%;
  display: flex;
  flex-direction: column;
  min-height: 0;
  font-size: 12px;
  background: var(--bg);
  color: var(--text);
}
.body,
.document {
  flex: 1;
  display: flex;
  min-width: 0;
  min-height: 0;
}
.document {
  flex-direction: column;
}
.files {
  flex: 1;
  min-width: 0;
}
.split .files {
  flex: 0 0 clamp(205px, 26%, 310px);
  border-right: 1px solid var(--border);
}
header,
button,
.tabs,
.tab,
.tools,
.notice {
  display: flex;
  align-items: center;
}
header {
  background: var(--surface);
  border-bottom: 1px solid var(--border);
}
.tabs {
  flex: 1;
  overflow-x: auto;
  scrollbar-width: thin;
}
.tab {
  padding: 5px;
  border-right: 1px solid var(--border);
}
.current {
  background: var(--bg);
  box-shadow: inset 0 -2px var(--accent);
}
button {
  color: var(--muted);
  font: inherit;
  cursor: pointer;
  background: none;
  border: 0;
  border-radius: 5px;
  padding: 5px;
  gap: 4px;
  white-space: nowrap;
}
button:hover:not(:disabled) {
  color: var(--text);
  background: var(--hover);
}
button:disabled {
  opacity: 0.6;
  cursor: default;
}
.reveal {
  margin: 0 5px;
}
.current button {
  color: var(--text);
}
svg {
  width: 14px;
  height: 14px;
  flex: none;
}
.dot {
  width: 8px;
  height: 8px;
  color: var(--accent);
  fill: currentColor;
}
.tools,
.notice {
  gap: 4px;
  padding: 5px 8px;
  border-bottom: 1px solid var(--border);
  color: var(--muted);
}
.tools span,
.notice span {
  flex: 1;
  min-width: 0;
}
.tools span {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.attach,
button[aria-pressed='true'] {
  color: var(--text);
  background: var(--surface);
  padding-inline: 8px;
}
.notice {
  overflow-wrap: anywhere;
  line-height: 1.6;
}
.danger,
.notice {
  color: var(--red);
}
.progress {
  padding: 6px 10px;
  color: var(--muted);
}
</style>
