<script setup lang="ts">
import { computed } from 'vue'

interface Entry {
  name: string
  path: string
  is_dir: boolean
  size: number
  children?: Entry[]
  loaded?: boolean
  expanded?: boolean
}

const props = defineProps<{
  entry: Entry
  level: number
  selectedPath: string
}>()

const emit = defineEmits<{
  click: [entry: Entry]
  contextmenu: [event: MouseEvent, entry: Entry]
}>()

const paddingLeft = computed(() => `${props.level * 16 + 4}px`)

function getIconColor(name: string, isDir: boolean): string {
  if (isDir) return '#C08B30'
  const ext = name.split('.').pop()?.toLowerCase() || ''
  const colors: Record<string, string> = {
    py: '#3572A5', js: '#F7DF1E', ts: '#3178C6', json: '#40B5A4',
    md: '#083FA1', html: '#E44D26', css: '#563D7C', vue: '#41B883',
    yaml: '#CB171E', yml: '#CB171E', toml: '#9C4121', txt: '#6D8086',
    rs: '#DEA584', go: '#00ADD8', sh: '#89E051', bat: '#C1F12E',
  }
  return colors[ext] || '#6D7588'
}

function handleClick() {
  emit('click', props.entry)
}

function handleContextMenu(e: MouseEvent) {
  emit('contextmenu', e, props.entry)
}
</script>

<template>
  <div class="tree-node">
    <!-- Current node -->
    <div
      class="file-entry"
      :class="{ selected: selectedPath === entry.path }"
      :style="{ paddingLeft }"
      @click="handleClick"
      @contextmenu="handleContextMenu"
    >
      <div class="icon-sm">
        <svg
          v-if="entry.is_dir"
          class="arrow"
          :class="{ open: entry.expanded }"
          fill="none"
          stroke="currentColor"
          stroke-width="2"
          viewBox="0 0 24 24"
        >
          <path stroke-linecap="round" stroke-linejoin="round" d="M9 5l7 7-7 7"/>
        </svg>
      </div>
      <div class="icon">
        <svg :style="{ color: getIconColor(entry.name, entry.is_dir) }" fill="currentColor" viewBox="0 0 24 24">
          <path
            v-if="entry.is_dir"
            d="M10 4H4c-1.1 0-2 .9-2 2v12c0 1.1.9 2 2 2h16c1.1 0 2-.9 2-2V8c0-1.1-.9-2-2-2h-8l-2-2z"
          />
          <template v-else>
            <path d="M14 2H6a2 2 0 00-2 2v16a2 2 0 002 2h12a2 2 0 002-2V8z"/>
            <path d="M14 2v6h6" fill="none" stroke="currentColor" stroke-width="1.5"/>
          </template>
        </svg>
      </div>
      <span class="name">{{ entry.name }}</span>
    </div>

    <!-- Children (recursive) -->
    <template v-if="entry.is_dir && entry.expanded && entry.children">
      <FileTreeNode
        v-for="child in entry.children"
        :key="child.path"
        :entry="child"
        :level="level + 1"
        :selected-path="selectedPath"
        @click="(e: Entry) => emit('click', e)"
        @contextmenu="(e: MouseEvent, entry: Entry) => emit('contextmenu', e, entry)"
      />
    </template>
  </div>
</template>

<style scoped>
.tree-node {
  /* No extra styling needed */
}

.file-entry {
  display: flex;
  align-items: center;
  gap: 4px;
  padding: 3px 8px;
  cursor: pointer;
  user-select: none;
  transition: background 0.15s;
  min-height: 26px;
}

.file-entry:hover {
  background: rgba(0, 0, 0, 0.04);
}

.file-entry.selected {
  background: rgba(184, 212, 227, 0.3);
}

.icon-sm {
  width: 16px;
  height: 16px;
  display: flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
}

.arrow {
  width: 12px;
  height: 12px;
  transition: transform 0.2s;
  color: #9BA3B5;
}

.arrow.open {
  transform: rotate(90deg);
}

.icon {
  width: 16px;
  height: 16px;
  display: flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
}

.icon svg {
  width: 14px;
  height: 14px;
}

.name {
  font-size: 13px;
  color: #2E3440;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
</style>
