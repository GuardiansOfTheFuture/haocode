<script setup lang="ts">
import { ref, watch } from 'vue'
import FileExplorer from './FileExplorer.vue'
import ChatPanel from './ChatPanel.vue'

const props = defineProps<{ active: string }>()
const emit = defineEmits<{ 'select-file': [path: string]; 'ai-analyze': [path: string] }>()
</script>

<template>
  <div
    class="w-[260px] bg-[#252526] border-r border-[#2d2d2d] flex flex-col shrink-0 transition-all"
    :class="active ? '' : 'w-0 overflow-hidden'"
  >
    <!-- Explorer -->
    <template v-if="active === 'explorer'">
      <div class="px-4 py-2 text-[11px] font-semibold uppercase tracking-wider text-[#bbbbbb]">
        Explorer
      </div>
      <FileExplorer @select="emit('select-file', $event)" @ai-analyze="emit('ai-analyze', $event)" />
    </template>

    <!-- Search -->
    <template v-else-if="active === 'search'">
      <div class="px-4 py-2 text-[11px] font-semibold uppercase tracking-wider text-[#bbbbbb]">
        Search
      </div>
      <div class="px-3 py-2">
        <input
          placeholder="Search files..."
          class="w-full bg-[#3c3c3c] text-[#cccccc] border border-[#3c3c3c] rounded px-2 py-1.5 text-[13px]
                 focus:outline-none focus:border-[#007acc] placeholder:text-[#666]"
        />
      </div>
    </template>

    <!-- AI Chat -->
    <template v-else-if="active === 'chat'">
      <ChatPanel />
    </template>
  </div>
</template>
