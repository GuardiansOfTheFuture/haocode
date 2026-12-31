<script setup lang="ts">
import { computed, nextTick, onMounted, ref, watch } from 'vue'
import {
  Check,
  ChevronDown,
  ChevronRight,
  ChevronsDownUp,
  Clipboard,
  Ellipsis,
  FileCode2,
  FilePlus2,
  Folder,
  FolderOpen,
  FolderPlus,
  PanelLeftClose,
  Pencil,
  RefreshCw,
  Search,
  Trash2,
  X,
} from 'lucide-vue-next'
import { contains, message, request } from './workspace'

interface Entry {
  path: string
  name: string
  is_dir: boolean
}
interface Hit {
  path: string
  line: number
  text: string
}
type Action = 'file' | 'directory' | 'rename' | 'delete'
const names = { file: '新建文件', directory: '新建文件夹', rename: '重命名或移动', delete: '删除' }
const props = defineProps<{
  root: string
  revision: number
  selected?: string
  protectedPaths: string[]
}>()
const emit = defineEmits<{
  select: [path: string, line?: number]
  changed: [from?: string, to?: string]
  busy: [value: boolean]
  hide: []
}>()
const folders = ref(new Map<string, Entry[]>())
const expanded = ref(new Set<string>())
const menu = ref<Entry>()
const query = ref('')
const matches = ref<Hit[]>([])
const searching = ref(false)
const error = ref('')
const busy = ref(false)
const field = ref<HTMLInputElement>()
const dialog = ref<{ action: Action; path: string; source?: Entry }>()
let version = 0

const rows = computed(() => {
  const entries: { item: Entry; depth: number }[] = []
  function append(path: string, depth: number) {
    for (const item of folders.value.get(path) ?? []) {
      entries.push({ item, depth })
      if (item.is_dir && expanded.value.has(item.path)) append(item.path, depth + 1)
    }
  }
  append('.', 0)
  return entries
})

async function load(path: string, token = version) {
  try {
    const url = '/api/files?path=' + encodeURIComponent(path)
    const { entries } = await request<{ entries: Entry[] }>(props.root, url)
    if (version !== token) return
    folders.value.set(
      path,
      entries.sort((a, b) => Number(b.is_dir) - Number(a.is_dir) || a.name.localeCompare(b.name)),
    )
    await Promise.all(
      entries
        .filter((item) => item.is_dir && expanded.value.has(item.path))
        .map((item) => load(item.path, token)),
    )
  } catch (cause) {
    if (version === token) error.value = message(cause)
  }
}

function refresh() {
  version++
  error.value = ''
  menu.value = undefined
  void load('.')
}

async function toggle(item: Entry) {
  menu.value = undefined
  if (!item.is_dir) return emit('select', item.path)
  if (expanded.value.delete(item.path)) return
  expanded.value.add(item.path)
  await load(item.path)
}

watch([query, () => props.revision], ([value], _, onCleanup) => {
  const q = value.trim()
  searching.value = !!q
  matches.value = []
  if (!q) return
  let active = true
  const timer = window.setTimeout(async () => {
    error.value = ''
    try {
      const url = '/api/search?q=' + encodeURIComponent(q)
      const [files, lines] = await Promise.all([
        request<{ matches: Hit[] }>(props.root, url + '&names=true'),
        request<{ matches: Hit[] }>(props.root, url),
      ])
      if (active) matches.value = [...files.matches, ...lines.matches]
    } catch (cause) {
      if (active) error.value = message(cause)
    } finally {
      if (active) searching.value = false
    }
  }, 240)
  onCleanup(() => {
    active = false
    clearTimeout(timer)
  })
})

async function begin(action: Action, source?: Entry) {
  if (busy.value) return
  error.value = ''
  menu.value = undefined
  const path = source?.path ?? ''
  dialog.value = {
    action,
    source,
    path: path && (action === 'directory' || action === 'file') ? path + '/' : path,
  }
  await nextTick()
  field.value?.focus()
  if (action === 'rename') field.value?.setSelectionRange(path.lastIndexOf('/') + 1, path.length)
}

async function submit() {
  if (!dialog.value || busy.value) return
  const { action, source } = dialog.value
  const path = dialog.value.path.trim().replace(/\\/g, '/')
  error.value = ''
  if (
    action !== 'delete' &&
    path.split('/').some((segment) => !segment || segment === '.' || segment === '..')
  ) {
    error.value = '请填写有效的项目相对路径'
    return
  }
  if (
    (action === 'delete' || action === 'rename') &&
    props.protectedPaths.some((value) => contains(source!.path, value))
  ) {
    error.value = '先保存或关闭受影响的文件，再继续操作'
    return
  }
  busy.value = true
  emit('busy', true)
  try {
    if (action === 'file') {
      await request(props.root, '/api/file', 'POST', { path, content: '', original: null })
    } else if (action === 'directory') {
      await request(props.root, '/api/directory', 'POST', { path })
    } else if (action === 'rename') {
      await request(props.root, '/api/rename', 'POST', { old_path: source!.path, new_path: path })
    } else {
      await request(props.root, '/api/file?path=' + encodeURIComponent(source!.path), 'DELETE')
    }
    if (action !== 'delete') {
      const parts = path.split('/')
      for (let i = 1; i < parts.length; i++) expanded.value.add(parts.slice(0, i).join('/'))
    }
    query.value = ''
    dialog.value = undefined
    emit(
      'changed',
      action === 'rename' || action === 'delete' ? source!.path : undefined,
      action === 'rename' ? path : undefined,
    )
    if (action === 'file') emit('select', path)
    refresh()
  } catch (cause) {
    error.value = message(cause)
  } finally {
    busy.value = false
    emit('busy', false)
  }
}

async function copyPath(path: string) {
  try {
    await navigator.clipboard.writeText(path)
    menu.value = undefined
  } catch {
    error.value = '复制失败，请检查剪贴板权限'
  }
}

onMounted(refresh)
watch(() => props.revision, refresh)
</script>

<template>
  <aside
    class="explorer"
    aria-label="项目文件"
    @keydown.esc="
      () => {
        menu = undefined
        if (!busy) dialog = undefined
      }
    "
  >
    <header>
      <button v-if="selected" title="隐藏文件树" aria-label="隐藏文件树" @click="emit('hide')">
        <PanelLeftClose />
      </button>
      <strong :title="root">{{ root.split(/[/\\]/).at(-1) || root }}</strong>
      <button title="新建文件" aria-label="新建文件" @click="begin('file')"><FilePlus2 /></button>
      <button title="新建文件夹" aria-label="新建文件夹" @click="begin('directory')"><FolderPlus /></button>
      <button title="折叠全部" aria-label="折叠全部" @click="expanded.clear()"><ChevronsDownUp /></button>
      <button title="刷新文件树" aria-label="刷新文件树" @click="refresh"><RefreshCw /></button>
    </header>
    <form v-if="dialog" @submit.prevent="submit">
      <label v-if="dialog.action !== 'delete'">
        {{ names[dialog.action] }}
        <input ref="field" v-model="dialog.path" required placeholder="项目相对路径" :disabled="busy" />
      </label>
      <p v-else>确定永久删除 {{ dialog.path }}{{ dialog.source?.is_dir ? ' 及所有子项' : '' }}？</p>
      <div class="tools">
        <button
          type="button"
          :disabled="busy"
          @click="
            () => {
              dialog = undefined
              error = ''
            }
          "
        >
          <X />取消
        </button>
        <button type="submit" :disabled="busy" :class="{ danger: dialog.action === 'delete' }">
          <Check />{{ dialog.action === 'delete' ? '删除' : '确认' }}
        </button>
      </div>
    </form>
    <label v-else class="query">
      <Search /><input v-model="query" type="search" placeholder="搜索项目" aria-label="搜索项目" />
    </label>
    <p v-if="error" class="danger" role="alert">{{ error }}</p>
    <div v-if="query.trim()" class="list">
      <p v-if="!matches.length">{{ searching ? '正在搜索…' : '没有匹配结果' }}</p>
      <button
        v-for="hit in matches"
        :key="hit.path + ':' + hit.line"
        class="hit"
        :title="hit.path"
        @click="emit('select', hit.path, hit.line)"
      >
        <span>{{ hit.path }}{{ hit.line ? ':' + hit.line : '' }}</span>
        <small v-if="hit.text">{{ hit.text }}</small>
      </button>
    </div>
    <div v-else class="list" @click.self="menu = undefined">
      <p v-if="!rows.length && !error">{{ folders.has('.') ? '项目目录为空' : '正在读取…' }}</p>
      <template v-for="{ item, depth } in rows" :key="item.path">
        <div class="entry" :class="{ selected: selected === item.path }" @contextmenu.prevent="menu = item">
          <button
            class="name"
            :style="{ paddingLeft: depth * 14 + 5 + 'px' }"
            :title="item.path"
            @click="toggle(item)"
          >
            <template v-if="item.is_dir">
              <ChevronDown v-if="expanded.has(item.path)" /><ChevronRight v-else />
              <FolderOpen v-if="expanded.has(item.path)" /><Folder v-else />
            </template>
            <FileCode2 v-else class="file-icon" />
            <span>{{ item.name }}</span>
          </button>
          <button
            class="more"
            :aria-label="'操作 ' + item.name"
            :aria-expanded="menu === item"
            @click="menu = menu === item ? undefined : item"
          >
            <Ellipsis />
          </button>
        </div>
        <div v-if="menu === item" class="menu">
          <button v-if="item.is_dir" @click="begin('file', item)"><FilePlus2 />新建文件</button>
          <button v-if="item.is_dir" @click="begin('directory', item)"><FolderPlus />新建文件夹</button>
          <button @click="copyPath(item.path)"><Clipboard />复制相对路径</button>
          <button @click="begin('rename', item)"><Pencil />重命名或移动</button>
          <button class="danger" @click="begin('delete', item)"><Trash2 />删除</button>
        </div>
      </template>
    </div>
  </aside>
</template>

<style scoped>
.explorer {
  display: flex;
  flex-direction: column;
  min-height: 0;
  overflow: hidden;
  background: var(--bg);
  color: var(--text);
  font-size: 12px;
}
header,
.tools,
.query,
.entry,
button {
  display: flex;
  align-items: center;
}
header {
  padding: 6px 8px;
  gap: 1px;
}
strong {
  flex: 1;
  padding: 0 5px;
  font-size: 13px;
}
button {
  font: inherit;
  color: var(--muted);
  padding: 6px;
  gap: 5px;
  border: 0;
  background: none;
  border-radius: 6px;
  cursor: pointer;
  text-align: left;
}
button:hover,
.entry:hover,
.selected {
  background: var(--hover);
  color: var(--text);
}
button:disabled {
  opacity: 0.5;
  cursor: wait;
}
strong,
span,
small {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
svg {
  flex: none;
  width: 14px;
  height: 14px;
  color: var(--muted);
}
.query {
  margin: 0 9px 7px;
  gap: 6px;
  padding: 0 8px;
  background: var(--surface);
  color: var(--muted);
  border: 1px solid var(--border);
  border-radius: 7px;
}
.query:focus-within,
form input:focus {
  border-color: var(--accent);
}
input {
  min-width: 0;
  width: 100%;
  padding: 7px 0;
  outline: none;
  background: none;
  color: var(--text);
  border: 0;
  font: inherit;
}
.list {
  flex: 1;
  overflow: auto;
  padding: 0 5px 12px;
}
.hit {
  display: block;
  width: 100%;
  color: var(--text);
}
.hit span,
small {
  display: block;
}
small {
  margin-top: 3px;
  font:
    12px Consolas,
    monospace;
  color: var(--muted);
}
.entry {
  border-radius: 6px;
}
.entry:hover .more,
.more:focus,
.more[aria-expanded='true'] {
  opacity: 1;
}
.more {
  opacity: 0;
}
.name {
  flex: 1;
  min-width: 0;
  color: var(--text);
  padding-block: 7px;
}
.name:hover {
  background: none;
}
.file-icon {
  margin-left: 19px;
}
.menu,
form {
  background: var(--surface);
  padding: 6px;
  border: 1px solid var(--border);
  border-radius: 7px;
  margin: 3px 5px 6px;
}
.menu button {
  width: 100%;
}
form {
  padding: 10px;
}
form input {
  margin-top: 6px;
  background: var(--bg);
  padding: 7px;
  border: 1px solid var(--border);
  border-radius: 5px;
  box-sizing: border-box;
}
.tools {
  justify-content: flex-end;
  margin-top: 4px;
}
p {
  color: var(--muted);
  padding: 8px;
  overflow-wrap: anywhere;
  margin: 0;
  line-height: 1.5;
}
.danger,
.danger svg {
  color: var(--red);
}
@media (hover: none) {
  .more {
    opacity: 1;
  }
}
</style>
