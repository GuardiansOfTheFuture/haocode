<script setup lang="ts">
import { onBeforeUnmount, ref } from 'vue'
import { Plus, SquareTerminal, X } from 'lucide-vue-next'
import TerminalSession from './TerminalSession.vue'

const props = defineProps<{ root: string }>()
const emit = defineEmits<{ changed: [] }>()
const sessions = ref([1])
const current = ref(1)
let nextId = 2
let refresh: number | undefined

function add() {
  current.value = nextId++
  sessions.value.push(current.value)
}

function close(id: number) {
  const index = sessions.value.indexOf(id)
  sessions.value.splice(index, 1)
  if (current.value === id) current.value = sessions.value[index] ?? sessions.value.at(-1) ?? 0
}

function scheduleRefresh() {
  window.clearTimeout(refresh)
  refresh = window.setTimeout(() => emit('changed'), 500)
}

onBeforeUnmount(() => window.clearTimeout(refresh))
</script>

<template>
  <section class="terminal-panel" aria-label="项目终端">
    <div class="sessions">
      <div v-for="id in sessions" :key="id" class="session-tab" :class="{ current: id === current }">
        <button :aria-pressed="id === current" :title="props.root" @click="current = id">
          <SquareTerminal :size="14" />终端 {{ id }}
        </button>
        <button :aria-label="'结束终端 ' + id" title="结束终端" @click="close(id)">
          <X :size="13" />
        </button>
      </div>
      <button aria-label="新建终端" title="新建终端" @click="add"><Plus :size="15" /></button>
    </div>
    <TerminalSession
      v-for="id in sessions"
      v-show="id === current"
      :key="props.root + ':' + id"
      :root="props.root"
      :active="id === current"
      @changed="scheduleRefresh"
    />
    <div v-if="!sessions.length" class="empty">
      <button @click="add"><Plus :size="16" />启动项目终端</button>
    </div>
  </section>
</template>

<style scoped>
.terminal-panel {
  height: 100%;
  display: flex;
  flex-direction: column;
  min-height: 0;
  background: var(--bg);
}
.sessions,
.session-tab,
button {
  display: flex;
  align-items: center;
  gap: 5px;
  flex: none;
}
.sessions {
  padding: 4px 44px 4px 8px;
  overflow-x: auto;
}
.session-tab {
  gap: 0;
  border-radius: 6px;
}
button {
  border: none;
  background: transparent;
  padding: 5px 6px;
  border-radius: 6px;
  cursor: pointer;
  color: var(--muted);
  font-size: 12px;
}
.current {
  background: var(--surface);
}
.current button,
button:hover {
  color: var(--text);
}
button:hover {
  background: var(--hover);
}
.empty {
  display: grid;
  place-items: center;
  flex: 1;
}
</style>
