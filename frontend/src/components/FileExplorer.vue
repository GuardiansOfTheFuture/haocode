<script setup lang="ts">
import { ref, onMounted, reactive, nextTick } from 'vue'

const emit = defineEmits<{
  select: [path: string]
  'new-file': [dir: string]
  'new-folder': [dir: string]
  'ai-analyze': [path: string]
}>()

interface Entry { name: string; path: string; is_dir: boolean; size: number; children?: Entry[]; loaded?: boolean }

const rootEntries = ref<Entry[]>([])
const expandedDirs = reactive(new Set<string>())
const selectedPath = ref('')

// Context menu
const ctxMenu = reactive({ show: false, x: 0, y: 0, entry: null as Entry | null })

async function loadDir(path: string = '.'): Promise<Entry[]> {
  const res = await fetch(`/api/files?path=${encodeURIComponent(path)}`)
  const data = await res.json()
  return (data.entries || []).map((e: Entry) => ({ ...e, children: e.is_dir ? [] : undefined, loaded: false }))
}

async function toggleDir(entry: Entry) {
  if (!entry.is_dir) {
    selectedPath.value = entry.path
    emit('select', entry.path)
    return
  }
  if (expandedDirs.has(entry.path)) {
    expandedDirs.delete(entry.path)
  } else {
    if (!entry.loaded) {
      entry.children = await loadDir(entry.path)
      entry.loaded = true
    }
    expandedDirs.add(entry.path)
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

function closeCtx() {
  ctxMenu.show = false
}

async function ctxAction(action: string) {
  const entry = ctxMenu.entry
  if (!entry) return
  ctxMenu.show = false

  if (action === 'copy-path') {
    await navigator.clipboard.writeText(entry.path)
    return
  }

  if (action === 'new-file') {
    const name = prompt('New file name:')
    if (!name) return
    const dir = entry.is_dir ? entry.path : entry.path.split('/').slice(0, -1).join('/')
    const filePath = dir === '.' ? name : `${dir}/${name}`
    await fetch('/api/file', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ path: filePath, content: '' }),
    })
    refreshRoot()
    return
  }

  if (action === 'new-folder') {
    const name = prompt('New folder name:')
    if (!name) return
    const dir = entry.is_dir ? entry.path : entry.path.split('/').slice(0, -1).join('/')
    const folderPath = dir === '.' ? name : `${dir}/${name}`
    await fetch('/api/file', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ path: `${folderPath}/.keep`, content: '' }),
    })
    refreshRoot()
    return
  }

  if (action === 'delete') {
    if (!confirm(`Delete "${entry.name}"?`)) return
    await fetch(`/api/file?path=${encodeURIComponent(entry.path)}`, { method: 'DELETE' })
    refreshRoot()
    return
  }

  if (action === 'rename') {
    const newName = prompt('Rename to:', entry.name)
    if (!newName || newName === entry.name) return
    const dir = entry.path.split('/').slice(0, -1).join('/')
    const newPath = dir === '.' ? newName : `${dir}/${newName}`
    await fetch('/api/rename', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ old_path: entry.path, new_path: newPath }),
    })
    refreshRoot()
    return
  }

  if (action === 'ai-analyze') {
    emit('ai-analyze', entry.path)
    return
  }
}

async function refreshRoot() {
  rootEntries.value = await loadDir('.')
  expandedDirs.clear()
}

function getIcon(name: string, isDir: boolean): { color: string } {
  if (isDir) return { color: '#c09553' }
  const ext = name.split('.').pop()?.toLowerCase() || ''
  const map: Record<string, string> = {
    py: '#3572A5', js: '#f1e05a', ts: '#3178c6', json: '#9c6b20',
    md: '#083fa1', html: '#e34c26', css: '#563d7c', toml: '#9c4121',
    yaml: '#cb171e', yml: '#cb171e', log: '#6d8086', txt: '#6d8086',
    sql: '#e38c00', rs: '#dea584', go: '#00ADD8', vue: '#41b883',
    svg: '#FFB13B', png: '#a074c4', jpg: '#a074c4',
  }
  return { color: map[ext] || '#6d8086' }
}

function formatSize(bytes: number): string {
  if (bytes < 1024) return `${bytes}B`
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)}K`
  return `${(bytes / 1024 / 1024).toFixed(1)}M`
}

onMounted(async () => {
  rootEntries.value = await loadDir('.')
  document.addEventListener('click', closeCtx)
})
</script>

<template>
  <div class="flex-1 overflow-y-auto text-[13px] font-mono relative">
    <!-- Recursive tree node -->
    <template v-for="entry in rootEntries" :key="entry.path">
      <div
        @click="handleClick(entry)"
        @contextmenu="onContextMenu($event, entry)"
        class="flex items-center gap-1.5 py-[3px] cursor-pointer transition-colors group"
        :class="selectedPath === entry.path ? 'bg-[#094771]' : 'hover:bg-[#2a2d2e]'"
        :style="{ paddingLeft: '8px' }"
      >
        <div class="w-[16px] h-[16px] flex items-center justify-center shrink-0">
          <svg v-if="entry.is_dir" class="w-[12px] h-[12px] text-[#888] transition-transform duration-100"
            :class="expandedDirs.has(entry.path) ? 'rotate-90' : ''"
            fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24">
            <path stroke-linecap="round" stroke-linejoin="round" d="M9 5l7 7-7 7" />
          </svg>
        </div>
        <div class="w-[16px] h-[16px] flex items-center justify-center shrink-0">
          <svg v-if="entry.is_dir && expandedDirs.has(entry.path)" class="w-[16px] h-[16px]" style="color:#c09553" fill="currentColor" viewBox="0 0 24 24">
            <path d="M20 6h-8l-2-2H4c-1.1 0-2 .9-2 2v12c0 1.1.9 2 2 2h16c1.1 0 2-.9 2-2V8c0-1.1-.9-2-2-2zm0 12H4V8h16v10z"/>
          </svg>
          <svg v-else-if="entry.is_dir" class="w-[16px] h-[16px]" style="color:#c09553" fill="currentColor" viewBox="0 0 24 24">
            <path d="M10 4H4c-1.1 0-2 .9-2 2v12c0 1.1.9 2 2 2h16c1.1 0 2-.9 2-2V8c0-1.1-.9-2-2-2h-8l-2-2z"/>
          </svg>
          <svg v-else class="w-[14px] h-[14px]" :style="{ color: getIcon(entry.name, false).color }" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24">
            <path stroke-linecap="round" stroke-linejoin="round" d="M7 21h10a2 2 0 002-2V9.414a1 1 0 00-.293-.707l-5.414-5.414A1 1 0 0012.586 3H7a2 2 0 00-2 2v14a2 2 0 002 2z"/>
          </svg>
        </div>
        <span class="truncate">{{ entry.name }}</span>
        <span v-if="!entry.is_dir" class="ml-auto text-[11px] text-[#5a5a5a] group-hover:text-[#777] shrink-0 tabular-nums pr-2">
          {{ formatSize(entry.size) }}
        </span>
      </div>

      <!-- Children -->
      <template v-if="entry.is_dir && expandedDirs.has(entry.path)">
        <div
          v-for="child in entry.children"
          :key="child.path"
          @click="handleClick(child)"
          @contextmenu="onContextMenu($event, child)"
          class="flex items-center gap-1.5 py-[3px] cursor-pointer transition-colors group"
          :class="selectedPath === child.path ? 'bg-[#094771]' : 'hover:bg-[#2a2d2e]'"
          :style="{ paddingLeft: '28px' }"
        >
          <div class="w-[16px] h-[16px] flex items-center justify-center shrink-0">
            <svg v-if="child.is_dir" class="w-[12px] h-[12px] text-[#888] transition-transform duration-100"
              :class="expandedDirs.has(child.path) ? 'rotate-90' : ''"
              fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24">
              <path stroke-linecap="round" stroke-linejoin="round" d="M9 5l7 7-7 7" />
            </svg>
          </div>
          <div class="w-[16px] h-[16px] flex items-center justify-center shrink-0">
            <svg v-if="child.is_dir" class="w-[16px] h-[16px]" style="color:#c09553" fill="currentColor" viewBox="0 0 24 24">
              <path d="M10 4H4c-1.1 0-2 .9-2 2v12c0 1.1.9 2 2 2h16c1.1 0 2-.9 2-2V8c0-1.1-.9-2-2-2h-8l-2-2z"/>
            </svg>
            <svg v-else class="w-[14px] h-[14px]" :style="{ color: getIcon(child.name, false).color }" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24">
              <path stroke-linecap="round" stroke-linejoin="round" d="M7 21h10a2 2 0 002-2V9.414a1 1 0 00-.293-.707l-5.414-5.414A1 1 0 0012.586 3H7a2 2 0 00-2 2v14a2 2 0 002 2z"/>
            </svg>
          </div>
          <span class="truncate">{{ child.name }}</span>
          <span v-if="!child.is_dir" class="ml-auto text-[11px] text-[#5a5a5a] group-hover:text-[#777] shrink-0 tabular-nums pr-2">
            {{ formatSize(child.size) }}
          </span>
        </div>
      </template>
    </template>

    <!-- Context Menu -->
    <div
      v-if="ctxMenu.show"
      class="fixed bg-[#252526] border border-[#454545] rounded shadow-xl py-1 z-50 text-[13px] min-w-[180px]"
      :style="{ left: ctxMenu.x + 'px', top: ctxMenu.y + 'px' }"
    >
      <div @click="ctxAction('new-file')" class="px-4 py-1.5 hover:bg-[#094771] cursor-pointer flex items-center gap-2">
        <span class="text-[#cccccc]">New File</span>
      </div>
      <div @click="ctxAction('new-folder')" class="px-4 py-1.5 hover:bg-[#094771] cursor-pointer flex items-center gap-2">
        <span class="text-[#cccccc]">New Folder</span>
      </div>
      <div class="h-px bg-[#454545] my-1"></div>
      <div @click="ctxAction('rename')" class="px-4 py-1.5 hover:bg-[#094771] cursor-pointer flex items-center gap-2">
        <span class="text-[#cccccc]">Rename</span>
      </div>
      <div @click="ctxAction('delete')" class="px-4 py-1.5 hover:bg-[#094771] cursor-pointer flex items-center gap-2">
        <span class="text-[#cc6666]">Delete</span>
      </div>
      <div class="h-px bg-[#454545] my-1"></div>
      <div @click="ctxAction('copy-path')" class="px-4 py-1.5 hover:bg-[#094771] cursor-pointer flex items-center gap-2">
        <span class="text-[#cccccc]">Copy Path</span>
      </div>
      <div class="h-px bg-[#454545] my-1"></div>
      <div @click="ctxAction('ai-analyze')" class="px-4 py-1.5 hover:bg-[#094771] cursor-pointer flex items-center gap-2">
        <svg class="w-[14px] h-[14px] text-[#3b82f6]" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24">
          <path stroke-linecap="round" stroke-linejoin="round" d="M9.663 17h4.673M12 3v1m6.364 1.636l-.707.707M21 12h-1M4 12H3m3.343-5.657l-.707-.707m2.828 9.9a5 5 0 117.072 0l-.548.547A3.374 3.374 0 0014 18.469V19a2 2 0 11-4 0v-.531c0-.895-.356-1.754-.988-2.386l-.548-.547z"/>
        </svg>
        <span class="text-[#3b82f6]">AI Analyze</span>
      </div>
    </div>
  </div>
</template>
