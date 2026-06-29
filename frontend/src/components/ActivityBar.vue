<script setup lang="ts">
const model = defineModel<string>({ default: 'explorer' })

const icons = [
  { id: 'explorer', label: 'Explorer (Ctrl+Shift+E)', icon: 'M3 7v10a2 2 0 002 2h14a2 2 0 002-2V9a2 2 0 00-2-2h-6l-2-2H5a2 2 0 00-2 2z' },
  { id: 'search', label: 'Search (Ctrl+Shift+F)', icon: 'M21 21l-6-6m2-5a7 7 0 11-14 0 7 7 0 0114 0z' },
  { id: 'chat', label: 'AI Chat (Ctrl+Shift+A)', icon: 'M8 12h.01M12 12h.01M16 12h.01M21 12c0 4.418-4.03 8-9 8a9.863 9.863 0 01-4.255-.949L3 20l1.395-3.72C3.512 15.042 3 13.574 3 12c0-4.418 4.03-8 9-8s9 3.582 9 8z' },
]
</script>

<template>
  <div class="w-[48px] bg-[#333333] flex flex-col items-center py-1 shrink-0">
    <button
      v-for="icon in icons"
      :key="icon.id"
      @click="model = icon.id"
      class="w-[48px] h-[48px] flex items-center justify-center relative transition-all group"
      :class="model === icon.id
        ? 'text-white'
        : 'text-[#858585] hover:text-[#cccccc]'"
      :title="icon.label"
    >
      <!-- Active indicator -->
      <div
        v-if="model === icon.id"
        class="absolute left-0 top-1/2 -translate-y-1/2 w-[2px] h-[24px] bg-white transition-all"
      ></div>
      <!-- Hover bg -->
      <div class="absolute inset-0 bg-[#ffffff10] opacity-0 group-hover:opacity-100 transition-opacity rounded"></div>
      <svg class="w-[24px] h-[24px] relative z-10" fill="none" stroke="currentColor" stroke-width="1.5" viewBox="0 0 24 24">
        <path stroke-linecap="round" stroke-linejoin="round" :d="icon.icon" />
      </svg>
      <!-- Tooltip -->
      <div class="absolute left-[54px] bg-[#252526] text-[#cccccc] text-[12px] px-2 py-1 rounded border border-[#454545] whitespace-nowrap opacity-0 group-hover:opacity-100 pointer-events-none transition-opacity z-50 shadow-lg">
        {{ icon.label }}
      </div>
    </button>
  </div>
</template>
