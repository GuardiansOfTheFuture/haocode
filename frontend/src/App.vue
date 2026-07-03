<script setup lang="ts">
import { ref, onMounted } from 'vue'
import { Message } from '@arco-design/web-vue'
import NavRail from './components/NavRail.vue'
import FileExplorer from './components/FileExplorer.vue'
import CodeCanvas from './components/CodeCanvas.vue'
import AIAgentPanel from './components/AIAgentPanel.vue'
import StatusBar from './components/StatusBar.vue'

// State
const selectedFile = ref('')
const selectedModel = ref('mimo-v2.5-pro')
const wsConnected = ref(false)
const agentStatus = ref<'idle' | 'thinking' | 'executing'>('idle')
const showTerminal = ref(false)
const activeNav = ref('project')
const showSidebar = ref(false)

// Panel resize
const panelWidth = ref(380)
const isResizing = ref(false)

function onResizeStart(e: MouseEvent) {
  isResizing.value = true
  const startX = e.clientX
  const startWidth = panelWidth.value
  const onMove = (ev: MouseEvent) => {
    const diff = startX - ev.clientX
    panelWidth.value = Math.max(300, Math.min(700, startWidth + diff))
  }
  const onUp = () => {
    isResizing.value = false
    document.removeEventListener('mousemove', onMove)
    document.removeEventListener('mouseup', onUp)
  }
  document.addEventListener('mousemove', onMove)
  document.addEventListener('mouseup', onUp)
}

// File selection
function onFileSelect(path: string) {
  selectedFile.value = path
}

// Terminal
function toggleTerminal() {
  showTerminal.value = !showTerminal.value
}

// WebSocket check
onMounted(() => {
  const ws = new WebSocket(`ws://${window.location.host}/ws/chat`)
  ws.onopen = () => { wsConnected.value = true; ws.close() }
  ws.onerror = () => { wsConnected.value = false }

  // Keyboard shortcuts
  document.addEventListener('keydown', (e) => {
    if (e.ctrlKey && e.key === '`') {
      e.preventDefault()
      toggleTerminal()
    }
  })
})
</script>

<template>
  <div class="app-shell">
    <!-- Top Control Bar -->
    <header class="control-bar">
      <div class="control-bar-left">
        <!-- Brand Logo -->
        <div class="brand">
          <svg class="brand-logo" viewBox="0 0 28 28" fill="none">
            <circle cx="14" cy="14" r="12" stroke="#B8D4E3" stroke-width="1.5" fill="none"/>
            <path d="M9 14c0-3 2-5 5-5s5 2 5 5-2 5-5 5" stroke="#D8C8E8" stroke-width="1.5" fill="none" stroke-linecap="round"/>
            <circle cx="14" cy="14" r="2" fill="#B8D4E3"/>
            <path d="M14 8V6M14 22v-2M8 14H6M22 14h-2" stroke="#D8DEE6" stroke-width="1"/>
          </svg>
          <span class="brand-name">HaoCode</span>
        </div>

        <!-- File Menu -->
        <div class="file-menu-wrap" @mouseenter="showFileMenu = true" @mouseleave="showFileMenu = false">
          <button class="file-menu-btn">
            <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5">
              <path d="M14 2H6a2 2 0 00-2 2v16a2 2 0 002 2h12a2 2 0 002-2V8z"/><path d="M14 2v6h6"/>
            </svg>
            <span>File</span>
          </button>

          <!-- Dropdown -->
          <Transition name="menu">
            <div v-if="showFileMenu" class="file-menu-dropdown">
              <!-- Group 1: New -->
              <div class="menu-group">
                <div class="menu-item" @click="showFileMenu = false"><span>New Text File</span><span class="shortcut">Ctrl+N</span></div>
                <div class="menu-item" @click="showFileMenu = false"><span>New File...</span><span class="shortcut"></span></div>
                <div class="menu-item" @click="showFileMenu = false"><span>New Window</span><span class="shortcut">Ctrl+Shift+N</span></div>
              </div>

              <div class="menu-divider"></div>

              <!-- Group 2: Open -->
              <div class="menu-group">
                <div class="menu-item" @click="openFile"><span>Open File...</span><span class="shortcut">Ctrl+O</span></div>
                <div class="menu-item" @click="openFolder"><span>Open Folder...</span><span class="shortcut">Ctrl+K Ctrl+O</span></div>
                <div class="menu-item" @click="showFileMenu = false"><span>Open Workspace from File...</span><span class="shortcut"></span></div>
                <div class="menu-item has-sub" @mouseenter="showRecent = true" @mouseleave="showRecent = false">
                  <span>Open Recent</span>
                  <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M9 5l7 7-7 7"/></svg>
                  <!-- Recent submenu -->
                  <Transition name="menu">
                    <div v-if="showRecent" class="submenu">
                      <div class="menu-item" v-for="p in recentProjects" :key="p" @click="switchProject(p)">
                        <span>{{ p }}</span>
                      </div>
                      <div v-if="recentProjects.length === 0" class="menu-item disabled">No recent projects</div>
                    </div>
                  </Transition>
                </div>
              </div>

              <div class="menu-divider"></div>

              <!-- Group 3: Workspace -->
              <div class="menu-group">
                <div class="menu-item" @click="showFileMenu = false"><span>Add Folder to Workspace...</span><span class="shortcut"></span></div>
                <div class="menu-item" @click="showFileMenu = false"><span>Save Workspace As...</span><span class="shortcut"></span></div>
              </div>

              <div class="menu-divider"></div>

              <!-- Group 4: Save -->
              <div class="menu-group">
                <div class="menu-item" @click="saveFile"><span>Save</span><span class="shortcut">Ctrl+S</span></div>
                <div class="menu-item" @click="showFileMenu = false"><span>Save As...</span><span class="shortcut">Ctrl+Shift+S</span></div>
                <div class="menu-item" @click="showFileMenu = false"><span>Save All</span><span class="shortcut">Ctrl+K S</span></div>
              </div>

              <div class="menu-divider"></div>

              <!-- Group 5: Extras -->
              <div class="menu-group">
                <div class="menu-item" @click="showFileMenu = false"><span>Share</span><span class="shortcut"></span></div>
                <div class="menu-item" @click="showFileMenu = false"><span>Auto Save</span><span class="shortcut"></span></div>
                <div class="menu-item" @click="showFileMenu = false"><span>Preferences</span><span class="shortcut"></span></div>
              </div>

              <div class="menu-divider"></div>

              <!-- Group 6: Revert -->
              <div class="menu-group">
                <div class="menu-item" @click="showFileMenu = false"><span>Revert File</span><span class="shortcut"></span></div>
              </div>
            </div>
          </Transition>
        </div>

        <!-- Project Name -->
        <div class="project-tag">
          <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="#6D7588" stroke-width="1.5">
            <path d="M3 7v10a2 2 0 002 2h14a2 2 0 002-2V9a2 2 0 00-2-2h-6l-2-2H5a2 2 0 00-2 2z"/>
          </svg>
          <span>ai-coding-agent</span>
        </div>
      </div>

      <div class="control-bar-center">
        <!-- Model Selector (frosted glass) -->
        <div class="model-select-wrap">
          <a-select
            v-model="selectedModel"
            size="small"
            :style="{ width: '170px' }"
            :border="false"
            class="model-select"
          >
            <a-option value="mimo-v2.5-pro">MiMo-v2.5-Pro</a-option>
            <a-option value="mimo-v2.5">MiMo-v2.5</a-option>
            <a-option value="gpt-4o">GPT-4o</a-option>
            <a-option value="claude-sonnet">Claude Sonnet</a-option>
          </a-select>
        </div>

        <!-- Status (dot only) -->
        <div class="status-dot-only" :title="wsConnected ? 'Connected' : 'Offline'">
          <span class="status-dot" :class="wsConnected ? 'online' : 'offline'"></span>
        </div>
      </div>

      <div class="control-bar-right">
        <button class="control-btn" title="Save Snapshot">
          <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5">
            <path d="M5 5a2 2 0 012-2h10a2 2 0 012 2v16l-7-3.5L5 21V5z"/>
          </svg>
        </button>
        <div class="btn-divider"></div>
        <button class="control-btn" title="Share">
          <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5">
            <path d="M4 12v8a2 2 0 002 2h12a2 2 0 002-2v-8M16 6l-4-4-4 4M12 2v13"/>
          </svg>
        </button>
        <button class="control-btn" title="Focus Mode">
          <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5">
            <path d="M8 3H5a2 2 0 00-2 2v3m18 0V5a2 2 0 00-2-2h-3m0 18h3a2 2 0 002-2v-3M3 16v3a2 2 0 002 2h3"/>
          </svg>
        </button>
      </div>
    </header>

    <!-- Main Content -->
    <main class="main-content">
      <!-- Left: Nav Rail + Sidebar -->
      <div class="nav-sidebar-area">
        <NavRail
          v-model:active="activeNav"
          v-model:show-sidebar="showSidebar"
        />

        <!-- Sidebar Panel -->
        <Transition name="sidebar">
          <div v-if="showSidebar" class="sidebar-panel">
            <!-- Explorer -->
            <div v-if="activeNav === 'project'" class="sidebar-content">
              <div class="sidebar-header">Explorer</div>
              <FileExplorer @select="onFileSelect" />
            </div>

            <!-- Search -->
            <div v-else-if="activeNav === 'search'" class="sidebar-content">
              <div class="sidebar-header">Search</div>
              <div style="padding: 12px">
                <input class="search-input" placeholder="Search files..." />
              </div>
            </div>

            <!-- Memory -->
            <div v-else-if="activeNav === 'memory'" class="sidebar-content">
              <div class="sidebar-header">Agent Memory</div>
              <div class="sidebar-empty">No memories yet</div>
            </div>

            <!-- Tools -->
            <div v-else-if="activeNav === 'tools'" class="sidebar-content">
              <div class="sidebar-header">Tool Calls</div>
              <div class="sidebar-empty">No tool calls yet</div>
            </div>

            <!-- Tests -->
            <div v-else-if="activeNav === 'tests'" class="sidebar-content">
              <div class="sidebar-header">Test Snapshots</div>
              <div class="sidebar-empty">No snapshots yet</div>
            </div>

            <!-- Settings -->
            <div v-else-if="activeNav === 'settings'" class="sidebar-content">
              <div class="sidebar-header">Settings</div>
              <div class="sidebar-empty">Settings coming soon</div>
            </div>
          </div>
        </Transition>
      </div>

      <!-- Center: Code Canvas -->
      <div class="canvas-area">
        <CodeCanvas
          :file-path="selectedFile"
          @status="agentStatus = $event"
        />
      </div>

      <!-- Resize Handle -->
      <div
        class="resize-handle"
        @mousedown="onResizeStart"
      ></div>

      <!-- Right: AI Agent Panel -->
      <div :style="{ width: panelWidth + 'px', flexShrink: 0 }" class="ai-panel-wrap">
        <AIAgentPanel
          v-model:model="selectedModel"
          :ws-connected="wsConnected"
          @status="agentStatus = $event"
          @open-file="selectedFile = $event"
        />
      </div>
    </main>

    <!-- Bottom: Status Bar + Hidden Terminal -->
    <StatusBar
      :status="agentStatus"
      :ws-connected="wsConnected"
      :show-terminal="showTerminal"
      @toggle-terminal="toggleTerminal"
    />
  </div>
</template>

<style>
@import url('https://fonts.googleapis.com/css2?family=IBM+Plex+Sans:wght@300;400;500;600&family=JetBrains+Mono:wght@400;500&display=swap');

:root {
  /* Color System */
  --bg-primary: #F7F9FC;
  --bg-secondary: #EDEFF4;
  --bg-panel: #FFFFFF;
  --bg-panel-alt: #F4F6FA;
  --accent: #B8D4E3;
  --accent-light: #D6E8F2;
  --accent-glow: rgba(184, 212, 227, 0.3);
  --accent-purple: #D8C8E8;
  --text-primary: #2E3440;
  --text-secondary: #6D7588;
  --text-muted: #9BA3B5;
  --border: #D8DEE6;
  --border-light: #E8ECF0;
  --shadow-sm: 0 1px 3px rgba(0,0,0,0.04), 0 1px 2px rgba(0,0,0,0.02);
  --shadow-md: 0 4px 12px rgba(0,0,0,0.05), 0 2px 4px rgba(0,0,0,0.03);
  --shadow-lg: 0 8px 24px rgba(0,0,0,0.06), 0 4px 8px rgba(0,0,0,0.04);
  --radius: 10px;
  --radius-lg: 14px;
  --radius-xl: 18px;
}

* {
  margin: 0;
  padding: 0;
  box-sizing: border-box;
}

html, body, #app {
  height: 100%;
  overflow: hidden;
}

body {
  font-family: 'IBM Plex Sans', -apple-system, BlinkMacSystemFont, sans-serif;
  background: var(--bg-primary);
  color: var(--text-primary);
  -webkit-font-smoothing: antialiased;
}

/* Arco Design Overrides */
.arco-select-view {
  background: var(--bg-panel) !important;
  border: 1px solid var(--border-light) !important;
  border-radius: var(--radius) !important;
  color: var(--text-primary) !important;
}
.arco-select-view-value {
  color: var(--text-primary) !important;
  font-weight: 500 !important;
}
.arco-select-dropdown {
  background: var(--bg-panel) !important;
  border: 1px solid var(--border-light) !important;
  border-radius: var(--radius) !important;
  box-shadow: var(--shadow-lg) !important;
}
.arco-select-option {
  color: var(--text-primary) !important;
}
.arco-select-option:hover {
  background: var(--bg-panel-alt) !important;
}
.arco-select-option-active {
  background: var(--accent-light) !important;
  color: var(--text-primary) !important;
}

/* Scrollbar */
::-webkit-scrollbar { width: 5px; height: 5px; }
::-webkit-scrollbar-track { background: transparent; }
::-webkit-scrollbar-thumb { background: var(--border); border-radius: 3px; }
::-webkit-scrollbar-thumb:hover { background: var(--text-muted); }
</style>

<style scoped>
.app-shell {
  display: flex;
  flex-direction: column;
  height: 100vh;
  background: var(--bg-primary);
}

/* Control Bar */
.control-bar {
  height: 44px;
  background: rgba(255, 255, 255, 0.85);
  backdrop-filter: blur(12px);
  -webkit-backdrop-filter: blur(12px);
  border-bottom: 1px solid var(--border-light);
  display: flex;
  align-items: center;
  padding: 0 20px;
  flex-shrink: 0;
  z-index: 10;
}

.control-bar-left {
  display: flex;
  align-items: center;
  gap: 20px;
}

.brand {
  display: flex;
  align-items: center;
  gap: 10px;
}

.brand-logo {
  width: 24px;
  height: 24px;
}

.brand-name {
  font-size: 14px;
  font-weight: 600;
  color: var(--text-primary);
  letter-spacing: -0.3px;
}

.project-tag {
  display: flex;
  align-items: center;
  gap: 6px;
  font-size: 12px;
  color: var(--text-secondary);
  background: var(--bg-panel-alt);
  padding: 5px 12px;
  border-radius: 8px;
}

.control-bar-center {
  flex: 1;
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 12px;
}

.model-select-wrap {
  background: rgba(255, 255, 255, 0.6);
  backdrop-filter: blur(8px);
  -webkit-backdrop-filter: blur(8px);
  border: 1px solid var(--border-light);
  border-radius: 10px;
  padding: 2px 4px;
}

.model-select {
  width: 170px;
}

.status-dot-only {
  display: flex;
  align-items: center;
  cursor: default;
}

.status-dot {
  width: 8px;
  height: 8px;
  border-radius: 50%;
}

.status-dot.online {
  background: #4ADE80;
  box-shadow: 0 0 8px rgba(74, 222, 128, 0.35);
}

.status-dot.offline {
  background: #F87171;
}

.control-bar-right {
  display: flex;
  align-items: center;
  gap: 4px;
}

.btn-divider {
  width: 1px;
  height: 16px;
  background: var(--border-light);
  margin: 0 4px;
}

.control-btn {
  width: 32px;
  height: 32px;
  display: flex;
  align-items: center;
  justify-content: center;
  border: none;
  background: none;
  color: var(--text-muted);
  cursor: pointer;
  border-radius: 8px;
  transition: all 0.2s;
}

.control-btn:hover {
  background: rgba(148, 189, 219, 0.12);
  color: var(--text-secondary);
}

/* Main Content */
.main-content {
  flex: 1;
  display: flex;
  overflow: hidden;
  min-height: 0;
}

.canvas-area {
  flex: 1;
  min-width: 0;
  display: flex;
  flex-direction: column;
}

/* Resize Handle */
.resize-handle {
  width: 4px;
  cursor: col-resize;
  background: var(--border-light);
  flex-shrink: 0;
  transition: background 0.15s;
  position: relative;
}

.resize-handle:hover,
.resize-handle:active {
  background: #94bddb;
}

.resize-handle::after {
  content: '';
  position: absolute;
  top: 0;
  left: -3px;
  right: -3px;
  bottom: 0;
}

.ai-panel-wrap {
  display: flex;
  flex-direction: column;
  overflow: hidden;
}

/* Nav + Sidebar area */
.nav-sidebar-area {
  display: flex;
  flex-shrink: 0;
}

/* Sidebar */
.sidebar-panel {
  width: 240px;
  background: var(--bg-panel);
  border-right: 1px solid var(--border-light);
  display: flex;
  flex-direction: column;
  overflow: hidden;
}

.sidebar-content {
  flex: 1;
  display: flex;
  flex-direction: column;
  overflow: hidden;
}

.sidebar-header {
  padding: 12px 16px;
  font-size: 11px;
  font-weight: 600;
  text-transform: uppercase;
  letter-spacing: 1px;
  color: #9BA3B5;
  border-bottom: 1px solid var(--border-light);
}

.sidebar-empty {
  flex: 1;
  display: flex;
  align-items: center;
  justify-content: center;
  color: #C4CAD4;
  font-size: 13px;
}

.search-input {
  width: 100%;
  padding: 8px 12px;
  background: var(--bg-panel-alt);
  border: 1px solid var(--border-light);
  border-radius: 8px;
  color: var(--text-primary);
  font-size: 13px;
  outline: none;
  transition: border-color 0.15s;
}

.search-input:focus {
  border-color: #94bddb;
}

/* Sidebar transition */
.sidebar-enter-active {
  transition: all 0.2s ease;
}
.sidebar-leave-active {
  transition: all 0.15s ease;
}
.sidebar-enter-from,
.sidebar-leave-to {
  opacity: 0;
  width: 0;
  overflow: hidden;
}
</style>
