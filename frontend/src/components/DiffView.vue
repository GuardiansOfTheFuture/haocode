<script setup lang="ts">
import { computed, ref, onMounted, onUnmounted } from 'vue'
import * as Diff from 'diff'

const props = defineProps<{
  original: string
  modified: string
}>()

const emit = defineEmits<{
  'apply-all': []
  'revert-all': []
}>()

const fileName = defineModel<string>('fileName', { default: '' })
const containerRef = ref<HTMLDivElement>()

// Prevent horizontal wheel events from leaking to parent
function onWheel(e: WheelEvent) {
  if (Math.abs(e.deltaX) > Math.abs(e.deltaY)) {
    e.stopPropagation()
  }
}

onMounted(() => { containerRef.value?.addEventListener('wheel', onWheel, { passive: false }) })
onUnmounted(() => { containerRef.value?.removeEventListener('wheel', onWheel) })

// Compute diff
const diffResult = computed(() => {
  if (!props.original && !props.modified) return []
  return Diff.diffLines(props.original, props.modified)
})

// Stats — detect "changed" lines (paired remove+add)
const stats = computed(() => {
  let added = 0
  let removed = 0
  const parts = diffResult.value
  for (let i = 0; i < parts.length; i++) {
    if (parts[i].added) added += parts[i].count || 0
    else if (parts[i].removed) removed += parts[i].count || 0
  }
  const changed = Math.min(added, removed)
  const netAdded = added - changed
  const netRemoved = removed - changed
  return { added, removed, changed, netAdded, netRemoved }
})

// Build side-by-side lines — only changed regions with 2 lines of context
const sideBySide = computed(() => {
  const left: Array<{ type: 'removed' | 'context' | 'collapsed'; content: string; lineNum?: number }> = []
  const right: Array<{ type: 'added' | 'context' | 'collapsed'; content: string; lineNum?: number }> = []

  // First, build full line arrays with line numbers
  const allLeft: Array<{ content: string; lineNum: number; changed: boolean }> = []
  const allRight: Array<{ content: string; lineNum: number; changed: boolean }> = []

  let leftLine = 1
  let rightLine = 1

  for (const part of diffResult.value) {
    const lines = part.value.split('\n').filter(l => l !== '')
    if (part.added) {
      for (const line of lines) {
        allRight.push({ content: line, lineNum: rightLine++, changed: true })
        allLeft.push({ content: '', lineNum: 0, changed: true })
      }
    } else if (part.removed) {
      for (const line of lines) {
        allLeft.push({ content: line, lineNum: leftLine++, changed: true })
        allRight.push({ content: '', lineNum: 0, changed: true })
      }
    } else {
      for (const line of lines) {
        allLeft.push({ content: line, lineNum: leftLine++, changed: false })
        allRight.push({ content: line, lineNum: rightLine++, changed: false })
      }
    }
  }

  // Find regions of change and include context
  const CONTEXT = 2
  const included = new Set<number>()

  for (let i = 0; i < allLeft.length; i++) {
    if (allLeft[i].changed || allRight[i].changed) {
      for (let j = Math.max(0, i - CONTEXT); j <= Math.min(allLeft.length - 1, i + CONTEXT); j++) {
        included.add(j)
      }
    }
  }

  let lastIdx = -1
  for (let i = 0; i < allLeft.length; i++) {
    if (!included.has(i)) continue

    // Insert separator for gaps
    if (lastIdx >= 0 && i > lastIdx + 1) {
      left.push({ type: 'collapsed', content: `···`, lineNum: undefined })
      right.push({ type: 'collapsed', content: `···`, lineNum: undefined })
    }
    lastIdx = i

    const l = allLeft[i]
    const r = allRight[i]

    if (l.changed && l.content) {
      left.push({ type: 'removed', content: l.content, lineNum: l.lineNum })
    } else if (l.changed && !l.content) {
      left.push({ type: 'context', content: '', lineNum: undefined })
    } else {
      left.push({ type: 'context', content: l.content, lineNum: l.lineNum })
    }

    if (r.changed && r.content) {
      right.push({ type: 'added', content: r.content, lineNum: r.lineNum })
    } else if (r.changed && !r.content) {
      right.push({ type: 'context', content: '', lineNum: undefined })
    } else {
      right.push({ type: 'context', content: r.content, lineNum: r.lineNum })
    }
  }

  return { left, right }
})
</script>

<template>
  <div class="diff-container" ref="containerRef">
    <!-- Title Bar -->
    <div class="diff-title-bar">
      <div class="diff-title-left">
        <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="#94bddb" stroke-width="1.5">
          <path d="M8 7h12m0 0l-4-4m4 4l-4 4m0 6H4m0 0l4 4m-4-4l4-4"/>
        </svg>
        <span class="diff-title-text">Code Diff</span>
        <span class="diff-file-name" v-if="fileName">{{ fileName }}</span>
      </div>
      <div class="diff-title-right">
        <span class="stat" v-if="stats.changed > 0">
          <svg width="10" height="10" viewBox="0 0 24 24" fill="none" stroke="#94bddb" stroke-width="2"><path d="M8 7h12m0 0l-4-4m4 4l-4 4m0 6H4m0 0l4 4m-4-4l4-4"/></svg>
          Changed {{ stats.changed }} line{{ stats.changed > 1 ? 's' : '' }}
        </span>
        <span class="stat" v-if="stats.netRemoved > 0">
          <svg width="10" height="10" viewBox="0 0 24 24" fill="none" stroke="#E88B8B" stroke-width="2"><path d="M5 12h14"/></svg>
          Removed {{ stats.netRemoved }}
        </span>
        <span class="stat" v-if="stats.netAdded > 0">
          <svg width="10" height="10" viewBox="0 0 24 24" fill="none" stroke="#7BC67E" stroke-width="2"><path d="M12 5v14M5 12h14"/></svg>
          Added {{ stats.netAdded }}
        </span>
        <div class="diff-dropdown">
          <button class="diff-menu-btn" title="Actions">
            <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5">
              <circle cx="12" cy="5" r="1"/><circle cx="12" cy="12" r="1"/><circle cx="12" cy="19" r="1"/>
            </svg>
          </button>
          <div class="diff-menu">
            <button @click.stop="emit('apply-all')">Apply All</button>
            <button @click.stop="emit('revert-all')">Revert All</button>
          </div>
        </div>
      </div>
    </div>

    <!-- Side by Side Diff -->
    <div class="diff-body">
      <!-- Left: Original -->
      <div class="diff-col diff-left">
        <div class="diff-col-header">Original</div>
        <div class="diff-lines">
          <div
            v-for="(line, i) in sideBySide.left"
            :key="'l-' + i"
            class="diff-line"
            :class="line.type"
          >
            <span class="line-num">{{ line.lineNum || '' }}</span>
            <span class="line-indicator" v-if="line.type === 'removed'"></span>
            <span class="line-content">{{ line.content }}</span>
          </div>
        </div>
      </div>

      <!-- Divider -->
      <div class="diff-divider"></div>

      <!-- Right: Modified -->
      <div class="diff-col diff-right">
        <div class="diff-col-header">Modified</div>
        <div class="diff-lines">
          <div
            v-for="(line, i) in sideBySide.right"
            :key="'r-' + i"
            class="diff-line"
            :class="line.type"
          >
            <span class="line-num">{{ line.lineNum || '' }}</span>
            <span class="line-indicator" v-if="line.type === 'added'"></span>
            <span class="line-content">{{ line.content }}</span>
          </div>
        </div>
      </div>
    </div>
  </div>
</template>

<style scoped>
.diff-container {
  border-radius: 12px;
  background: rgba(255, 255, 255, 0.7);
  backdrop-filter: blur(10px);
  -webkit-backdrop-filter: blur(10px);
  border: 1px solid #E8ECF0;
  box-shadow: 0 2px 12px rgba(0, 0, 0, 0.04);
  overflow: hidden;
  max-width: 100%;
  max-height: 400px;
  font-family: 'JetBrains Mono', 'Consolas', monospace;
  font-size: 12px;
  display: flex;
  flex-direction: column;
}

/* Title Bar */
.diff-title-bar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 8px 14px;
  background: rgba(247, 249, 252, 0.8);
  backdrop-filter: blur(8px);
  border-bottom: 1px solid #E8ECF0;
}

.diff-title-left {
  display: flex;
  align-items: center;
  gap: 8px;
}

.diff-title-text {
  font-weight: 600;
  color: #2E3440;
  font-size: 12px;
  font-family: 'IBM Plex Sans', sans-serif;
}

.diff-file-name {
  color: #9BA3B5;
  font-size: 11px;
  font-family: 'IBM Plex Sans', sans-serif;
}

.diff-title-right {
  display: flex;
  align-items: center;
  gap: 12px;
}

.stat {
  display: flex;
  align-items: center;
  gap: 4px;
  font-size: 11px;
  color: #6D7588;
  font-family: 'IBM Plex Sans', sans-serif;
}

.diff-dropdown {
  position: relative;
}

.diff-menu-btn {
  width: 24px;
  height: 24px;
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

.diff-menu-btn:hover {
  background: rgba(148, 189, 219, 0.12);
  color: #6D7588;
}

.diff-menu {
  display: none;
  position: absolute;
  right: 0;
  top: 28px;
  background: #FFFFFF;
  border: 1px solid #E8ECF0;
  border-radius: 8px;
  box-shadow: 0 4px 16px rgba(0, 0, 0, 0.08);
  overflow: hidden;
  z-index: 10;
  min-width: 120px;
}

.diff-dropdown:hover .diff-menu {
  display: block;
}

.diff-menu button {
  display: block;
  width: 100%;
  padding: 8px 14px;
  font-size: 12px;
  color: #2E3440;
  background: none;
  border: none;
  cursor: pointer;
  text-align: left;
  font-family: 'IBM Plex Sans', sans-serif;
  transition: background 0.1s;
}

.diff-menu button:hover {
  background: #F4F6FA;
}

/* Body */
.diff-body {
  display: flex;
  flex: 1;
  min-height: 0;
  overflow: hidden;
}

.diff-col {
  flex: 1;
  min-width: 0;
  display: flex;
  flex-direction: column;
  overflow: hidden;
}

.diff-col-header {
  padding: 5px 12px;
  font-size: 10px;
  font-weight: 600;
  text-transform: uppercase;
  letter-spacing: 0.5px;
  color: #9BA3B5;
  background: #F7F9FC;
  border-bottom: 1px solid #E8ECF0;
  font-family: 'IBM Plex Sans', sans-serif;
}

.diff-divider {
  width: 1px;
  background: #E8ECF0;
}

.diff-lines {
  flex: 1;
  min-height: 0;
  overflow-x: auto;
  overflow-y: auto;
}

/* Lines */
.diff-line {
  display: flex;
  align-items: flex-start;
  min-height: 20px;
  line-height: 20px;
}

.line-num {
  width: 36px;
  text-align: right;
  padding-right: 8px;
  color: #C4CAD4;
  font-size: 11px;
  user-select: none;
  flex-shrink: 0;
}

.line-indicator {
  width: 3px;
  flex-shrink: 0;
  min-height: 20px;
}

.line-content {
  flex: 1;
  min-width: 0;
  padding: 0 8px;
  white-space: pre;
}

/* Removed lines (left) */
.diff-line.removed {
  background: rgba(232, 139, 139, 0.08);
}

.diff-line.removed .line-indicator {
  background: rgba(232, 139, 139, 0.4);
}

.diff-line.removed .line-content {
  color: #9B4D4D;
}

/* Added lines (right) */
.diff-line.added {
  background: rgba(123, 198, 126, 0.06);
}

.diff-line.added .line-indicator {
  background: rgba(123, 198, 126, 0.35);
}

.diff-line.added .line-content {
  color: #2E3440;
}

/* Context lines */
.diff-line.context {
  background: transparent;
}

.diff-line.context .line-content {
  color: #6D7588;
}

/* Collapsed separator */
.diff-line.collapsed {
  background: #F4F6FA;
}

.diff-line.collapsed .line-content {
  color: #C4CAD4;
  font-size: 10px;
  letter-spacing: 2px;
}
</style>
