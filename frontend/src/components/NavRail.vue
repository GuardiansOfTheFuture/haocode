<script setup lang="ts">
import { ref } from 'vue'

const props = defineProps<{
  active: string
  showSidebar: boolean
}>()

const emit = defineEmits<{
  'update:active': [v: string]
  'update:showSidebar': [v: boolean]
}>()

const hoveredItem = ref<string | null>(null)

const navItems = [
  { id: 'brain', icon: 'brain', label: '助手思维', highlight: true },
  { id: 'project', icon: 'folder', label: '项目' },
  { id: 'memory', icon: 'database', label: '助手记忆' },
  { id: 'tools', icon: 'wrench', label: '工具调用' },
  { id: 'tests', icon: 'check', label: '测试快照' },
  { id: 'settings', icon: 'gear', label: '设置' },
]

function handleClick(id: string) {
  if (props.active === id && props.showSidebar) {
    emit('update:showSidebar', false)
  } else {
    emit('update:active', id)
    emit('update:showSidebar', true)
  }
}
</script>

<template>
  <div class="nav-rail">
    <div class="nav-items">
      <div
        v-for="item in navItems"
        :key="item.id"
        class="nav-item-wrap"
        @mouseenter="hoveredItem = item.id"
        @mouseleave="hoveredItem = null"
      >
        <button
          @click="handleClick(item.id)"
          class="nav-item"
          :class="{
            active: active === item.id && showSidebar,
            highlight: item.highlight
          }"
        >
          <div v-if="active === item.id && showSidebar" class="active-bar"></div>

          <svg v-if="item.icon === 'brain'" width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5">
            <path d="M12 2a7 7 0 017 7c0 2.5-1.5 4.5-3 6s-2 3-2 5M12 2a7 7 0 00-7 7c0 2.5 1.5 4.5 3 6s2 3 2 5M12 2v20"/>
            <circle cx="12" cy="8" r="1.5" fill="currentColor"/>
          </svg>
          <svg v-else-if="item.icon === 'folder'" width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5">
            <path d="M3 7v10a2 2 0 002 2h14a2 2 0 002-2V9a2 2 0 00-2-2h-6l-2-2H5a2 2 0 00-2 2z"/>
          </svg>
          <svg v-else-if="item.icon === 'ppt'" width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5">
            <rect x="2" y="3" width="20" height="14" rx="2" ry="2"/>
            <line x1="8" y1="21" x2="16" y2="21"/>
            <line x1="12" y1="17" x2="12" y2="21"/>
            <path d="M7 8h4M7 11h6"/>
          </svg>
          <svg v-else-if="item.icon === 'database'" width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5">
            <ellipse cx="12" cy="5" rx="9" ry="3"/><path d="M21 12c0 1.66-4 3-9 3s-9-1.34-9-3"/><path d="M3 5v14c0 1.66 4 3 9 3s9-1.34 9-3V5"/>
          </svg>
          <svg v-else-if="item.icon === 'wrench'" width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5">
            <path d="M14.7 6.3a1 1 0 000 1.4l1.6 1.6a1 1 0 001.4 0l3.77-3.77a6 6 0 01-7.94 7.94l-6.91 6.91a2.12 2.12 0 01-3-3l6.91-6.91a6 6 0 017.94-7.94l-3.76 3.76z"/>
          </svg>
          <svg v-else-if="item.icon === 'check'" width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5">
            <path d="M9 11l3 3L22 4"/><path d="M21 12v7a2 2 0 01-2 2H5a2 2 0 01-2-2V5a2 2 0 012-2h11"/>
          </svg>
          <svg v-else-if="item.icon === 'gear'" width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5">
            <circle cx="12" cy="12" r="3"/><path d="M19.4 15a1.65 1.65 0 00.33 1.82l.06.06a2 2 0 010 2.83 2 2 0 01-2.83 0l-.06-.06a1.65 1.65 0 00-1.82-.33 1.65 1.65 0 00-1 1.51V21a2 2 0 01-2 2 2 2 0 01-2-2v-.09A1.65 1.65 0 009 19.4a1.65 1.65 0 00-1.82.33l-.06.06a2 2 0 01-2.83 0 2 2 0 010-2.83l.06-.06A1.65 1.65 0 004.68 15a1.65 1.65 0 00-1.51-1H3a2 2 0 01-2-2 2 2 0 012-2h.09A1.65 1.65 0 004.6 9a1.65 1.65 0 00-.33-1.82l-.06-.06a2 2 0 010-2.83 2 2 0 012.83 0l.06.06A1.65 1.65 0 009 4.68a1.65 1.65 0 001-1.51V3a2 2 0 012-2 2 2 0 012 2v.09a1.65 1.65 0 001 1.51 1.65 1.65 0 001.82-.33l.06-.06a2 2 0 012.83 0 2 2 0 010 2.83l-.06.06A1.65 1.65 0 0019.4 9a1.65 1.65 0 001.51 1H21a2 2 0 012 2 2 2 0 01-2 2h-.09a1.65 1.65 0 00-1.51 1z"/>
          </svg>
        </button>

        <!-- Frosted tooltip -->
        <Transition name="tooltip">
          <div v-if="hoveredItem === item.id" class="nav-tooltip">
            {{ item.label }}
          </div>
        </Transition>
      </div>
    </div>
  </div>
</template>

<style scoped>
.nav-rail {
  width: 56px;
  background: var(--bg-panel);
  border-right: 1px solid var(--border-light);
  display: flex;
  flex-direction: column;
  align-items: center;
  padding: 16px 0;
  flex-shrink: 0;
}

.nav-items {
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.nav-item-wrap {
  position: relative;
  display: flex;
  align-items: center;
}

.nav-item {
  width: 42px;
  height: 42px;
  display: flex;
  align-items: center;
  justify-content: center;
  border: none;
  background: none;
  color: #9BA3B5;
  cursor: pointer;
  border-radius: 12px;
  transition: all 0.2s ease;
  position: relative;
}

.nav-item:hover {
  background: rgba(184, 212, 227, 0.12);
  color: #6D7588;
}

.nav-item.active {
  background: rgba(184, 212, 227, 0.18);
  color: var(--accent, #B8D4E3);
}

.nav-item.highlight {
  color: var(--accent, #94bddb);
}

.nav-item.highlight:hover {
  color: var(--accent, #7aaccc);
  background: rgba(184, 212, 227, 0.15);
}

.active-bar {
  position: absolute;
  left: -8px;
  top: 50%;
  transform: translateY(-50%);
  width: 3px;
  height: 22px;
  background: var(--accent, #94bddb);
  border-radius: 0 3px 3px 0;
}

/* Frosted glass tooltip */
.nav-tooltip {
  position: absolute;
  left: 58px;
  background: rgba(255, 255, 255, 0.85);
  backdrop-filter: blur(12px);
  -webkit-backdrop-filter: blur(12px);
  color: #2E3440;
  padding: 6px 12px;
  border-radius: 8px;
  font-size: 12px;
  font-weight: 500;
  white-space: nowrap;
  pointer-events: none;
  box-shadow: 0 2px 8px rgba(0,0,0,0.06), 0 0 1px rgba(0,0,0,0.08);
  border: 1px solid rgba(0,0,0,0.04);
  z-index: 100;
}

.tooltip-enter-active { transition: all 0.15s ease; }
.tooltip-leave-active { transition: all 0.1s ease; }
.tooltip-enter-from, .tooltip-leave-to { opacity: 0; transform: translateX(-4px); }
</style>
