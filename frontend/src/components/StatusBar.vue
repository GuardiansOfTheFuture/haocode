<script setup lang="ts">
import { computed } from 'vue'

const props = defineProps<{
  status: string
  wsConnected?: boolean
  line?: number
  col?: number
  file?: string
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
  <div class="h-[22px] bg-[#007acc] flex items-center px-2 text-[12px] text-white shrink-0">
    <!-- Left -->
    <div class="flex items-center gap-3">
      <span class="flex items-center gap-1 hover:bg-[#1a8cff] px-1 rounded cursor-pointer">
        <svg class="w-[14px] h-[14px]" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24">
          <path stroke-linecap="round" stroke-linejoin="round" d="M8 7h12m0 0l-4-4m4 4l-4 4m0 6H4m0 0l4 4m-4-4l4-4"/>
        </svg>
        main
      </span>
      <span class="flex items-center gap-1">
        <div class="w-[8px] h-[8px] rounded-full" :class="wsConnected ? 'bg-[#73c991]' : 'bg-[#f97583]'"></div>
        {{ wsConnected ? 'Connected' : 'Disconnected' }}
      </span>
    </div>

    <!-- Right -->
    <div class="ml-auto flex items-center gap-4">
      <span v-if="line" class="hover:bg-[#1a8cff] px-1 rounded cursor-pointer">Ln {{ line }}, Col {{ col }}</span>
      <span v-if="fileType" class="hover:bg-[#1a8cff] px-1 rounded cursor-pointer">{{ fileType }}</span>
      <span class="hover:bg-[#1a8cff] px-1 rounded cursor-pointer">UTF-8</span>
      <span class="hover:bg-[#1a8cff] px-1 rounded cursor-pointer">LF</span>
      <span class="flex items-center gap-1">
        <div class="w-[8px] h-[8px] rounded-full" :class="status === 'thinking' ? 'bg-[#f0db4f] animate-pulse' : 'bg-[#73c991]'"></div>
        {{ status === 'thinking' ? 'AI Thinking...' : 'Ready' }}
      </span>
      <span class="hover:bg-[#1a8cff] px-1 rounded cursor-pointer">MiMo-v2.5-pro</span>
    </div>
  </div>
</template>
