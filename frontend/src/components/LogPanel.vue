<script setup lang="ts">
import { NIcon, NSpin, NText, NScrollbar } from 'naive-ui'
import {
  BulbOutline, DocumentTextOutline, CreateOutline
} from '@vicons/ionicons5'

defineProps<{
  logs: Array<{ type: string; text: string; time: string; loading?: boolean }>
  isRunning: boolean
}>()
</script>

<template>
  <n-scrollbar style="max-height: 200px; min-height: 80px; background: #1a1a1a; border-bottom: 1px solid #2d2d2d; padding: 8px 16px">
    <div v-if="logs.length === 0" style="color: #666; font-size: 13px; padding: 8px 0">
      AI Agent execution logs will appear here...
    </div>

    <div
      v-for="(log, i) in logs"
      :key="i"
      style="display: flex; align-items: flex-start; gap: 12px; padding: 3px 4px; border-radius: 4px; transition: background 0.1s"
      class="log-entry"
    >
      <span style="color: #666; font-size: 12px; flex-shrink: 0; margin-top: 2px; font-variant-numeric: tabular-nums">{{ log.time }}</span>

      <!-- Thought -->
      <template v-if="log.type === 'thought'">
        <n-icon :size="14" color="#f0db4f" style="margin-top: 2px"><BulbOutline /></n-icon>
        <n-text style="color: #f0db4f; font-size: 13px; line-height: 1.6">
          <n-text depth="3" style="margin-right: 4px">[Thought]</n-text>
          {{ log.text }}
        </n-text>
      </template>

      <!-- Read -->
      <template v-else-if="log.type === 'read'">
        <n-icon :size="14" color="#4cd964" style="margin-top: 2px"><DocumentTextOutline /></n-icon>
        <n-text style="color: #4cd964; font-size: 13px; line-height: 1.6">
          <n-text depth="3" style="margin-right: 4px">[Read]</n-text>
          {{ log.text }}
        </n-text>
      </template>

      <!-- Edit -->
      <template v-else-if="log.type === 'edit'">
        <n-icon :size="14" color="#5ac8fa" style="margin-top: 2px"><CreateOutline /></n-icon>
        <n-text style="color: #5ac8fa; font-size: 13px; line-height: 1.6">
          <n-text depth="3" style="margin-right: 4px">[Edit]</n-text>
          {{ log.text }}
        </n-text>
        <n-spin v-if="log.loading" :size="12" style="margin-left: 8px; margin-top: 4px" />
      </template>
    </div>
  </n-scrollbar>
</template>

<style scoped>
.log-entry:hover {
  background: rgba(255, 255, 255, 0.03);
}
</style>
