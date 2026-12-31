<script setup lang="ts">
import { computed, ref } from 'vue'
import {
  Archive,
  ChevronDown,
  ChevronRight,
  Clock3,
  Ellipsis,
  Folder,
  FolderOpen,
  FolderPlus,
  GitFork,
  LoaderCircle,
  PanelLeft,
  PenLine,
  Pin,
  PinOff,
  Puzzle,
  Search,
  Settings,
  SquarePen,
  Trash2,
} from 'lucide-vue-next'
import { basename, busy, project, stamp } from '../workbench'
import type { Thread } from '../workbench'
import Brand from './Brand.vue'

const props = defineProps<{ projects: string[]; threads: Thread[]; current: string }>()
const emit = defineEmits<{
  hide: []
  new: []
  dialog: [
    id: 'search' | 'schedules' | 'skills' | 'archive' | 'settings' | 'project' | 'rename' | 'remove',
    thread?: Thread,
  ]
  open: [path: string]
  select: [id: string]
  update: [id: string, changes: Partial<Thread>]
  fork: [through: string, key: string]
}>()
const show = ref(true)
const recently = ref(true)
const recent = computed(() => props.projects.filter((p) => p !== project.value))
const list = computed(() => props.threads.filter((t) => !t.archived))
const menu = ref<Thread>()
const pos = ref({ top: '0px', left: '0px' })
function more(t: Thread, e: MouseEvent) {
  menu.value = t
  pos.value = {
    left: Math.min(e.clientX, window.innerWidth - 190) + 'px',
    top: Math.min(e.clientY, window.innerHeight - 228) + 'px',
  }
}
</script>
<template>
  <aside class="sidebar">
    <div class="side-heading">
      <Brand /><strong>HaoCode</strong
      ><button class="icon end" title="收起侧栏" @click="emit('hide')"><PanelLeft /></button>
    </div>
    <nav>
      <button :class="{ active: !current }" @click="emit('new')">
        <SquarePen />新建会话<kbd>Ctrl N</kbd>
      </button>
      <button @click="emit('dialog', 'search')"><Search />搜索会话<kbd>Ctrl K</kbd></button>
      <button @click="emit('dialog', 'schedules')"><Clock3 />自动化</button>
      <button @click="emit('dialog', 'skills')"><Puzzle />技能</button>
    </nav>
    <div class="side-scroll">
      <div class="section-head">
        项目<button class="icon end" title="打开项目" @click="emit('dialog', 'project')">
          <FolderPlus />
        </button>
      </div>
      <div class="project-group">
        <div class="row project-title">
          <button class="grow" :title="project" @click="show = !show">
            <FolderOpen /><strong class="ellipsis">{{ basename(project) }}</strong
            ><ChevronDown v-if="show" class="down" /><ChevronRight v-else class="down" />
          </button>
          <button class="icon" title="在此项目新建会话" @click="emit('new')"><SquarePen /></button>
        </div>
        <div v-if="show" class="links">
          <span v-if="!list.length" class="empty-thread">暂无会话</span>
          <div
            v-for="t in list"
            :key="t.id"
            class="link"
            :class="{ current: current === t.id }"
            @contextmenu.prevent="more(t, $event)"
          >
            <button class="thread-link" :title="t.title" @click="emit('select', t.id)">
              <Pin v-if="t.pinned" /><i v-if="t.status === 'waiting'" class="waiting"></i
              ><LoaderCircle v-else-if="busy(t.status)" class="spin" />
              <span class="ellipsis">{{ t.title }}</span
              ><small>{{ stamp(t.updated) }}</small>
            </button>
            <button class="icon thread-more" title="会话操作" @click="more(t, $event)"><Ellipsis /></button>
          </div>
        </div>
      </div>
      <template v-if="recent.length">
        <button class="section-head" @click="recently = !recently">
          最近打开<ChevronDown v-if="recently" class="down" /><ChevronRight v-else class="down" />
        </button>
        <nav v-if="recently">
          <button v-for="p in recent" :key="p" :title="p" @click="emit('open', p)">
            <Folder /><span class="ellipsis">{{ basename(p) }}</span>
          </button>
        </nav>
      </template>
    </div>
    <nav class="side-foot">
      <button @click="emit('dialog', 'archive')"><Archive />已归档</button>
      <button @click="emit('dialog', 'settings')"><Settings />设置</button>
    </nav>
    <template v-if="menu">
      <div class="shade" @click="menu = undefined" @contextmenu.prevent="menu = undefined"></div>
      <div class="popup" :style="pos" @click="menu = undefined">
        <button @click="emit('update', menu.id, { pinned: menu.pinned ? 0 : 1 })">
          <PinOff v-if="menu.pinned" /><Pin v-else />{{ menu.pinned ? '取消置顶' : '置顶' }}
        </button>
        <button @click="emit('dialog', 'rename', menu)"><PenLine />重命名</button>
        <button @click="emit('fork', '', menu.id)"><GitFork />分叉会话</button>
        <button @click="emit('update', menu.id, { archived: 1 })"><Archive />归档</button>
        <button class="red" @click="emit('dialog', 'remove', menu)"><Trash2 />删除</button>
      </div>
    </template>
  </aside>
</template>

<style scoped>
.sidebar {
  display: flex;
  flex-direction: column;
  background: var(--surface);
  width: 246px;
  flex-shrink: 0;
  padding: 0 11px 12px;
  border-right: 1px solid var(--border);
  user-select: none;
}
.side-heading {
  display: flex;
  align-items: center;
  height: 66px;
  padding: 0 4px 0 10px;
  gap: 9px;
}
.side-heading strong {
  font-size: 17px;
  letter-spacing: -0.6px;
  font-weight: 650;
}
.brand {
  width: 25px;
  height: 25px;
}
.side-scroll {
  flex: 1;
  overflow: auto;
  scrollbar-width: thin;
  min-height: 0;
}
nav button,
.project-title button.grow {
  width: 100%;
  height: 38px;
  padding: 8px 11px;
  gap: 11px;
  border-radius: 9px;
  text-align: left;
  margin-bottom: 1px;
}
nav svg,
.project-title button.grow svg {
  width: 17px;
  height: 17px;
}
.active,
.current {
  background: var(--hover);
}
kbd {
  margin-left: auto;
  font: 11px var(--sans);
  color: var(--faint);
}
.section-head {
  font-size: 12px;
  font-weight: 500;
  color: var(--muted);
  height: 30px;
  margin-top: 24px;
  display: flex;
  align-items: center;
  padding: 0 4px 0 12px;
  gap: 7px;
}
.icon {
  color: var(--muted);
}
.section-head svg,
.project-title .icon svg {
  width: 15px;
  height: 15px;
}
.project-title {
  gap: 0;
  padding-right: 4px;
}
.project-title button.grow {
  min-width: 0;
  width: auto;
  gap: 10px;
}
.empty-thread {
  display: block;
  color: var(--faint);
  font-size: 13px;
  padding: 7px 11px;
}
.links {
  padding-left: 8px;
  margin-left: 19px;
  border-left: 1px solid var(--line);
}
.link {
  position: relative;
  margin-bottom: 2px;
  border-radius: 8px;
}
.thread-link {
  width: 100%;
  font-size: 13px;
  height: 34px;
  padding: 0 9px;
  gap: 6px;
}
.thread-link svg {
  height: 12px;
  width: 12px;
}
.thread-link small {
  margin-left: auto;
  flex-shrink: 0;
  color: var(--faint);
  font-size: 11px;
}
.thread-more {
  position: absolute;
  right: 2px;
  top: 1px;
  display: none;
}
.link:hover,
.link:focus-within {
  background: var(--hover);
}
.link:is(:hover, :focus-within) .thread-more {
  display: inline-flex;
  background: var(--hover);
}
.link:is(:hover, :focus-within) small {
  visibility: hidden;
}
.waiting {
  width: 7px;
  height: 7px;
  background: orange;
  border-radius: 50%;
  flex-shrink: 0;
}
.side-foot {
  margin-top: 8px;
  border-top: 1px solid var(--border);
  padding-top: 9px;
}
.side-foot button {
  color: var(--muted);
}
.popup {
  position: fixed;
  width: 172px;
  z-index: 42;
}
.shade {
  position: fixed;
  inset: 0;
  z-index: 41;
}
@media (hover: none) {
  .thread-more {
    display: flex;
  }
  .thread-link {
    padding-right: 32px;
  }
  .thread-link small {
    display: none;
  }
}
</style>
