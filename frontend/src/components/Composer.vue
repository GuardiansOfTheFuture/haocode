<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import {
  ArrowUp,
  Check,
  ChevronDown,
  CirclePlus,
  FileCode2,
  FolderOpen,
  GitBranch,
  Laptop,
  LoaderCircle,
  Puzzle,
  Settings2,
  Square,
  X,
} from 'lucide-vue-next'
import { api, basename, engines, modes, project, report, toast } from '../workbench'
import type { Attachment, Options, Provider, Settings, Skill } from '../workbench'

const props = defineProps<{
  settings: Settings
  branch: string
  running: boolean
  sending: boolean
  home: boolean
}>()
const emit = defineEmits<{ send: []; stop: []; settings: []; project: []; git: []; skills: [] }>()
const options = defineModel<Options>('options', { required: true })
const draft = defineModel<string>('draft', { required: true })
const files = defineModel<Attachment[]>('files', { required: true })
const skill = defineModel<Skill | null>('skill', { required: true })
const box = ref<HTMLElement>()
const input = ref<HTMLTextAreaElement>()
const menu = ref('')
const matches = ref<{ path: string }[]>([])
const search = ref('')
const fileInput = ref<HTMLInputElement>()
const showCommands = computed(() => /^\/[a-z]*$/.test(draft.value))
const suggestions = computed(() =>
  Object.entries(modes).filter(([id]) => id.startsWith(draft.value.slice(1))),
)
const activeMode = computed(() => modes[options.value.mode])
const effortNames = { '': '默认推理', low: '低', medium: '中', high: '高', xhigh: '极高' }
function size() {
  if (!input.value) return
  input.value.style.height = 'auto'
  input.value.style.height = Math.min(236, input.value.scrollHeight) + 'px'
}
function focus() {
  nextTick(() => input.value?.focus())
}
defineExpose({ focus })
watch(
  () => props.home,
  () => nextTick(size),
)
watch(draft, async (value) => {
  await nextTick()
  size()
  const mention = value.match(/(?:^|\s)@([^\s@]*)$/)
  if (mention) {
    search.value = mention[1] || ''
    menu.value = 'files'
  } else if (menu.value === 'files' && document.activeElement === input.value) menu.value = ''
  if (showCommands.value) menu.value = 'slash'
  else if (menu.value === 'slash') menu.value = ''
})
let seq = 0
watch([search, menu], async (_, __, cleanup) => {
  const n = ++seq
  if (menu.value !== 'files') return
  matches.value = []
  const timer = window.setTimeout(async () => {
    try {
      const result = await api<{ matches: { path: string }[] }>(
        'search?names=true&q=' + encodeURIComponent(search.value),
      )
      if (n === seq) matches.value = result.matches
    } catch (e) {
      report(e)
    }
  }, 120)
  cleanup(() => window.clearTimeout(timer))
})
function toggle(id: string) {
  menu.value = menu.value === id ? '' : id
  if (menu.value === 'files') {
    search.value = ''
    nextTick(() => fileInput.value?.focus())
  }
}
async function attach(path: string) {
  const root = project.value
  try {
    const f = await api<Attachment>('file?path=' + encodeURIComponent(path))
    if (root !== project.value) return
    if (f.content.length > 120000) return toast('文件较大，请在编辑器选择要附加的代码')
    files.value = [...files.value.filter((t) => t.path !== path), f]
    draft.value = draft.value.replace(/(^|\s)@[^\s@]*$/, '$1')
    menu.value = ''
    focus()
  } catch (e) {
    report(e)
  }
}
function changeProvider(id: Provider) {
  if (id === options.value.provider) return
  options.value.provider = id
  options.value.model = props.settings.models[id][0] || ''
}
function choose(id: string) {
  if (menu.value === 'slash') draft.value = ''
  options.value.mode = id as Options['mode']
  menu.value = ''
  focus()
}
function keydown(e: KeyboardEvent) {
  if (e.isComposing) return
  if (e.key === 'Escape') {
    menu.value = ''
    return
  }
  if (e.key === 'Enter' && !e.shiftKey) {
    e.preventDefault()
    if (menu.value === 'files') {
      if (matches.value[0]) void attach(matches.value[0].path)
      return
    }
    if (menu.value === 'slash' && suggestions.value[0]) return choose(suggestions.value[0][0])
    if (draft.value.trim() && !props.sending) {
      menu.value = ''
      emit('send')
    }
  }
}
function outside(e: Event) {
  if (!box.value?.contains(e.target as Node)) menu.value = ''
}
onMounted(() => {
  size()
  document.addEventListener('pointerdown', outside)
})
onBeforeUnmount(() => document.removeEventListener('pointerdown', outside))
</script>

<template>
  <div ref="box" class="composer-wrap" @keydown.esc="menu = ''">
    <div class="composer" :class="{ home }">
      <div v-if="files.length || skill" class="attachments">
        <button v-if="skill" @click="skill = null"><Puzzle />{{ skill.name }}<X /></button>
        <button v-for="(file, i) in files" :key="i" :title="file.path" @click="files.splice(i, 1)">
          <FileCode2 />{{ basename(file.path)
          }}{{ file.startLine ? ':' + file.startLine + '–' + file.endLine : '' }}<X />
        </button>
      </div>
      <textarea
        ref="input"
        v-model="draft"
        rows="1"
        :placeholder="
          running
            ? '输入后按 Enter 排队…'
            : home
              ? '描述任务，输入 @ 引用文件，/ 切换模式'
              : '继续对话，或输入 @ 引用文件'
        "
        aria-label="任务描述"
        @keydown="keydown"
      />
      <div class="composer-tools">
        <button class="icon" title="添加文件上下文" aria-label="添加文件" @click="toggle('files')">
          <CirclePlus />
        </button>
        <button class="tool-mode" :title="activeMode.note" @click="toggle('mode')">
          <component :is="activeMode.icon" />{{ activeMode.title }}<ChevronDown class="down" />
        </button>
        <div class="spacer"></div>
        <button class="model" title="选择模型" @click="toggle('model')">
          <span class="ellipsis">{{ options.model || engines[options.provider] }}</span>
          <span v-if="options.provider === 'codex' && options.effort">{{
            effortNames[options.effort]
          }}</span
          ><ChevronDown class="down" />
        </button>
        <button
          v-if="running && draft.trim()"
          class="queue-btn"
          :disabled="sending"
          title="本轮成功后发送，停止任务将清空队列"
          @click="
            () => {
              menu = ''
              emit('send')
            }
          "
        >
          排队
        </button>
        <button
          v-if="running"
          class="send"
          aria-label="停止任务"
          title="停止任务并清空队列"
          @click="emit('stop')"
        >
          <Square fill="currentColor" style="width: 13px" />
        </button>
        <button
          v-else
          class="send"
          aria-label="发送任务"
          title="发送任务 · Enter"
          :disabled="sending || !draft.trim()"
          @click="
            () => {
              menu = ''
              emit('send')
            }
          "
        >
          <LoaderCircle v-if="sending" class="spin" /><ArrowUp v-else />
        </button>
      </div>
      <div v-if="menu === 'mode' || menu === 'slash'" class="popup mode-menu">
        <small>工作模式</small>
        <button
          v-for="[key, mode] in menu === 'slash' ? suggestions : Object.entries(modes)"
          :key="key"
          @click="choose(key)"
        >
          <component :is="mode.icon" /><span
            >{{ mode.title }} <em>/{{ key }}</em
            ><small>{{ mode.note }}</small></span
          ><Check v-if="key === options.mode" class="end" />
        </button>
        <small v-if="menu === 'slash' && !suggestions.length">没有匹配的命令</small>
      </div>
      <div v-if="menu === 'files'" class="popup file-menu">
        <input
          ref="fileInput"
          v-model="search"
          placeholder="查找项目文件"
          @keydown.enter.prevent="matches[0] && attach(matches[0].path)"
        />
        <div class="file-list">
          <button v-for="f in matches" :key="f.path" @click="attach(f.path)">
            <FileCode2 /><span class="ellipsis">{{ f.path }}</span>
          </button>
          <small v-if="!matches.length">未找到可附加的项目文件</small>
        </div>
        <button
          class="above"
          @click="
            () => {
              menu = ''
              emit('skills')
            }
          "
        >
          <Puzzle />使用项目技能
        </button>
      </div>
      <div v-if="menu === 'model'" class="popup model-menu">
        <small>模型服务</small>
        <button v-for="(name, id) in engines" :key="id" @click="changeProvider(id)">
          {{ name }}<em v-if="!settings.ready[id]">{{ id === 'codex' ? '未检测到 CLI' : '未配置' }}</em
          ><Check v-if="options.provider === id" class="end" />
        </button>
        <input
          v-model="options.model"
          list="models"
          aria-label="模型名称"
          :placeholder="options.provider === 'codex' ? '使用 CLI 默认模型' : '输入模型名称'"
        />
        <datalist id="models">
          <option v-for="name in settings.models[options.provider]" :key="name" :value="name" />
        </datalist>
        <select v-if="options.provider === 'codex'" v-model="options.effort" aria-label="推理强度">
          <option v-for="(label, key) in effortNames" :key="key" :value="key">
            {{ key ? '推理强度 · ' : '' }}{{ label }}
          </option>
        </select>
        <button
          @click="
            () => {
              menu = ''
              emit('settings')
            }
          "
        >
          <Settings2 />配置模型服务
        </button>
      </div>
    </div>
    <div class="context-line">
      <button title="切换项目" @click="emit('project')">
        <FolderOpen /><span class="ellipsis">{{ basename(project) }}</span
        ><ChevronDown class="down" />
      </button>
      <button v-if="branch" title="管理 Git 分支和工作树" @click="emit('git')">
        <GitBranch /><span class="ellipsis">{{ branch }}</span
        ><ChevronDown class="down" />
      </button>
      <div class="spacer"></div>
      <span class="local"><Laptop />本地环境</span>
    </div>
  </div>
</template>

<style scoped>
.composer-wrap {
  position: relative;
  z-index: 5;
}
.composer {
  position: relative;
  background: var(--bg);
  border: 1px solid var(--line);
  box-shadow:
    0 2px 5px #191a2107,
    0 5px 18px #191a2105;
  border-radius: 22px;
  padding: 13px 12px 11px;
  transition: border-color 0.15s;
}
.composer:focus-within {
  border-color: var(--faint);
}
.composer.home {
  padding-top: 17px;
}
textarea {
  display: block;
  resize: none;
  width: 100%;
  border: none;
  outline: none;
  min-height: 53px;
  padding: 0 7px;
  background: none;
  color: var(--text);
  font: inherit;
  line-height: 1.62;
  font-size: 15px;
}
.home textarea {
  min-height: 69px;
}
textarea::placeholder {
  color: var(--faint);
}
.composer-tools,
.context-line,
.attachments,
.local {
  display: flex;
  align-items: center;
  gap: 5px;
}
.composer-tools {
  padding-top: 7px;
}
.composer-tools button,
.context-line button,
.local {
  color: var(--muted);
  font-size: 13px;
  gap: 6px;
  flex-shrink: 0;
}
.composer-tools .tool-mode {
  color: var(--text);
}
.composer-tools .queue-btn {
  color: var(--accent);
  background: var(--surface);
}
.composer-tools:has(.queue-btn) .model {
  max-width: 30%;
  flex-shrink: 2;
}
.composer-tools .model {
  max-width: 46%;
  flex-shrink: 1;
  min-width: 0;
}
.composer-tools .send {
  background: var(--text);
  color: var(--bg);
  width: 33px;
  height: 33px;
  border-radius: 50%;
  padding: 0;
  justify-content: center;
  margin-left: 4px;
}
.composer-tools .send:disabled {
  background: var(--hover);
  color: var(--faint);
  opacity: 1;
}
.send svg,
.icon svg {
  width: 19px;
  height: 19px;
}
.context-line {
  padding: 6px 5px 0;
}
.context-line button {
  max-width: 38%;
  min-width: 0;
  flex-shrink: 1;
}
.context-line button,
.local {
  font-size: 12px;
}
.context-line svg {
  width: 14px;
  height: 14px;
}
.local {
  margin-right: 8px;
  gap: 6px;
}
.attachments {
  flex-wrap: wrap;
  padding: 0 6px 10px;
}
.attachments button {
  background: var(--surface);
  border: 1px solid var(--border);
  font-size: 12px;
  max-width: 100%;
  overflow: hidden;
}
.attachments button svg:last-child {
  width: 12px;
}
.popup {
  bottom: 52px;
  left: 10px;
  width: min(300px, 92%);
  max-height: min(360px, 45vh);
}
.mode-menu span small {
  padding: 2px 0 0;
}
.model-menu {
  left: auto;
  right: 44px;
  width: 236px;
}
.model-menu input,
.model-menu select,
.file-menu input {
  width: 100%;
  margin-bottom: 5px;
}
.file-menu {
  width: min(420px, 92%);
  display: flex;
  flex-direction: column;
}
.file-list {
  overflow: auto;
  min-height: 38px;
}
.file-list button:first-child {
  background: var(--surface);
}
.above {
  border-top: 1px solid var(--border);
}
@media (max-width: 620px) {
  .local {
    display: none;
  }
  .context-line button {
    max-width: 50%;
  }
  .composer-tools {
    gap: 0;
  }
  .composer-tools .model {
    max-width: 40%;
  }
  textarea {
    font-size: 16px;
  }
}
</style>
