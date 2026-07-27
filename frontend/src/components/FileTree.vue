<script setup lang="ts">
import { ref, onMounted } from 'vue'

const emit = defineEmits<{
  select: [path: string]
}>()

interface FileEntry {
  name: string
  path: string
  is_dir: boolean
  size: number
}

const entries = ref<FileEntry[]>([])
const currentPath = ref('.')

const HIDDEN = new Set(['__pycache__', '.git', '.venv', 'node_modules', '.idea', '.vscode', 'egg-info', '.mimocode'])

async function loadFiles(path: string = '.') {
  const res = await fetch(`/api/files?path=${encodeURIComponent(path)}`)
  const data = await res.json()
  entries.value = (data.entries || []).filter((e: FileEntry) => {
    // 过滤以 . 开头的隐藏文件/目录
    if (e.name.startsWith('.')) return false
    // 过滤特定目录
    if (HIDDEN.has(e.name)) return false
    // 过滤 egg-info 目录
    if (e.name.endsWith('.egg-info')) return false
    return true
  })
  currentPath.value = path
}

function handleClick(entry: FileEntry) {
  if (entry.is_dir) {
    loadFiles(entry.path)
  } else {
    emit('select', entry.path)
  }
}

function goUp() {
  const parts = currentPath.value.split('/')
  parts.pop()
  loadFiles(parts.join('/') || '.')
}

onMounted(() => loadFiles())
</script>

<template>
  <div class="w-[240px] min-w-[200px] bg-secondary border-r border-border flex flex-col">
    <!-- Header -->
    <div class="px-3 py-2.5 border-b border-border flex items-center justify-between">
      <span class="text-xs font-semibold text-text-dim uppercase tracking-wider">Explorer</span>
      <button
        v-if="currentPath !== '.'"
        @click="goUp"
        class="text-text-dim hover:text-text text-xs px-1.5 py-0.5 rounded hover:bg-card"
      >
        ..
      </button>
    </div>

    <!-- File list -->
    <div class="flex-1 overflow-y-auto py-1">
      <div
        v-for="entry in entries"
        :key="entry.path"
        @click="handleClick(entry)"
        class="flex items-center gap-2 px-3 py-1.5 cursor-pointer hover:bg-card/60 transition-colors text-sm"
      >
        <span v-if="entry.is_dir" class="text-accent">
          <svg class="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
            <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2"
              d="M3 7v10a2 2 0 002 2h14a2 2 0 002-2V9a2 2 0 00-2-2h-6l-2-2H5a2 2 0 00-2 2z" />
          </svg>
        </span>
        <span v-else class="text-text-dim">
          <svg class="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
            <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2"
              d="M9 12h6m-6 4h6m2 5H7a2 2 0 01-2-2V5a2 2 0 012-2h5.586a1 1 0 01.707.293l5.414 5.414a1 1 0 01.293.707V19a2 2 0 01-2 2z" />
          </svg>
        </span>
        <span class="truncate text-text">{{ entry.name }}</span>
        <span v-if="!entry.is_dir" class="ml-auto text-xs text-text-dim">
          {{ formatSize(entry.size) }}
        </span>
      </div>
    </div>
  </div>
</template>

<script lang="ts">
function formatSize(bytes: number): string {
  if (bytes < 1024) return `${bytes}B`
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)}K`
  return `${(bytes / 1024 / 1024).toFixed(1)}M`
}
</script>
