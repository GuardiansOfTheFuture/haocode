<script setup lang="ts">
defineProps<{
  status: string
  wsConnected?: boolean
  showTerminal?: boolean
}>()

const emit = defineEmits<{
  'toggle-terminal': []
}>()
</script>

<template>
  <div class="status-bar">
    <div class="status-left">
      <span class="status-item">
        <span class="dot" :class="wsConnected ? 'online' : 'offline'"></span>
        {{ wsConnected ? 'Connected' : 'Offline' }}
      </span>
    </div>

    <!-- Center: Terminal Trigger -->
    <div class="status-center" @click="emit('toggle-terminal')">
      <div class="terminal-trigger" :class="{ active: showTerminal }">
        <svg width="10" height="10" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
          <path d="M8 9l3 3-3 3m5 0h3"/>
        </svg>
      </div>
    </div>

    <div class="status-right">
      <span class="status-item" :class="{ thinking: status === 'thinking' }">
        <span class="dot" :class="status === 'thinking' ? 'thinking' : 'ready'"></span>
        {{ status === 'thinking' ? 'Thinking...' : 'Ready' }}
      </span>
      <span class="status-item muted">MiMo-v2.5-pro</span>
    </div>
  </div>
</template>

<style scoped>
.status-bar {
  height: 26px;
  background: var(--bg-panel-alt);
  border-top: 1px solid var(--border-light);
  display: flex;
  align-items: center;
  padding: 0 12px;
  font-size: 11px;
  color: var(--text-muted);
  flex-shrink: 0;
}

.status-left, .status-right {
  display: flex;
  align-items: center;
  gap: 14px;
}

.status-left { flex: 1; }
.status-right { flex: 1; justify-content: flex-end; }

.status-center {
  display: flex;
  align-items: center;
  justify-content: center;
}

.terminal-trigger {
  width: 24px;
  height: 14px;
  display: flex;
  align-items: center;
  justify-content: center;
  background: var(--border);
  border-radius: 7px;
  cursor: pointer;
  transition: all 0.15s;
  color: var(--text-muted);
}

.terminal-trigger:hover {
  background: var(--accent);
  color: var(--text-primary);
}

.terminal-trigger.active {
  background: var(--accent);
  color: var(--text-primary);
}

.status-item {
  display: flex;
  align-items: center;
  gap: 5px;
}

.status-item.muted { color: var(--text-muted); }

.dot {
  width: 6px;
  height: 6px;
  border-radius: 50%;
}

.dot.online { background: #4ADE80; }
.dot.offline { background: #F87171; }
.dot.ready { background: #4ADE80; }
.dot.thinking { background: #FBBF24; animation: pulse 1.5s infinite; }

@keyframes pulse {
  0%, 100% { opacity: 1; }
  50% { opacity: 0.4; }
}
</style>
