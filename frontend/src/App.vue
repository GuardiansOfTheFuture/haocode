<script setup lang="ts">
import { ref, watch, onMounted } from 'vue'
import NavRail from './components/NavRail.vue'
import FileExplorer from './components/FileExplorer.vue'
import CodeCanvas from './components/CodeCanvas.vue'
import AIAgentPanel from './components/AIAgentPanel.vue'
import StatusBar from './components/StatusBar.vue'
import PPTEditor from './components/PPTEditor.vue'
import type { SelectionContext } from './components/CodeCanvas.vue'

// State
const selectedFile = ref('')
const activeFileContent = ref('')
const selectionContext = ref<SelectionContext | null>(null)
const selectedModel = ref('mimo-v2.5-pro')
const wsConnected = ref(false)
const agentStatus = ref<string>('idle')
const showTerminal = ref(false)
const activeNav = ref('project')
const showSidebar = ref(false)
const projectName = ref('ai-coding-agent')
const projectRoot = ref('')
const refreshKey = ref(0)  // 用于触发文件树刷新
const showPPTEditor = ref(false)  // 是否显示 PPT 编辑器
const pptGeneratedData = ref<any>(null)  // PPT 生成的数据
// Menu bar state
const activeMenu = ref<string | null>(null)
const menuItems = [
  {
    label: '文件', id: 'file',
    items: [
      { label: '新建文本文件', shortcut: 'Ctrl+N' },
      { label: '新建文件...', shortcut: '' },
      { label: '新建窗口', shortcut: 'Ctrl+Shift+N' },
      'divider',
      { label: '打开文件...', shortcut: 'Ctrl+O', action: () => openFile() },
      { label: '打开文件夹...', shortcut: 'Ctrl+K Ctrl+O', action: () => openFolder() },
      { label: '打开最近', shortcut: '' },
      'divider',
      { label: '保存', shortcut: 'Ctrl+S' },
      { label: '另存为...', shortcut: 'Ctrl+Shift+S' },
      { label: '全部保存', shortcut: 'Ctrl+K S' },
      'divider',
      { label: '设置', shortcut: '' },
    ]
  },
  {
    label: '编辑', id: 'edit',
    items: [
      { label: '撤销', shortcut: 'Ctrl+Z' },
      { label: '重做', shortcut: 'Ctrl+Y' },
      'divider',
      { label: '剪切', shortcut: 'Ctrl+X' },
      { label: '复制', shortcut: 'Ctrl+C' },
      { label: '粘贴', shortcut: 'Ctrl+V' },
      'divider',
      { label: '查找', shortcut: 'Ctrl+F' },
      { label: '替换', shortcut: 'Ctrl+H' },
    ]
  },
  {
    label: '视图', id: 'view',
    items: [
      { label: '文件管理器', shortcut: 'Ctrl+Shift+E' },
      { label: '终端', shortcut: 'Ctrl+`' },
      'divider',
      { label: '放大', shortcut: 'Ctrl+=' },
      { label: '缩小', shortcut: 'Ctrl+-' },
      { label: '重置缩放', shortcut: 'Ctrl+0' },
    ]
  },
  { label: '跳转', id: 'goto', items: [{ label: '跳转到文件...', shortcut: 'Ctrl+P' }, { label: '跳转到符号...', shortcut: 'Ctrl+Shift+O' }] },
  { label: '运行', id: 'run', items: [{ label: '运行助手', shortcut: 'Ctrl+Enter' }] },
  { label: '终端', id: 'terminal', items: [{ label: '新建终端', shortcut: 'Ctrl+Shift+`' }] },
  { label: '帮助', id: 'help', items: [{ label: '关于 HaoCode', shortcut: '' }, { label: '文档', shortcut: '' }] },
]

function openMenu(id: string) {
  activeMenu.value = activeMenu.value === id ? null : id
}

function closeMenu() {
  activeMenu.value = null
}

// Panel resize (AI panel)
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

// Sidebar resize
const sidebarWidth = ref(280)
const sidebarResizing = ref(false)

function onSidebarResizeStart(e: MouseEvent) {
  sidebarResizing.value = true
  const startX = e.clientX
  const startWidth = sidebarWidth.value
  const onMove = (ev: MouseEvent) => {
    const diff = ev.clientX - startX
    sidebarWidth.value = Math.max(200, Math.min(500, startWidth + diff))
  }
  const onUp = () => {
    sidebarResizing.value = false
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

// Fetch file content when selected file changes
watch(selectedFile, async (path) => {
  if (!path) { activeFileContent.value = ''; return }
  try {
    const res = await fetch(`/api/file?path=${encodeURIComponent(path)}`)
    const data = await res.json()
    activeFileContent.value = data.content ?? ''
  } catch {
    activeFileContent.value = ''
  }
})

// Terminal
function toggleTerminal() {
  showTerminal.value = !showTerminal.value
}

// Open Folder / Switch Project
async function openFolder() {
  closeMenu()

  // 方案1: 尝试使用 pywebview 原生对话框
  const pywebview = (window as any).pywebview
  if (pywebview?.api?.open_folder_dialog) {
    try {
      const result = await pywebview.api.open_folder_dialog()
      if (result) {
        await switchProject(result)
      }
      return
    } catch (e) {
      console.warn('[pywebview] 文件对话框失败，回退到输入框', e)
    }
  }

  // 方案2: 使用输入框（浏览器模式回退）
  const path = prompt('请输入项目路径：', projectRoot.value || 'E:\\python-pro\\HaoCode')
  if (path) {
    await switchProject(path)
  }
}

async function openFile() {
  closeMenu()

  // 方案1: 尝试使用 pywebview 原生对话框
  const pywebview = (window as any).pywebview
  if (pywebview?.api?.open_file_dialog) {
    try {
      const result = await pywebview.api.open_file_dialog()
      if (result) {
        // 将绝对路径转换为相对路径
        const relativePath = await getRelativePath(result)
        if (relativePath) {
          onFileSelect(relativePath)
        }
      }
      return
    } catch (e) {
      console.warn('[pywebview] 文件对话框失败', e)
    }
  }

  // 方案2: 使用输入框
  const path = prompt('请输入文件路径：')
  if (path) {
    const relativePath = await getRelativePath(path)
    if (relativePath) {
      onFileSelect(relativePath)
    }
  }
}

async function getRelativePath(absolutePath: string): Promise<string | null> {
  try {
    const res = await fetch('/api/config')
    const data = await res.json()
    const root = data.project_root as string
    // 简单的路径处理
    if (absolutePath.startsWith(root)) {
      return absolutePath.slice(root.length).replace(/^[/\\]/, '').replace(/\\/g, '/')
    }
    return absolutePath
  } catch {
    return absolutePath
  }
}

async function switchProject(path: string) {
  try {
    const res = await fetch('/api/project/open', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ path })
    })
    const data = await res.json()

    if (data.error) {
      alert(data.error)
      return
    }

    // 更新项目信息
    projectName.value = data.project_name
    projectRoot.value = data.project_root

    // 清空当前选中的文件
    selectedFile.value = ''
    activeFileContent.value = ''

    // 触发文件树刷新
    refreshKey.value++

    console.log('[App] 项目已切换到:', data.project_root)
  } catch (e) {
    console.error('[App] 切换项目失败:', e)
    alert('切换项目失败')
  }
}

// PPT 生成完成回调
function onPPTGenerated(pptData: any) {
  console.log('[App] PPT 已生成，显示 PPT 预览')
  pptGeneratedData.value = pptData
  showPPTEditor.value = true
}

// WebSocket check & 初始化
onMounted(async () => {
  const ws = new WebSocket(`ws://${window.location.host}/ws/chat`)
  ws.onopen = () => { wsConnected.value = true; ws.close() }
  ws.onerror = () => { wsConnected.value = false }

  // 获取初始项目信息
  try {
    const res = await fetch('/api/config')
    const data = await res.json()
    projectRoot.value = data.project_root
    projectName.value = data.project_root.split(/[/\\]/).pop() || 'ai-coding-agent'
  } catch (e) {
    console.warn('[App] 获取配置失败:', e)
  }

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

        <!-- Project Name (动态显示) -->
        <div class="project-tag" @click="openFolder" title="点击切换项目">
          <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="#6D7588" stroke-width="1.5">
            <path d="M3 7v10a2 2 0 002 2h14a2 2 0 002-2V9a2 2 0 00-2-2h-6l-2-2H5a2 2 0 00-2 2z"/>
          </svg>
          <span>{{ projectName }}</span>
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

    <!-- Menu Bar -->
    <div class="menu-bar" @mouseleave="closeMenu">
      <div
        v-for="menu in menuItems"
        :key="menu.id"
        class="menu-bar-item"
        :class="{ active: activeMenu === menu.id }"
        @mouseenter="activeMenu ? (activeMenu = menu.id) : null"
        @click="openMenu(menu.id)"
      >
        <span class="menu-bar-label">{{ menu.label }}</span>
        <!-- Dropdown -->
        <Transition name="menu">
          <div v-if="activeMenu === menu.id" class="menu-dropdown">
            <template v-for="(item, i) in menu.items" :key="i">
              <div v-if="item === 'divider'" class="menu-sep"></div>
              <div v-else class="menu-dropdown-item" @click="(item as any).action ? (item as any).action() : closeMenu()">
                <span>{{ (item as any).label }}</span>
                <span class="menu-shortcut" v-if="(item as any).shortcut">{{ (item as any).shortcut }}</span>
              </div>
            </template>
          </div>
        </Transition>
      </div>
    </div>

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
          <div v-if="showSidebar" class="sidebar-panel" :style="{ width: sidebarWidth + 'px' }">
            <!-- Explorer -->
            <div v-if="activeNav === 'project'" class="sidebar-content">
              <div class="sidebar-header">Explorer</div>
              <FileExplorer @select="onFileSelect" :refresh-key="refreshKey" />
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

            <!-- PPT Editor - 已移至主内容区 -->

            <!-- Settings -->
            <div v-else-if="activeNav === 'settings'" class="sidebar-content">
              <div class="sidebar-header">Settings</div>
              <div class="sidebar-empty">Settings coming soon</div>
            </div>
          </div>
        </Transition>

        <!-- Sidebar resize handle -->
        <div
          v-if="showSidebar"
          class="sidebar-resize-handle"
          @mousedown="onSidebarResizeStart"
        ></div>
      </div>

      <!-- Center: Code Canvas or PPT Editor -->
      <div class="canvas-area" :class="{ 'ppt-mode': showPPTEditor }">
        <PPTEditor v-if="showPPTEditor" :ppt-data="pptGeneratedData" />
        <CodeCanvas
          v-else
          :file-path="selectedFile"
          @status="agentStatus = $event"
          @selection-change="selectionContext = $event"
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
          :active-file="selectedFile"
          :active-file-content="activeFileContent"
          :selection-context="selectionContext"
          @status="agentStatus = $event"
          @open-file="selectedFile = $event"
          @clear-context="selectionContext = null; selectedFile = ''"
          @ppt-generated="onPPTGenerated"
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
  cursor: pointer;
  transition: all 0.2s;
  user-select: none;
}

.project-tag:hover {
  background: var(--accent-glow);
  color: var(--text-primary);
}

.project-tag:active {
  transform: scale(0.98);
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

/* Menu Bar */
.menu-bar {
  height: 28px;
  background: #FFFFFF;
  border-bottom: 1px solid #E0E0E0;
  display: flex;
  align-items: center;
  padding: 0 4px;
  flex-shrink: 0;
  z-index: 15;
}

.menu-bar-item {
  position: relative;
  padding: 3px 10px;
  font-size: 12px;
  color: #2E3440;
  cursor: pointer;
  border-radius: 4px;
  transition: background 0.1s;
}

.menu-bar-item:hover,
.menu-bar-item.active {
  background: #E8ECF0;
}

.menu-bar-label {
  font-weight: 400;
}

.menu-dropdown {
  position: absolute;
  top: 100%;
  left: 0;
  min-width: 220px;
  background: #FFFFFF;
  border: 1px solid #E0E0E0;
  border-radius: 6px;
  box-shadow: 0 4px 16px rgba(0,0,0,0.1);
  padding: 4px 0;
  z-index: 100;
}

.menu-dropdown-item {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 5px 14px;
  font-size: 12px;
  color: #2E3440;
  cursor: pointer;
  transition: background 0.1s;
}

.menu-dropdown-item:hover {
  background: #E8F4F8;
}

.menu-shortcut {
  color: #9BA3B5;
  font-size: 11px;
  margin-left: 24px;
}

.menu-sep {
  height: 1px;
  background: #E8ECF0;
  margin: 3px 0;
}

/* Menu transition */
.menu-enter-active { transition: opacity 0.1s ease, transform 0.1s ease; }
.menu-leave-active { transition: opacity 0.08s ease, transform 0.08s ease; }
.menu-enter-from, .menu-leave-to { opacity: 0; transform: translateY(-2px); }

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

.canvas-area.ppt-mode {
  flex: 1;
  background: #F8FAFC;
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
  background: var(--bg-panel);
  border-right: 1px solid #E0E0E0;
  display: flex;
  flex-direction: column;
  overflow: hidden;
  flex-shrink: 0;
}

/* Sidebar resize handle */
.sidebar-resize-handle {
  width: 3px;
  cursor: col-resize;
  background: transparent;
  flex-shrink: 0;
  transition: background 0.15s;
  position: relative;
}

.sidebar-resize-handle:hover,
.sidebar-resize-handle:active {
  background: #94BDDb;
}

.sidebar-resize-handle::after {
  content: '';
  position: absolute;
  top: 0;
  left: -3px;
  right: -3px;
  bottom: 0;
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

.sidebar-ppt {
  padding: 0 !important;
  overflow: hidden;
}

.sidebar-ppt :deep(.ppt-editor) {
  height: 100%;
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
