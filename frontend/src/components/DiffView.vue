<script setup lang="ts">
import { computed } from 'vue'
import { NIcon, NText, NTag, NButton, NTooltip } from 'naive-ui'
import { AddOutline, RemoveOutline, CheckmarkOutline, CloseOutline } from '@vicons/ionicons5'
import * as Diff from 'diff'

const props = defineProps<{
  original: string
  modified: string
  language?: string
}>()

const emit = defineEmits<{
  'apply-hunk': [index: number]
  'ignore-hunk': [index: number]
  'apply-all': []
  'revert-all': []
}>()

// Compute diff
const diffResult = computed(() => {
  if (!props.original && !props.modified) return []
  return Diff.diffLines(props.original, props.modified)
})

// Stats
const stats = computed(() => {
  let added = 0
  let removed = 0
  let modified = 0
  for (const part of diffResult.value) {
    if (part.added) added += part.count || 0
    else if (part.removed) removed += part.count || 0
  }
  return { added, removed, modified }
})

// Group into hunks
const hunks = computed(() => {
  const result: Array<{
    type: 'added' | 'removed' | 'modified' | 'unchanged'
    lines: Array<{ type: 'added' | 'removed' | 'unchanged'; content: string; lineNum?: number }>
    startLine: number
  }> = []

  let currentHunk: any = null
  let lineNum = 1

  for (const part of diffResult.value) {
    const lines = part.value.split('\n').filter(l => l !== '')
    
    if (part.added) {
      if (!currentHunk || currentHunk.type !== 'added') {
        currentHunk = { type: 'added', lines: [], startLine: lineNum }
        result.push(currentHunk)
      }
      for (const line of lines) {
        currentHunk.lines.push({ type: 'added', content: line })
      }
    } else if (part.removed) {
      if (!currentHunk || currentHunk.type !== 'removed') {
        currentHunk = { type: 'removed', lines: [], startLine: lineNum }
        result.push(currentHunk)
      }
      for (const line of lines) {
        currentHunk.lines.push({ type: 'removed', content: line })
        lineNum++
      }
    } else {
      if (!currentHunk || currentHunk.type !== 'unchanged') {
        currentHunk = { type: 'unchanged', lines: [], startLine: lineNum }
        result.push(currentHunk)
      }
      for (const line of lines) {
        currentHunk.lines.push({ type: 'unchanged', content: line, lineNum })
        lineNum++
      }
    }
  }

  return result
})

function getLineClass(type: string) {
  if (type === 'added') return 'diff-added'
  if (type === 'removed') return 'diff-removed'
  return 'diff-unchanged'
}

function getLinePrefix(type: string) {
  if (type === 'added') return '+'
  if (type === 'removed') return '-'
  return ' '
}
</script>

<template>
  <div class="diff-container">
    <!-- Header with stats -->
    <div class="diff-header">
      <div class="diff-stats">
        <n-tag type="success" size="small" :bordered="false">
          <template #icon><n-icon :size="12"><AddOutline /></n-icon></template>
          +{{ stats.added }}
        </n-tag>
        <n-tag type="error" size="small" :bordered="false">
          <template #icon><n-icon :size="12"><RemoveOutline /></n-icon></template>
          -{{ stats.removed }}
        </n-tag>
      </div>
      <div class="diff-actions">
        <n-button size="tiny" quaternary @click="emit('apply-all')">
          <template #icon><n-icon><CheckmarkOutline /></n-icon></template>
          Apply All
        </n-button>
        <n-button size="tiny" quaternary @click="emit('revert-all')">
          <template #icon><n-icon><CloseOutline /></n-icon></template>
          Revert
        </n-button>
      </div>
    </div>

    <!-- Diff content -->
    <div class="diff-content">
      <template v-for="(hunk, hunkIdx) in hunks" :key="hunkIdx">
        <!-- Unchanged lines (collapsed if long) -->
        <template v-if="hunk.type === 'unchanged'">
          <div
            v-for="(line, lineIdx) in hunk.lines.slice(0, 3)"
            :key="`${hunkIdx}-${lineIdx}`"
            class="diff-line diff-unchanged"
          >
            <span class="diff-line-num">{{ line.lineNum }}</span>
            <span class="diff-line-prefix"> </span>
            <span class="diff-line-content">{{ line.content }}</span>
          </div>
          <div v-if="hunk.lines.length > 6" class="diff-collapse">
            ... {{ hunk.lines.length - 6 }} unchanged lines ...
          </div>
          <div
            v-if="hunk.lines.length > 6"
            v-for="(line, lineIdx) in hunk.lines.slice(-3)"
            :key="`${hunkIdx}-end-${lineIdx}`"
            class="diff-line diff-unchanged"
          >
            <span class="diff-line-num">{{ line.lineNum }}</span>
            <span class="diff-line-prefix"> </span>
            <span class="diff-line-content">{{ line.content }}</span>
          </div>
        </template>

        <!-- Changed hunks -->
        <div v-else class="diff-hunk" :class="`hunk-${hunk.type}`">
          <div class="hunk-header">
            <n-tag :type="hunk.type === 'added' ? 'success' : 'error'" size="tiny" :bordered="false">
              {{ hunk.type === 'added' ? 'Added' : 'Removed' }}
            </n-tag>
            <span class="hunk-line-count">{{ hunk.lines.length }} lines</span>
            <div class="hunk-actions">
              <n-tooltip trigger="hover">
                <template #trigger>
                  <n-button size="tiny" text @click="emit('apply-hunk', hunkIdx)">
                    <template #icon><n-icon :size="14" color="#73c991"><CheckmarkOutline /></n-icon></template>
                  </n-button>
                </template>
                Apply this change
              </n-tooltip>
              <n-tooltip trigger="hover">
                <template #trigger>
                  <n-button size="tiny" text @click="emit('ignore-hunk', hunkIdx)">
                    <template #icon><n-icon :size="14" color="#f97583"><CloseOutline /></n-icon></template>
                  </n-button>
                </template>
                Ignore this change
              </n-tooltip>
            </div>
          </div>
          <div
            v-for="(line, lineIdx) in hunk.lines"
            :key="`${hunkIdx}-${lineIdx}`"
            class="diff-line"
            :class="getLineClass(line.type)"
          >
            <span class="diff-line-num">{{ line.lineNum || '' }}</span>
            <span class="diff-line-prefix">{{ getLinePrefix(line.type) }}</span>
            <span class="diff-line-content">{{ line.content }}</span>
          </div>
        </div>
      </template>
    </div>
  </div>
</template>

<style scoped>
.diff-container {
  display: flex;
  flex-direction: column;
  height: 100%;
  background: #1e1e1e;
  overflow: hidden;
}

.diff-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 8px 12px;
  background: #252526;
  border-bottom: 1px solid #2d2d2d;
  flex-shrink: 0;
}

.diff-stats {
  display: flex;
  gap: 8px;
}

.diff-actions {
  display: flex;
  gap: 4px;
}

.diff-content {
  flex: 1;
  overflow-y: auto;
  font-family: 'Consolas', 'Courier New', monospace;
  font-size: 13px;
  line-height: 20px;
}

.diff-line {
  display: flex;
  align-items: flex-start;
  padding: 0 8px;
  min-height: 20px;
}

.diff-line-num {
  width: 50px;
  text-align: right;
  padding-right: 12px;
  color: #858585;
  user-select: none;
  flex-shrink: 0;
  font-size: 12px;
}

.diff-line-prefix {
  width: 20px;
  text-align: center;
  user-select: none;
  flex-shrink: 0;
  font-weight: bold;
}

.diff-line-content {
  flex: 1;
  white-space: pre;
  overflow-x: auto;
}

.diff-unchanged {
  background: transparent;
}

.diff-unchanged .diff-line-content {
  color: #cccccc;
}

.diff-added {
  background: rgba(46, 160, 67, 0.15);
}

.diff-added .diff-line-prefix {
  color: #73c991;
}

.diff-added .diff-line-content {
  color: #73c991;
}

.diff-removed {
  background: rgba(248, 81, 73, 0.15);
}

.diff-removed .diff-line-prefix {
  color: #f97583;
}

.diff-removed .diff-line-content {
  color: #f97583;
  text-decoration: line-through;
}

.diff-hunk {
  margin: 4px 0;
  border-radius: 4px;
  overflow: hidden;
}

.hunk-header {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 4px 8px;
  background: #2d2d2d;
  border-bottom: 1px solid #3d3d3d;
}

.hunk-line-count {
  font-size: 11px;
  color: #888;
}

.hunk-actions {
  margin-left: auto;
  display: flex;
  gap: 4px;
}

.diff-collapse {
  padding: 4px 8px;
  color: #666;
  font-size: 12px;
  text-align: center;
  background: #252526;
  border-top: 1px solid #2d2d2d;
  border-bottom: 1px solid #2d2d2d;
}
</style>
