<script setup lang="ts">
import { ref, onMounted, reactive } from 'vue'

const emit = defineEmits<{
  select: [path: string]
}>()

interface Entry {
  name: string; path: string; is_dir: boolean; size: number
  children?: Entry[]; loaded?: boolean; expanded?: boolean
}

const rootEntries = ref<Entry[]>([])
const selectedPath = ref('')

const ctxMenu = reactive({ show: false, x: 0, y: 0, entry: null as Entry | null })

// Hidden directories
const HIDDEN = new Set(['__pycache__', '.git', '.venv', 'node_modules', '.idea', '.vscode', 'egg-info'])

async function loadDir(path: string = '.'): Promise<Entry[]> {
  const res = await fetch(`/api/files?path=${encodeURIComponent(path)}`)
  const data = await res.json()
  return (data.entries || [])
    .filter((e: Entry) => !HIDDEN.has(e.name) && !e.name.endsWith('.egg-info'))
    .map((e: Entry) => ({ ...e, children: e.is_dir ? [] : undefined, loaded: false, expanded: false }))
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
    rootEntries.value = await loadDir('.')
  } else if (action === 'new-folder') {
    const name = prompt('New folder name:')
    if (!name) return
    const dir = entry.is_dir ? entry.path : entry.path.split('/').slice(0, -1).join('/')
    const folderPath = dir === '.' ? name : `${dir}/${name}`
    await fetch('/api/file', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ path: `${folderPath}/.keep`, content: '' }) })
    rootEntries.value = await loadDir('.')
  } else if (action === 'delete') {
    if (!confirm(`Delete "${entry.name}"?`)) return
    await fetch(`/api/file?path=${encodeURIComponent(entry.path)}`, { method: 'DELETE' })
    rootEntries.value = await loadDir('.')
  } else if (action === 'rename') {
    const newName = prompt('Rename to:', entry.name)
    if (!newName || newName === entry.name) return
    const dir = entry.path.split('/').slice(0, -1).join('/')
    const newPath = dir === '.' ? newName : `${dir}/${newName}`
    await fetch('/api/rename', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ old_path: entry.path, new_path: newPath }) })
    rootEntries.value = await loadDir('.')
  }
}

function getIconInfo(name: string, isDir: boolean): { color: string; svg: string } {
  if (isDir) return { color: '#D4A76A', svg: 'folder' }
  const ext = name.split('.').pop()?.toLowerCase() || ''

  // Python
  if (ext === 'py') return { color: '#3572A5', svg: 'python' }
  // JavaScript
  if (ext === 'js' || ext === 'jsx') return { color: '#f7df1e', svg: 'js' }
  // TypeScript
  if (ext === 'ts' || ext === 'tsx') return { color: '#3178c6', svg: 'ts' }
  // JSON
  if (ext === 'json') return { color: '#f5a623', svg: 'json' }
  // Markdown
  if (ext === 'md') return { color: '#083fa1', svg: 'markdown' }
  // HTML
  if (ext === 'html' || ext === 'htm') return { color: '#e34c26', svg: 'html' }
  // CSS
  if (ext === 'css' || ext === 'scss') return { color: '#563d7c', svg: 'css' }
  // Vue
  if (ext === 'vue') return { color: '#42b883', svg: 'vue' }
  // Images
  if (['png', 'jpg', 'jpeg', 'gif', 'svg', 'ico', 'webp'].includes(ext)) return { color: '#a074c4', svg: 'image' }
  // Config
  if (['toml', 'yaml', 'yml', 'ini', 'cfg', 'env'].includes(ext)) return { color: '#6d8086', svg: 'config' }
  // Log
  if (ext === 'log') return { color: '#e88b8b', svg: 'log' }
  // Text
  if (['txt', 'md'].includes(ext)) return { color: '#6d8086', svg: 'text' }
  // SQL
  if (ext === 'sql') return { color: '#e38c00', svg: 'db' }
  // Rust
  if (ext === 'rs') return { color: '#dea584', svg: 'code' }
  // Go
  if (ext === 'go') return { color: '#00ADD8', svg: 'code' }
  // Default
  return { color: '#6d8086', svg: 'file' }
}

onMounted(async () => {
  rootEntries.value = await loadDir('.')
  document.addEventListener('click', closeCtx)
})
</script>

<template>
  <div class="file-explorer">
    <!-- Recursive tree renderer -->
    <template v-for="entry in rootEntries" :key="entry.path">
      <div
        @click="handleClick(entry)"
        @contextmenu="onContextMenu($event, entry)"
        class="file-entry"
        :class="{ selected: selectedPath === entry.path }"
        style="padding-left: 8px"
      >
        <div class="icon-sm">
          <svg v-if="entry.is_dir" class="arrow" :class="{ open: entry.expanded }"
            fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24">
            <path stroke-linecap="round" stroke-linejoin="round" d="M9 5l7 7-7 7"/>
          </svg>
        </div>
        <div class="icon">
          <!-- Folder -->
          <svg v-if="entry.is_dir" style="color: #D4A76A" fill="currentColor" viewBox="0 0 24 24">
            <path d="M10 4H4c-1.1 0-2 .9-2 2v12c0 1.1.9 2 2 2h16c1.1 0 2-.9 2-2V8c0-1.1-.9-2-2-2h-8l-2-2z"/>
          </svg>
          <!-- Python -->
          <svg v-else-if="getIconInfo(entry.name, false).svg === 'python'" :style="{ color: '#3572A5' }" viewBox="0 0 24 24" fill="currentColor">
            <path d="M12 2C6.48 2 6 4.02 6 5.68v2.56C6 9.8 7.64 10 8 10h1.5c.82 0 1.5-.68 1.5-1.5V5.5c0-.28.22-.5.5-.5h3c.28 0 .5.22.5.5v6c0 .83-.67 1.5-1.5 1.5H11c-.83 0-1.5.67-1.5 1.5v2.5c0 .83.67 1.5 1.5 1.5h1.5c.83 0 1.5-.67 1.5-1.5v-.5c0-.28.22-.5.5-.5h3c.28 0 .5.22.5.5v2c0 1.66-1.34 3-3 3h-1c-1.66 0-3-1.34-3-3v-2.5c0-.83.67-1.5 1.5-1.5H13c.83 0 1.5-.67 1.5-1.5V10c0-1.66-1.34-3-3-3H8.5C7.12 7 6 5.88 6 4.5V4c0-.55.45-1 1-1h5c.55 0 1 .45 1 1s-.45 1-1 1H6"/>
          </svg>
          <!-- JS -->
          <svg v-else-if="getIconInfo(entry.name, false).svg === 'js'" style="color: #f7df1e" viewBox="0 0 24 24" fill="currentColor">
            <rect x="2" y="2" width="20" height="20" rx="3" fill="#f7df1e"/><text x="12" y="17" text-anchor="middle" font-size="12" font-weight="bold" fill="#000">JS</text>
          </svg>
          <!-- TS -->
          <svg v-else-if="getIconInfo(entry.name, false).svg === 'ts'" style="color: #3178c6" viewBox="0 0 24 24" fill="currentColor">
            <rect x="2" y="2" width="20" height="20" rx="3" fill="#3178c6"/><text x="12" y="17" text-anchor="middle" font-size="12" font-weight="bold" fill="#fff">TS</text>
          </svg>
          <!-- JSON -->
          <svg v-else-if="getIconInfo(entry.name, false).svg === 'json'" style="color: #f5a623" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
            <path d="M8 3H5a2 2 0 00-2 2v3m18 0V5a2 2 0 00-2-2h-3M3 16v3a2 2 0 002 2h3m10-5h3a2 2 0 012 2v3"/><text x="12" y="15" text-anchor="middle" font-size="8" fill="currentColor" stroke="none">{}</text>
          </svg>
          <!-- Markdown -->
          <svg v-else-if="getIconInfo(entry.name, false).svg === 'markdown'" style="color: #083fa1" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5">
            <rect x="3" y="3" width="18" height="18" rx="2"/><path d="M7 15V9l3 4 3-4v6M17 9v6" stroke-linecap="round" stroke-linejoin="round"/>
          </svg>
          <!-- HTML -->
          <svg v-else-if="getIconInfo(entry.name, false).svg === 'html'" style="color: #e34c26" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
            <path d="M16 18l6-6-6-6M8 6l-6 6 6 6"/>
          </svg>
          <!-- CSS -->
          <svg v-else-if="getIconInfo(entry.name, false).svg === 'css'" style="color: #563d7c" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
            <circle cx="12" cy="12" r="9"/><path d="M12 3v9l4 4"/>
          </svg>
          <!-- Vue -->
          <svg v-else-if="getIconInfo(entry.name, false).svg === 'vue'" style="color: #42b883" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5">
            <path d="M2 3h4l6 10.5L18 3h4L12 21z"/><path d="M6.5 3L12 12 17.5 3"/>
          </svg>
          <!-- Image -->
          <svg v-else-if="getIconInfo(entry.name, false).svg === 'image'" style="color: #a074c4" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5">
            <rect x="3" y="3" width="18" height="18" rx="2"/><circle cx="8.5" cy="8.5" r="1.5"/><path d="M21 15l-5-5L5 21"/>
          </svg>
          <!-- Config -->
          <svg v-else-if="getIconInfo(entry.name, false).svg === 'config'" style="color: #6d8086" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5">
            <circle cx="12" cy="12" r="3"/><path d="M19.4 15a1.65 1.65 0 00.33 1.82l.06.06a2 2 0 010 2.83 2 2 0 01-2.83 0l-.06-.06a1.65 1.65 0 00-1.82-.33 1.65 1.65 0 00-1 1.51V21a2 2 0 01-4 0v-.09A1.65 1.65 0 009 19.4a1.65 1.65 0 00-1.82.33l-.06.06a2 2 0 01-2.83 0 2 2 0 010-2.83l.06-.06A1.65 1.65 0 004.68 15a1.65 1.65 0 00-1.51-1H3a2 2 0 010-4h.09A1.65 1.65 0 004.6 9a1.65 1.65 0 00-.33-1.82l-.06-.06a2 2 0 010-2.83 2 2 0 012.83 0l.06.06A1.65 1.65 0 009 4.68a1.65 1.65 0 001-1.51V3a2 2 0 014 0v.09a1.65 1.65 0 001 1.51 1.65 1.65 0 001.82-.33l.06-.06a2 2 0 012.83 0 2 2 0 010 2.83l-.06.06A1.65 1.65 0 0019.4 9a1.65 1.65 0 001.51 1H21a2 2 0 010 4h-.09a1.65 1.65 0 00-1.51 1z"/>
          </svg>
          <!-- Log -->
          <svg v-else-if="getIconInfo(entry.name, false).svg === 'log'" style="color: #e88b8b" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5">
            <path d="M14 2H6a2 2 0 00-2 2v16a2 2 0 002 2h12a2 2 0 002-2V8z"/><path d="M14 2v6h6M8 13h8M8 17h5"/>
          </svg>
          <!-- DB -->
          <svg v-else-if="getIconInfo(entry.name, false).svg === 'db'" style="color: #e38c00" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5">
            <ellipse cx="12" cy="5" rx="9" ry="3"/><path d="M21 12c0 1.66-4 3-9 3s-9-1.34-9-3"/><path d="M3 5v14c0 1.66 4 3 9 3s9-1.34 9-3V5"/>
          </svg>
          <!-- Default file -->
          <svg v-else style="color: #6d8086" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5">
            <path d="M14 2H6a2 2 0 00-2 2v16a2 2 0 002 2h12a2 2 0 002-2V8z"/><path d="M14 2v6h6"/>
          </svg>
        </div>
        <span class="name">{{ entry.name }}</span>
      </div>

      <!-- Level 1 children -->
      <template v-if="entry.is_dir && entry.expanded">
        <div
          v-for="child in entry.children" :key="child.path"
          @click="handleClick(child)"
          @contextmenu="onContextMenu($event, child)"
          class="file-entry" :class="{ selected: selectedPath === child.path }"
          style="padding-left: 24px"
        >
          <div class="icon-sm">
            <svg v-if="child.is_dir" class="arrow" :class="{ open: child.expanded }"
              fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24">
              <path stroke-linecap="round" stroke-linejoin="round" d="M9 5l7 7-7 7"/>
            </svg>
          </div>
          <div class="icon">
            <svg v-if="child.is_dir" style="color: #D4A76A" fill="currentColor" viewBox="0 0 24 24">
              <path d="M10 4H4c-1.1 0-2 .9-2 2v12c0 1.1.9 2 2 2h16c1.1 0 2-.9 2-2V8c0-1.1-.9-2-2-2h-8l-2-2z"/>
            </svg>
            <svg v-else-if="getIconInfo(child.name, false).svg === 'python'" style="color: #3572A5" viewBox="0 0 24 24" fill="currentColor">
              <path d="M12 2C6.48 2 6 4.02 6 5.68v2.56C6 9.8 7.64 10 8 10h1.5c.82 0 1.5-.68 1.5-1.5V5.5c0-.28.22-.5.5-.5h3c.28 0 .5.22.5.5v6c0 .83-.67 1.5-1.5 1.5H11c-.83 0-1.5.67-1.5 1.5v2.5c0 .83.67 1.5 1.5 1.5h1.5c.83 0 1.5-.67 1.5-1.5v-.5c0-.28.22-.5.5-.5h3c.28 0 .5.22.5.5v2c0 1.66-1.34 3-3 3h-1c-1.66 0-3-1.34-3-3v-2.5c0-.83.67-1.5 1.5-1.5H13c.83 0 1.5-.67 1.5-1.5V10c0-1.66-1.34-3-3-3H8.5C7.12 7 6 5.88 6 4.5V4c0-.55.45-1 1-1h5c.55 0 1 .45 1 1s-.45 1-1 1H6"/>
            </svg>
            <svg v-else-if="getIconInfo(child.name, false).svg === 'js'" style="color: #f7df1e" viewBox="0 0 24 24" fill="currentColor">
              <rect x="2" y="2" width="20" height="20" rx="3" fill="#f7df1e"/><text x="12" y="17" text-anchor="middle" font-size="12" font-weight="bold" fill="#000">JS</text>
            </svg>
            <svg v-else-if="getIconInfo(child.name, false).svg === 'ts'" style="color: #3178c6" viewBox="0 0 24 24" fill="currentColor">
              <rect x="2" y="2" width="20" height="20" rx="3" fill="#3178c6"/><text x="12" y="17" text-anchor="middle" font-size="12" font-weight="bold" fill="#fff">TS</text>
            </svg>
            <svg v-else style="color: #6d8086" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5">
              <path d="M14 2H6a2 2 0 00-2 2v16a2 2 0 002 2h12a2 2 0 002-2V8z"/><path d="M14 2v6h6"/>
            </svg>
          </div>
          <span class="name">{{ child.name }}</span>
        </div>

        <!-- Level 2 children -->
        <template v-if="child.is_dir && child.expanded">
          <div
            v-for="sub in child.children" :key="sub.path"
            @click="handleClick(sub)"
            @contextmenu="onContextMenu($event, sub)"
            class="file-entry" :class="{ selected: selectedPath === sub.path }"
            style="padding-left: 40px"
          >
            <div class="icon-sm">
              <svg v-if="sub.is_dir" class="arrow" :class="{ open: sub.expanded }"
                fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24">
                <path stroke-linecap="round" stroke-linejoin="round" d="M9 5l7 7-7 7"/>
              </svg>
            </div>
            <div class="icon">
              <svg v-if="sub.is_dir" :style="{ color: '#D4A76A' }" fill="currentColor" viewBox="0 0 24 24">
                <path d="M10 4H4c-1.1 0-2 .9-2 2v12c0 1.1.9 2 2 2h16c1.1 0 2-.9 2-2V8c0-1.1-.9-2-2-2h-8l-2-2z"/>
              </svg>
              <svg v-else :style="{ color: getIcon(sub.name, false) }" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24">
                <path stroke-linecap="round" stroke-linejoin="round" d="M7 21h10a2 2 0 002-2V9.414a1 1 0 00-.293-.707l-5.414-5.414A1 1 0 0012.586 3H7a2 2 0 00-2 2v14a2 2 0 002 2z"/>
              </svg>
            </div>
            <span class="name">{{ sub.name }}</span>
          </div>

          <!-- Level 3 children -->
          <template v-if="sub.is_dir && sub.expanded">
            <div
              v-for="deep in sub.children" :key="deep.path"
              @click="handleClick(deep)"
              class="file-entry" :class="{ selected: selectedPath === deep.path }"
              style="padding-left: 56px"
            >
              <div class="icon-sm">
                <svg v-if="deep.is_dir" class="arrow" :class="{ open: deep.expanded }"
                  fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24">
                  <path stroke-linecap="round" stroke-linejoin="round" d="M9 5l7 7-7 7"/>
                </svg>
              </div>
              <div class="icon">
                <svg v-if="deep.is_dir" :style="{ color: '#D4A76A' }" fill="currentColor" viewBox="0 0 24 24">
                  <path d="M10 4H4c-1.1 0-2 .9-2 2v12c0 1.1.9 2 2 2h16c1.1 0 2-.9 2-2V8c0-1.1-.9-2-2-2h-8l-2-2z"/>
                </svg>
                <svg v-else :style="{ color: getIcon(deep.name, false) }" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24">
                  <path stroke-linecap="round" stroke-linejoin="round" d="M7 21h10a2 2 0 002-2V9.414a1 1 0 00-.293-.707l-5.414-5.414A1 1 0 0012.586 3H7a2 2 0 00-2 2v14a2 2 0 002 2z"/>
                </svg>
              </div>
              <span class="name">{{ deep.name }}</span>
            </div>
          </template>
        </template>
      </template>
    </template>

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
  overflow-y: auto;
  font-size: 13px;
  font-family: 'IBM Plex Sans', sans-serif;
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

.file-entry:hover {
  background: rgba(148, 189, 219, 0.1);
}

.file-entry.selected {
  background: rgba(148, 189, 219, 0.18);
}

.icon-sm { width: 16px; height: 16px; display: flex; align-items: center; justify-content: center; flex-shrink: 0; }
.icon { width: 16px; height: 16px; display: flex; align-items: center; justify-content: center; flex-shrink: 0; }

.arrow { width: 12px; height: 12px; color: #9BA3B5; transition: transform 0.15s; }
.arrow.open { transform: rotate(90deg); }

.name { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }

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
