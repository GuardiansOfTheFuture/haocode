<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import {
  ArchiveRestore,
  ArrowUpRight,
  Check,
  CirclePause,
  Clock3,
  FolderOpen,
  FolderPlus,
  MessageSquare,
  Play,
  Puzzle,
  Search,
  Trash2,
  X,
} from 'lucide-vue-next'
import { api, basename, engines, modes, notice, project, report, stamp, toast } from '../workbench'
import type { Options, Provider, Schedule, Settings, Skill, Thread } from '../workbench'

const titles = {
  settings: '设置',
  project: '打开项目',
  search: '搜索会话',
  archive: '已归档',
  skills: '项目技能',
  schedules: '自动化',
  rename: '重命名会话',
  remove: '删除会话',
}
const props = defineProps<{ kind: keyof typeof titles; settings: Settings; selected?: Thread }>()
const options = defineModel<Options>('options', { required: true })
const theme = defineModel<string>('theme', { required: true })
const emit = defineEmits<{
  close: []
  refresh: []
  openProject: [path: string]
  thread: [id: string]
  skill: [skill: Skill]
  update: [id: string, data: Partial<Thread>]
  remove: [id: string]
}>()
const input = ref<HTMLInputElement>()
const query = ref('')
const searchResults = ref<Thread[]>([])
const path = ref('')
const rename = ref(props.selected?.title || '')
const provider = ref<Provider>(options.value.provider)
const model = ref(options.value.model)
const secret = ref('')
const skills = ref<Skill[]>([])
const schedules = ref<Schedule[]>([])
const creating = ref(false)
const form = ref({ name: '', message: '', minutes: 1440, mode: 'review' })
const loading = ref(false)
const dialog = ref<HTMLDialogElement>()
const filtered = computed(() => searchResults.value.filter((t) => props.kind !== 'archive' || t.archived))
let seq = 0
async function load() {
  const id = ++seq
  try {
    if (props.kind === 'archive' || props.kind === 'search') {
      const list = await api<Thread[]>('threads?q=' + encodeURIComponent(query.value))
      if (id === seq) searchResults.value = list
    }
    if (props.kind === 'skills') skills.value = await api<Skill[]>('skills')
    if (props.kind === 'schedules') schedules.value = await api<Schedule[]>('schedules')
  } catch (e) {
    report(e)
  }
}
onMounted(() => {
  dialog.value?.showModal()
  input.value?.focus()
  load()
})
watch(query, load)
watch(provider, (id) => {
  model.value = id === options.value.provider ? options.value.model : props.settings.models[id][0] || ''
  secret.value = ''
})
async function save() {
  if (provider.value !== 'codex' && !model.value.trim()) return toast('请输入模型名称')
  try {
    if (secret.value.trim()) await api('key', { provider: provider.value, key: secret.value })
    options.value.provider = provider.value
    options.value.model = model.value.trim()
    emit('refresh')
    emit('close')
  } catch (e) {
    report(e)
  }
}
const bridge = (window as Window & { pywebview?: { api?: { open_folder_dialog: () => Promise<string> } } })
  .pywebview?.api
async function browse() {
  try {
    path.value = (await bridge?.open_folder_dialog()) || path.value
  } catch (e) {
    report(e)
  }
}
async function createSchedule() {
  if (loading.value) return
  loading.value = true
  try {
    const { name, minutes, mode, message } = form.value
    await api('schedules', { name, minutes, spec: { ...options.value, message, mode } })
    creating.value = false
    form.value = { name: '', message: '', minutes: 1440, mode: 'review' }
    await load()
  } catch (e) {
    report(e)
  } finally {
    loading.value = false
  }
}
const removing = ref('')
async function action(s: Schedule, act: string) {
  if (loading.value) return
  if (act === 'delete' && removing.value !== s.id) {
    removing.value = s.id
    return
  }
  loading.value = true
  try {
    const url = 'schedules/' + s.id
    if (act === 'delete') await api(url, undefined, 'DELETE')
    else {
      const { id } = await api(url + '?action=' + act, {})
      if (id) emit('thread', id)
    }
    await load()
  } catch (e) {
    report(e)
  } finally {
    loading.value = false
  }
}
</script>

<template>
  <dialog ref="dialog" @cancel.prevent="emit('close')" @click.self="emit('close')">
    <div class="dialog-inner">
      <div class="dialog-head">
        <h2>{{ titles[kind] }}</h2>
        <button class="icon" title="关闭" @click="emit('close')"><X /></button>
      </div>
      <form v-if="kind === 'settings'" @submit.prevent="save">
        <label>外观</label>
        <div class="segmented">
          <button
            v-for="(name, id) of { light: '浅色', dark: '深色', system: '跟随系统' }"
            :key="id"
            type="button"
            :class="{ chosen: theme === id }"
            @click="theme = id"
          >
            {{ name }}
          </button>
        </div>
        <label>模型服务</label>
        <select v-model="provider">
          <option v-for="(name, id) of engines" :key="id" :value="id">{{ name }}</option>
        </select>
        <label>模型名称</label>
        <input
          v-model="model"
          list="provider-models"
          :placeholder="provider === 'codex' ? '留空使用 CLI 默认模型' : '输入模型名称'"
        />
        <datalist id="provider-models">
          <option v-for="name in settings.models[provider]" :key="name" :value="name" />
        </datalist>
        <template v-if="provider === 'codex'">
          <p>
            {{
              settings.ready.codex
                ? '已检测到本机 Codex CLI，请确保已登录。'
                : '未检测到 Codex CLI，请安装并登录后重启服务。'
            }}执行模式允许 Codex 在工作区沙箱内编辑文件和运行命令。额外授权请求会在会话中显示。
          </p>
        </template>
        <p v-else-if="provider === 'ollama'">请先启动 Ollama，并填写已安装、支持工具调用的模型名称。</p>
        <template v-else>
          <label>API Key</label
          ><input
            v-model="secret"
            type="password"
            autocomplete="off"
            :placeholder="settings.ready[provider] ? '已配置，留空保持不变' : '输入 API Key'"
          />
          <p>
            此处填写的密钥只保存在本地服务进程内。长期使用请在 .env
            配置。助手写入和运行本机命令前会逐次请求确认。
          </p>
        </template>
        <p>会话和工具结果保存在本机 SQLite。发送任务时，选中的服务会收到相关上下文。</p>
        <div class="foot"><button class="primary">保存设置</button></div>
      </form>

      <template v-if="kind === 'project'">
        <form class="row" @submit.prevent="emit('openProject', path.trim())">
          <input ref="input" v-model="path" required placeholder="输入本机项目文件夹的完整路径" />
          <button v-if="bridge" type="button" class="icon" title="选择文件夹" @click="browse">
            <FolderPlus />
          </button>
          <button class="primary" :disabled="!path.trim()">打开</button>
        </form>
        <label>最近项目</label>
        <div class="list">
          <button v-for="p in settings.projects" :key="p" @click="emit('openProject', p)">
            <FolderOpen /><span
              >{{ basename(p) }}<small>{{ p }}</small></span
            ><Check v-if="p === project" class="end" />
          </button>
        </div>
      </template>

      <template v-if="kind === 'search' || kind === 'archive'">
        <div class="row">
          <Search /><input ref="input" v-model="query" placeholder="搜索标题或对话内容" />
        </div>
        <div class="list">
          <p v-if="!filtered.length">当前项目没有匹配的会话。</p>
          <div v-for="t in filtered" :key="t.id" class="row">
            <button class="grow" @click="emit('thread', t.id)">
              <MessageSquare /><span class="ellipsis">{{ t.title }}</span
              ><small class="end">{{ t.archived ? '已归档' : stamp(t.updated) }}</small>
            </button>
            <button
              v-if="t.archived"
              class="icon"
              title="恢复"
              @click="emit('update', t.id, { archived: 0 })"
            >
              <ArchiveRestore />
            </button>
          </div>
        </div>
      </template>
      <template v-if="kind === 'skills'">
        <p>
          从项目的 .agents/skills 或 .codex/skills 中读取
          SKILL.md，仅为本次任务添加所选说明。请先确认内容可信。
        </p>
        <div v-if="skills.length" class="list">
          <button v-for="s in skills" :key="s.path" @click="emit('skill', s)">
            <Puzzle /><span
              >{{ s.name }}<small>{{ s.description || s.path }}</small></span
            ><ArrowUpRight class="end" />
          </button>
        </div>
        <div v-else class="empty-dialog">
          此项目还没有技能。可在编辑器新建 .agents/skills/技能名称/SKILL.md，写入可重复使用的项目说明。
        </div>
      </template>

      <template v-if="kind === 'schedules'">
        <p>
          在
          {{ basename(project) }}
          中按间隔运行只读任务。本地服务需保持运行，每次结果保留在单独会话中，可能产生模型费用。
        </p>
        <form v-if="creating" @submit.prevent="createSchedule">
          <label>任务名称</label
          ><input v-model.trim="form.name" required maxlength="100" placeholder="例如，每日代码审查" />
          <label>任务说明</label
          ><textarea
            v-model.trim="form.message"
            required
            rows="4"
            placeholder="描述每次检查的范围和输出要求"
          />
          <div class="row">
            <div class="grow">
              <label>模式</label
              ><select v-model="form.mode">
                <option value="review">审查</option>
                <option value="ask">提问</option>
                <option value="plan">计划</option>
              </select>
            </div>
            <div class="grow">
              <label>间隔（分钟）</label
              ><input v-model.number="form.minutes" type="number" required min="5" max="525600" />
            </div>
          </div>
          <p>使用 {{ options.model || engines[options.provider] }} · 创建后于首个间隔结束时运行</p>
          <div class="foot">
            <button type="button" @click="creating = false">返回</button
            ><button class="primary" :disabled="loading">创建自动化</button>
          </div>
        </form>
        <template v-else>
          <p v-if="!schedules.length" class="empty-dialog">还没有自动化任务</p>
          <div v-for="s of schedules" :key="s.id" class="schedule">
            <div class="row">
              <Clock3 /><strong>{{ s.name }}</strong
              ><span class="end muted">{{ s.enabled ? '每 ' + s.minutes + ' 分钟' : '已暂停' }}</span>
            </div>
            <p>{{ modes[s.spec.mode].title }} · {{ s.spec.message }}</p>
            <p v-if="s.enabled">下次运行 {{ new Date(s.due * 1000).toLocaleString() }}</p>
            <div class="row">
              <button class="outline" @click="action(s, 'run')">立即运行</button>
              <button @click="action(s, s.enabled ? 'pause' : 'resume')">
                <CirclePause v-if="s.enabled" /><Play v-else />{{ s.enabled ? '暂停' : '恢复' }}
              </button>
              <button v-if="s.last_thread" @click="emit('thread', s.last_thread)">查看结果</button>
              <button title="删除任务" class="end" @click="action(s, 'delete')">
                <Trash2 />{{ removing === s.id ? '确认删除' : '' }}
              </button>
            </div>
          </div>
          <div class="foot"><button class="primary" @click="creating = true">新建自动化</button></div>
        </template>
      </template>

      <form
        v-if="kind === 'rename' && selected"
        @submit.prevent="emit('update', selected.id, { title: rename.trim() })"
      >
        <input ref="input" v-model="rename" required maxlength="160" />
        <div class="foot"><button class="primary" :disabled="!rename.trim()">保存</button></div>
      </form>
      <template v-if="kind === 'remove' && selected">
        <p>确定删除「{{ selected.title }}」和全部对话记录吗？此操作无法撤销，项目文件会保留。</p>
        <div class="foot">
          <button @click="emit('close')">取消</button
          ><button class="primary danger" @click="emit('remove', selected.id)">删除会话</button>
        </div>
      </template>
      <div v-if="notice" class="error-box">{{ notice }}</div>
    </div>
  </dialog>
</template>

<style scoped>
dialog {
  border: 1px solid var(--border);
  border-radius: 20px;
  width: min(480px, 94vw);
  padding: 0;
  max-height: 88dvh;
  overflow: auto;
  box-shadow: var(--shadow);
  background: var(--bg);
  color: var(--text);
}
dialog::backdrop {
  background: #11151d50;
}
.dialog-inner {
  padding: 22px 24px;
}
.dialog-head,
.foot,
.segmented {
  display: flex;
  align-items: center;
  gap: 7px;
}
.dialog-head {
  justify-content: space-between;
  margin-bottom: 18px;
}
h2 {
  font-size: 19px;
  font-weight: 600;
  margin: 0;
}
p,
.muted,
.empty-dialog {
  font-size: 13px;
  line-height: 1.75;
  color: var(--muted);
  overflow-wrap: anywhere;
}
label {
  display: block;
  font-size: 13px;
  margin: 16px 0 7px;
}
input,
textarea,
select {
  width: 100%;
  min-width: 0;
}
.foot {
  margin-top: 20px;
  justify-content: flex-end;
}
.segmented {
  background: var(--surface);
  border-radius: 10px;
  padding: 4px;
}
.segmented button {
  flex: 1;
  justify-content: center;
}
.chosen {
  background: var(--bg);
  box-shadow: 0 1px 4px #0001;
}
.list {
  max-height: 46vh;
  overflow: auto;
  margin-top: 10px;
}
.list button {
  padding: 11px;
  width: 100%;
  text-align: left;
}
.list .icon {
  width: 32px;
}
.list span {
  overflow-wrap: anywhere;
}
.list small {
  display: block;
  color: var(--muted);
  font-size: 12px;
  line-height: 1.5;
}
.list small.end {
  flex-shrink: 0;
}
.schedule {
  border-top: 1px solid var(--border);
  padding: 14px 0;
}
.schedule button {
  font-size: 12px;
  padding: 5px;
}
.empty-dialog {
  padding: 22px;
  background: var(--surface);
  border-radius: 10px;
}
</style>
