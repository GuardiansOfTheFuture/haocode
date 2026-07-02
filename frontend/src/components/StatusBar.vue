<script setup lang="ts">
import { computed } from 'vue'

const props = defineProps<{
  status: string
  wsConnected?: boolean
  line?: number
  col?: number
  file?: string
  showTerminal?: boolean
}>()

const emit = defineEmits<{
  'toggle-terminal': []
  'toggle-settings': []
}>()

const fileType = computed(() => {
  if (!props.file) return ''
  const ext = props.file.split('.').pop()?.toLowerCase() || ''
  const map: Record<string, string> = {
    py: 'Python', js: 'JavaScript', ts: 'TypeScript', json: 'JSON',
    html: 'HTML', css: 'CSS', md: 'Markdown', sql: 'SQL',
    rs: 'Rust', go: 'Go', vue: 'Vue', toml: 'TOML',
  }
  return map[ext] || ext.toUpperCase()
})
</script>

<template>
  <div style="height: 22px; background: #007acc; display: flex; align-items: center; padding: 0 8px; font-size: 12px; color: #fff; flex-shrink: 0; user-select: none">
    <!-- Left -->
    <div style="display: flex; align-items: center; gap: 16px">
      <span style="display: flex; align-items: center; gap: 4px; cursor: pointer; padding: 0 4px; border-radius: 3px" class="status-hover">
        <svg width="14" height="14" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" d="M8 7h12m0 0l-4-4m4 4l-4 4m0 6H4m0 0l4 4m-4-4l4-4"/></svg>
        main
      </span>
      <span style="display: flex; align-items: center; gap: 4px">
        <span :style="{ width: '8px', height: '8px', borderRadius: '50%', display: 'inline-block', background: wsConnected ? '#73c991' : '#f97583' }"></span>
        {{ wsConnected ? 'Connected' : 'Disconnected' }}
      </span>
    </div>

    <!-- Center: Terminal toggle -->
    <div style="flex: 1; display: flex; justify-content: center">
      <span
        @click="emit('toggle-terminal')"
        style="cursor: pointer; padding: 0 8px; border-radius: 3px; display: flex; align-items: center; gap: 4px"
        class="status-hover"
      >
        <svg width="14" height="14" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" d="M8 9l3 3-3 3m5 0h3M5 20h14a2 2 0 002-2V6a2 2 0 00-2-2H5a2 2 0 00-2 2v12a2 2 0 002 2z"/></svg>
        Terminal {{ showTerminal ? '▲' : '▼' }}
      </span>
    </div>

    <!-- Right -->
    <div style="display: flex; align-items: center; gap: 16px">
      <span v-if="line" class="status-hover" style="padding: 0 4px; border-radius: 3px; cursor: pointer">Ln {{ line }}, Col {{ col }}</span>
      <span v-if="fileType" class="status-hover" style="padding: 0 4px; border-radius: 3px; cursor: pointer">{{ fileType }}</span>
      <span class="status-hover" style="padding: 0 4px; border-radius: 3px; cursor: pointer">UTF-8</span>
      <span class="status-hover" style="padding: 0 4px; border-radius: 3px; cursor: pointer">LF</span>
      <span style="display: flex; align-items: center; gap: 4px">
        <span :style="{ width: '8px', height: '8px', borderRadius: '50%', display: 'inline-block', background: status === 'thinking' ? '#f0db4f' : '#73c991', animation: status === 'thinking' ? 'pulse 1s infinite' : 'none' }"></span>
        {{ status === 'thinking' ? 'AI Thinking...' : 'Ready' }}
      </span>
      <span class="status-hover" style="padding: 0 4px; border-radius: 3px; cursor: pointer">MiMo-v2.5-pro</span>
      <span @click="emit('toggle-settings')" style="cursor: pointer; padding: 0 4px; border-radius: 3px" class="status-hover">
        <svg width="14" height="14" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" d="M10.325 4.317c.426-1.756 2.924-1.756 3.35 0a1.724 1.724 0 002.573 1.066c1.543-.94 3.31.826 2.37 2.37a1.724 1.724 0 001.066 2.573c1.756.426 1.756 2.924 0 3.35a1.724 1.724 0 00-1.066 2.573c.94 1.543-.826 3.31-2.37 2.37a1.724 1.724 0 00-2.573 1.066c-.426 1.756-2.924 1.756-3.35 0a1.724 1.724 0 00-2.573-1.066c-1.543.94-3.31-.826-2.37-2.37a1.724 1.724 0 00-1.066-2.573c-1.756-.426-1.756-2.924 0-3.35a1.724 1.724 0 001.066-2.573c-.94-1.543.826-3.31 2.37-2.37.996.608 2.296.07 2.572-1.065z"/><path stroke-linecap="round" stroke-linejoin="round" d="M15 12a3 3 0 11-6 0 3 3 0 016 0z"/></svg>
      </span>
    </div>
  </div>
</template>

<style scoped>
.status-hover:hover {
  background: rgba(255, 255, 255, 0.15);
}
@keyframes pulse {
  0%, 100% { opacity: 1; }
  50% { opacity: 0.5; }
}
</style>
