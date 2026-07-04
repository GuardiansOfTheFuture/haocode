<script setup lang="ts">
import { ref, computed, onMounted, reactive } from 'vue'

const emit = defineEmits<{
  select: [path: string]
}>()

interface Entry {
  name: string; path: string; is_dir: boolean; size: number
  children?: Entry[]; loaded?: boolean; expanded?: boolean
}

const rootEntry = ref<Entry | null>(null)
const selectedPath = ref('')
const searchQuery = ref('')

const ctxMenu = reactive({ show: false, x: 0, y: 0, entry: null as Entry | null })

const HIDDEN = new Set(['__pycache__', '.git', '.venv', 'node_modules', '.idea', '.vscode', 'egg-info'])

async function loadDir(path: string = '.'): Promise<Entry[]> {
  const res = await fetch(`/api/files?path=${encodeURIComponent(path)}`)
  const data = await res.json()
  return (data.entries || [])
    .filter((e: Entry) => !HIDDEN.has(e.name) && !e.name.endsWith('.egg-info'))
    .map((e: Entry) => ({ ...e, children: e.is_dir ? [] : undefined, loaded: false, expanded: false }))
}

async function initTree() {
  const entries = await loadDir('.')
  rootEntry.value = {
    name: 'ai-coding-agent',
    path: '.',
    is_dir: true,
    size: 0,
    children: entries,
    loaded: true,
    expanded: true,
  }
}

async function toggleDir(entry: Entry) {
  if (entry.expanded) {
    entry.expanded = false
  } else {
    if (!entry.loaded) {
      entry.children = await loadDir(entry.path)
      entry.loaded = true
    }
    entry.expanded = true
  }
}

function handleClick(entry: Entry) {
  selectedPath.value = entry.path
  ctxMenu.show = false
  if (entry.is_dir) {
    toggleDir(entry)
  } else {
    emit('select', entry.path)
  }
}

function onContextMenu(e: MouseEvent, entry: Entry) {
  e.preventDefault()
  selectedPath.value = entry.path
  ctxMenu.x = e.clientX
  ctxMenu.y = e.clientY
  ctxMenu.entry = entry
  ctxMenu.show = true
}

function closeCtx() { ctxMenu.show = false }

function collapseAll() {
  function collapse(entries: Entry[]) {
    for (const e of entries) {
      if (e.is_dir) { e.expanded = false; if (e.children) collapse(e.children) }
    }
  }
  if (rootEntry.value?.children) {
    collapse(rootEntry.value.children)
    rootEntry.value.expanded = true // keep root open
  }
}

async function refresh() {
  await initTree()
  selectedPath.value = ''
  searchQuery.value = ''
}

async function ctxAction(action: string) {
  const entry = ctxMenu.entry
  if (!entry) return
  ctxMenu.show = false

  if (action === 'copy-path') {
    await navigator.clipboard.writeText(entry.path)
  } else if (action === 'new-file') {
    const name = prompt('New file name:')
    if (!name) return
    const dir = entry.is_dir ? entry.path : entry.path.split('/').slice(0, -1).join('/')
    const filePath = dir === '.' ? name : `${dir}/${name}`
    await fetch('/api/file', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ path: filePath, content: '' }) })
    await initTree()
  } else if (action === 'new-folder') {
    const name = prompt('New folder name:')
    if (!name) return
    const dir = entry.is_dir ? entry.path : entry.path.split('/').slice(0, -1).join('/')
    const folderPath = dir === '.' ? name : `${dir}/${name}`
    await fetch('/api/file', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ path: `${folderPath}/.keep`, content: '' }) })
    await initTree()
  } else if (action === 'delete') {
    if (!confirm(`Delete "${entry.name}"?`)) return
    await fetch(`/api/file?path=${encodeURIComponent(entry.path)}`, { method: 'DELETE' })
    await initTree()
  } else if (action === 'rename') {
    const newName = prompt('Rename to:', entry.name)
    if (!newName || newName === entry.name) return
    const dir = entry.path.split('/').slice(0, -1).join('/')
    const newPath = dir === '.' ? newName : `${dir}/${newName}`
    await fetch('/api/rename', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ old_path: entry.path, new_path: newPath }) })
    await initTree()
  }
}

// --- Icon helpers ---
function getIconColor(name: string, isDir: boolean): string {
  if (isDir) return '#C08B30'
  const ext = name.split('.').pop()?.toLowerCase() || ''
  const map: Record<string, string> = {
    py: '#3572A5', js: '#F7DF1E', jsx: '#F7DF1E',
    ts: '#3178C6', tsx: '#3178C6',
    json: '#F5A623', md: '#083FA1',
    html: '#E34C26', htm: '#E34C26',
    css: '#563D7C', scss: '#563D7C',
    vue: '#42B883',
    toml: '#6D8086', yaml: '#6D8086', yml: '#6D8086',
    ini: '#6D8086', cfg: '#6D8086', env: '#6D8086',
    log: '#E88B8B', txt: '#6D8086',
    sql: '#E38C00', rs: '#DEA584', go: '#00ADD8',
    png: '#A074C4', jpg: '#A074C4', jpeg: '#A074C4',
    gif: '#A074C4', svg: '#A074C4', ico: '#A074C4', webp: '#A074C4',
  }
  return map[ext] || '#6D8086'
}

function getIconType(name: string, isDir: boolean): string {
  if (isDir) return 'folder'
  const ext = name.split('.').pop()?.toLowerCase() || ''
  const map: Record<string, string> = {
    py: 'python', js: 'js', jsx: 'js', ts: 'ts', tsx: 'ts',
    json: 'json', md: 'markdown', html: 'html', htm: 'html',
    css: 'css', scss: 'css', vue: 'vue',
    toml: 'config', yaml: 'config', yml: 'config', ini: 'config', cfg: 'config', env: 'config',
    log: 'log', txt: 'text', sql: 'db',
    rs: 'code', go: 'code',
    png: 'image', jpg: 'image', jpeg: 'image', gif: 'image', svg: 'image', ico: 'image', webp: 'image',
  }
  return map[ext] || 'file'
}

// Search filter
function matchesSearch(entry: Entry): boolean {
  if (!searchQuery.value) return true
  const q = searchQuery.value.toLowerCase()
  if (entry.name.toLowerCase().includes(q)) return true
  if (entry.is_dir && entry.children) {
    return entry.children.some(c => matchesSearch(c))
  }
  return false
}

const filteredRootChildren = computed(() => {
  if (!rootEntry.value?.children) return []
  if (!searchQuery.value) return rootEntry.value.children
  return rootEntry.value.children.filter(c => matchesSearch(c))
})

onMounted(async () => {
  await initTree()
  document.addEventListener('click', closeCtx)
})
</script>

<template>
  <div class="file-explorer">
    <!-- Toolbar -->
    <div class="explorer-toolbar">
      <div class="search-wrap">
        <svg class="search-icon" width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
          <circle cx="11" cy="11" r="8"/><path d="M21 21l-4.35-4.35"/>
        </svg>
        <input v-model="searchQuery" class="search-input" placeholder="Filter files..." type="text" />
      </div>
      <div class="toolbar-actions">
        <button class="toolbar-btn" @click="collapseAll" title="Collapse all folders">
          <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
            <path d="M4 14h16M4 10h16"/>
          </svg>
        </button>
        <button class="toolbar-btn" @click="refresh" title="Refresh file tree">
          <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
            <path d="M1 4v6h6"/><path d="M23 20v-6h-6"/><path d="M20.49 9A9 9 0 005.64 5.64L1 10m22 4l-4.64 4.36A9 9 0 013.51 15"/>
          </svg>
        </button>
      </div>
    </div>

    <!-- File tree -->
    <div class="file-tree" v-if="rootEntry">
      <!-- Root node -->
      <div
        @click="handleClick(rootEntry)"
        @contextmenu="onContextMenu($event, rootEntry)"
        class="file-entry root-entry"
        :class="{ selected: selectedPath === rootEntry.path }"
      >
        <div class="icon-sm">
          <svg class="arrow" :class="{ open: rootEntry.expanded }" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24">
            <path stroke-linecap="round" stroke-linejoin="round" d="M9 5l7 7-7 7"/>
          </svg>
        </div>
        <div class="icon">
          <svg style="color: #C08B30" fill="currentColor" viewBox="0 0 24 24">
            <path d="M10 4H4c-1.1 0-2 .9-2 2v12c0 1.1.9 2 2 2h16c1.1 0 2-.9 2-2V8c0-1.1-.9-2-2-2h-8l-2-2z"/>
          </svg>
        </div>
        <span class="name root-name">{{ rootEntry.name }}</span>
      </div>

      <!-- Children (rendered recursively) -->
      <template v-if="rootEntry.expanded && rootEntry.children">
        <template v-for="entry in filteredRootChildren" :key="entry.path">
          <!-- Level 0 -->
          <div
            @click="handleClick(entry)"
            @contextmenu="onContextMenu($event, entry)"
            class="file-entry"
            :class="{ selected: selectedPath === entry.path }"
            style="padding-left: 20px"
          >
            <div class="icon-sm">
              <svg v-if="entry.is_dir" class="arrow" :class="{ open: entry.expanded }" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24">
                <path stroke-linecap="round" stroke-linejoin="round" d="M9 5l7 7-7 7"/>
              </svg>
            </div>
            <div class="icon">
              <svg :style="{ color: getIconColor(entry.name, entry.is_dir) }" fill="currentColor" viewBox="0 0 24 24">
                <path v-if="entry.is_dir" d="M10 4H4c-1.1 0-2 .9-2 2v12c0 1.1.9 2 2 2h16c1.1 0 2-.9 2-2V8c0-1.1-.9-2-2-2h-8l-2-2z"/>
                <template v-else>
                  <rect v-if="getIconType(entry.name, false) === 'js' || getIconType(entry.name, false) === 'ts'" x="2" y="2" width="20" height="20" rx="3" :fill="getIconColor(entry.name, false)"/>
                  <text v-if="getIconType(entry.name, false) === 'js'" x="12" y="17" text-anchor="middle" font-size="12" font-weight="bold" fill="#000">JS</text>
                  <text v-else-if="getIconType(entry.name, false) === 'ts'" x="12" y="17" text-anchor="middle" font-size="12" font-weight="bold" fill="#fff">TS</text>
                  <path v-else d="M14 2H6a2 2 0 00-2 2v16a2 2 0 002 2h12a2 2 0 002-2V8z"/>
                  <path v-if="getIconType(entry.name, false) === 'file'" d="M14 2v6h6" fill="none" stroke="currentColor" stroke-width="1.5"/>
                </template>
              </svg>
            </div>
            <span class="name">{{ entry.name }}</span>
          </div>

          <!-- Level 1 children -->
          <template v-if="entry.is_dir && entry.expanded && entry.children">
            <template v-for="child in entry.children" :key="child.path">
              <div
                @click="handleClick(child)"
                @contextmenu="onContextMenu($event, child)"
                class="file-entry" :class="{ selected: selectedPath === child.path }"
                style="padding-left: 36px"
              >
                <div class="icon-sm">
                  <svg v-if="child.is_dir" class="arrow" :class="{ open: child.expanded }" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24">
                    <path stroke-linecap="round" stroke-linejoin="round" d="M9 5l7 7-7 7"/>
                  </svg>
                </div>
                <div class="icon">
                  <svg :style="{ color: getIconColor(child.name, child.is_dir) }" fill="currentColor" viewBox="0 0 24 24">
                    <path v-if="child.is_dir" d="M10 4H4c-1.1 0-2 .9-2 2v12c0 1.1.9 2 2 2h16c1.1 0 2-.9 2-2V8c0-1.1-.9-2-2-2h-8l-2-2z"/>
                    <template v-else>
                      <rect v-if="getIconType(child.name, false) === 'js' || getIconType(child.name, false) === 'ts'" x="2" y="2" width="20" height="20" rx="3" :fill="getIconColor(child.name, false)"/>
                      <text v-if="getIconType(child.name, false) === 'js'" x="12" y="17" text-anchor="middle" font-size="12" font-weight="bold" fill="#000">JS</text>
                      <text v-else-if="getIconType(child.name, false) === 'ts'" x="12" y="17" text-anchor="middle" font-size="12" font-weight="bold" fill="#fff">TS</text>
                      <path v-else d="M14 2H6a2 2 0 00-2 2v16a2 2 0 002 2h12a2 2 0 002-2V8z"/>
                      <path v-if="getIconType(child.name, false) === 'file'" d="M14 2v6h6" fill="none" stroke="currentColor" stroke-width="1.5"/>
                    </template>
                  </svg>
                </div>
                <span class="name">{{ child.name }}</span>
              </div>

              <!-- Level 2 children -->
              <template v-if="child.is_dir && child.expanded && child.children">
                <template v-for="sub in child.children" :key="sub.path">
                  <div
                    @click="handleClick(sub)"
                    @contextmenu="onContextMenu($event, sub)"
                    class="file-entry" :class="{ selected: selectedPath === sub.path }"
                    style="padding-left: 52px"
                  >
                    <div class="icon-sm">
                      <svg v-if="sub.is_dir" class="arrow" :class="{ open: sub.expanded }" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24">
                        <path stroke-linecap="round" stroke-linejoin="round" d="M9 5l7 7-7 7"/>
                      </svg>
                    </div>
                    <div class="icon">
                      <svg :style="{ color: getIconColor(sub.name, sub.is_dir) }" fill="currentColor" viewBox="0 0 24 24">
                        <path v-if="sub.is_dir" d="M10 4H4c-1.1 0-2 .9-2 2v12c0 1.1.9 2 2 2h16c1.1 0 2-.9 2-2V8c0-1.1-.9-2-2-2h-8l-2-2z"/>
                        <path v-else d="M14 2H6a2 2 0 00-2 2v16a2 2 0 002 2h12a2 2 0 002-2V8z"/>
                      </svg>
                    </div>
                    <span class="name">{{ sub.name }}</span>
                  </div>

                  <!-- Level 3 children -->
                  <template v-if="sub.is_dir && sub.expanded && sub.children">
                    <div
                      v-for="deep in sub.children" :key="deep.path"
                      @click="handleClick(deep)"
                      class="file-entry" :class="{ selected: selectedPath === deep.path }"
                      style="padding-left: 68px"
                    >
                      <div class="icon-sm">
                        <svg v-if="deep.is_dir" class="arrow" :class="{ open: deep.expanded }" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24">
                          <path stroke-linecap="round" stroke-linejoin="round" d="M9 5l7 7-7 7"/>
                        </svg>
                      </div>
                      <div class="icon">
                        <svg :style="{ color: getIconColor(deep.name, deep.is_dir) }" fill="currentColor" viewBox="0 0 24 24">
                          <path v-if="deep.is_dir" d="M10 4H4c-1.1 0-2 .9-2 2v12c0 1.1.9 2 2 2h16c1.1 0 2-.9 2-2V8c0-1.1-.9-2-2-2h-8l-2-2z"/>
                          <path v-else d="M14 2H6a2 2 0 00-2 2v16a2 2 0 002 2h12a2 2 0 002-2V8z"/>
                        </svg>
                      </div>
                      <span class="name">{{ deep.name }}</span>
                    </div>
                  </template>
                </template>
              </template>
            </template>
          </template>
        </template>
      </template>
    </div>

    <!-- Context Menu -->
    <Teleport to="body">
      <div v-if="ctxMenu.show" class="ctx-menu" :style="{ left: ctxMenu.x + 'px', top: ctxMenu.y + 'px' }">
        <div @click="ctxAction('new-file')" class="ctx-item">New File</div>
        <div @click="ctxAction('new-folder')" class="ctx-item">New Folder</div>
        <div class="ctx-divider"></div>
        <div @click="ctxAction('rename')" class="ctx-item">Rename</div>
        <div @click="ctxAction('delete')" class="ctx-item danger">Delete</div>
        <div class="ctx-divider"></div>
        <div @click="ctxAction('copy-path')" class="ctx-item">Copy Path</div>
      </div>
    </Teleport>
  </div>
</template>

<style scoped>
.file-explorer {
  flex: 1;
  display: flex;
  flex-direction: column;
  overflow: hidden;
  font-size: 13px;
  font-family: 'IBM Plex Sans', sans-serif;
}

/* Toolbar */
.explorer-toolbar {
  display: flex;
  align-items: center;
  gap: 6px;
  padding: 6px 8px;
  border-bottom: 1px solid #E8ECF0;
  flex-shrink: 0;
}

.search-wrap {
  flex: 1;
  position: relative;
  display: flex;
  align-items: center;
}

.search-icon {
  position: absolute;
  left: 8px;
  color: #9BA3B5;
  pointer-events: none;
}

.search-input {
  width: 100%;
  padding: 5px 8px 5px 26px;
  background: #F4F6FA;
  border: 1px solid #E8ECF0;
  border-radius: 6px;
  font-size: 11px;
  color: #2E3440;
  outline: none;
  transition: border-color 0.15s;
  font-family: inherit;
}

.search-input:focus { border-color: #94BDDb; }
.search-input::placeholder { color: #C4CAD4; }

.toolbar-actions {
  display: flex;
  gap: 2px;
}

.toolbar-btn {
  width: 26px;
  height: 26px;
  display: flex;
  align-items: center;
  justify-content: center;
  border: none;
  background: none;
  color: #9BA3B5;
  cursor: pointer;
  border-radius: 6px;
  transition: all 0.15s;
}

.toolbar-btn:hover {
  background: rgba(148, 189, 219, 0.15);
  color: #2E3440;
}

/* Tree */
.file-tree {
  flex: 1;
  overflow-y: auto;
  padding: 4px 0;
}

.file-entry {
  display: flex;
  align-items: center;
  gap: 6px;
  padding: 3px 8px;
  cursor: pointer;
  transition: background 0.1s;
  color: #2E3440;
  border-radius: 6px;
  margin: 0 4px;
}

.file-entry:hover { background: rgba(148, 189, 219, 0.1); }
.file-entry.selected { background: rgba(148, 189, 219, 0.18); }

.root-entry {
  font-weight: 600;
  padding: 4px 8px;
}

.root-name { font-size: 12px; letter-spacing: 0.2px; }

.icon-sm { width: 16px; height: 16px; display: flex; align-items: center; justify-content: center; flex-shrink: 0; }
.icon { width: 16px; height: 16px; display: flex; align-items: center; justify-content: center; flex-shrink: 0; }

.arrow { width: 12px; height: 12px; color: #6D7588; transition: transform 0.15s; }
.arrow.open { transform: rotate(90deg); }

.name { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }

/* Context Menu */
.ctx-menu {
  position: fixed;
  background: #FFFFFF;
  border: 1px solid #E8ECF0;
  border-radius: 10px;
  box-shadow: 0 4px 20px rgba(0,0,0,0.08);
  padding: 4px 0;
  z-index: 200;
  min-width: 160px;
}

.ctx-item {
  padding: 8px 14px;
  font-size: 13px;
  color: #2E3440;
  cursor: pointer;
  transition: background 0.1s;
}

.ctx-item:hover { background: rgba(148,189,219,0.12); }
.ctx-item.danger { color: #DC2626; }
.ctx-divider { height: 1px; background: #E8ECF0; margin: 4px 0; }
</style>
