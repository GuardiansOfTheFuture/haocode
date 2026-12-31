<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import {
  ArrowUpRight,
  Check,
  ChevronDown,
  ChevronRight,
  CircleCheck,
  FileCode2,
  GitBranch,
  GitCommitHorizontal,
  GitFork,
  LoaderCircle,
  Minus,
  Plus,
  RefreshCw,
  X,
} from 'lucide-vue-next'

type Change = { path: string; staged: string; unstaged: string; conflict: boolean; sensitive: boolean }
type Status = {
  is_repo: boolean
  branch: string
  head: string
  files: Change[]
  staged_version: string
  additions: number
  deletions: number
  partial?: boolean
  reason?: string
}
type Patch = { diff: string; binary: boolean; truncated: boolean }
type Tree = { path: string; branch: string; head: string; current: boolean; exists: boolean }
type Refs = { branches: string[]; worktrees: Tree[] }

const props = withDefaults(defineProps<{ root: string; revision: number; canSwitch?: boolean }>(), {
  canSwitch: true,
})
const emit = defineEmits<{ changed: []; openFile: [path: string]; openProject: [path: string] }>()
const status = ref<Status>()
const refs = ref<Refs>()
const loading = ref(false)
const saving = ref(false)
const busy = computed(() => loading.value || saving.value)
const error = ref('')
const notice = ref('')
const branchMenu = ref(false)
const newName = ref('')
const message = ref('')
const selected = ref<{ path: string; staged: boolean }>()
const patch = ref<Patch>()
const patchError = ref('')
const currentBranch = computed(() =>
  status.value?.branch === '(detached)' ? status.value.head.slice(0, 8) : status.value?.branch,
)
const groups = computed(() => {
  const files = status.value?.files ?? []
  return [
    { title: '已暂存', staged: true, files: files.filter((file) => file.staged && !file.conflict) },
    { title: '未暂存', staged: false, files: files.filter((file) => file.unstaged || file.conflict) },
  ]
})
const stagedCount = computed(() => groups.value[0]?.files.length ?? 0)
const conflicts = computed(() => status.value?.files.some((file) => file.conflict))
const labels: Record<string, string> = { A: '新增', M: '修改', D: '删除', '?': '未跟踪', T: '类型变化' }

async function request<T>(path: string, body?: object): Promise<T> {
  const response = await fetch('/api/git/' + path, {
    headers: { 'X-HaoCode-Root': encodeURIComponent(props.root), 'Content-Type': 'application/json' },
    method: body ? 'POST' : 'GET',
    body: body ? JSON.stringify(body) : undefined,
  })
  const data = await response.json()
  if (!response.ok || data.error) {
    throw new Error(data.error || (typeof data.detail === 'string' && data.detail) || 'Git 请求失败')
  }
  return data as T
}

let loadId = 0
async function refresh() {
  if (!props.root) return
  const id = ++loadId
  loading.value = true
  error.value = ''
  try {
    const state = await request<Status>('status')
    if (id !== loadId) return
    const firstLoad = !status.value
    status.value = state
    if (!state.is_repo) return
    if (branchMenu.value) {
      const list = await request<Refs>('branches')
      if (id === loadId) refs.value = list
    }
    if (id !== loadId) return
    const active = selected.value
    const first = state.files.find((file) => !file.sensitive)
    if (
      active &&
      state.files.some((f) => f.path === active.path && (active.staged ? f.staged : f.unstaged))
    ) {
      void preview(active.path, active.staged)
    } else if (firstLoad && first) {
      void preview(first.path, !!first.staged && !first.conflict)
    } else {
      selected.value = undefined
    }
  } catch (e) {
    if (id === loadId) error.value = (e as Error).message
  } finally {
    if (id === loadId) loading.value = false
  }
}

watch(
  () => [props.root, props.revision] as const,
  (_, old) => {
    if (props.root !== old?.[0]) {
      status.value = refs.value = selected.value = undefined
      branchMenu.value = false
      newName.value = message.value = notice.value = ''
    }
    void refresh()
  },
  { immediate: true },
)

async function mutate(
  path: string,
  body: object,
  success?: (data: { head: string; path: string }) => void,
) {
  if (busy.value) return
  const root = props.root
  saving.value = true
  notice.value = error.value = ''
  try {
    const data = await request<{ head: string; path: string }>(path, body)
    if (props.root !== root) return
    success?.(data)
    await refresh()
    emit('changed')
  } catch (e) {
    if (props.root === root) error.value = (e as Error).message
  } finally {
    saving.value = false
  }
}

async function preview(path: string, staged: boolean) {
  selected.value = { path, staged }
  const selection = selected.value
  patch.value = undefined
  patchError.value = ''
  try {
    const query = new URLSearchParams({ path, staged: String(staged) })
    const data = await request<Patch>('diff?' + query)
    if (selection === selected.value) patch.value = data
  } catch (e) {
    if (selection === selected.value) patchError.value = (e as Error).message
  }
}

function isOpen(path: string, staged: boolean) {
  return selected.value?.path === path && selected.value.staged === staged
}
function toggle(path: string, staged: boolean) {
  if (isOpen(path, staged)) selected.value = undefined
  else void preview(path, staged)
}

const lines = computed(() => {
  const parsed = []
  let before = 0,
    after = 0,
    started = false
  for (const line of patch.value?.diff.replace(/\r?\n$/, '').split(/\r?\n/) || []) {
    const hunk = line.match(/^@@ -(\d+)(?:,\d+)? \+(\d+)/)
    if (hunk) {
      before = Number(hunk[1])
      after = Number(hunk[2])
      started = true
      parsed.push({ type: 'hunk', text: line, old: '', next: '' })
    } else if (started) {
      const type = line.startsWith('+') ? 'add' : line.startsWith('-') ? 'del' : 'same'
      const note = line.startsWith('\\')
      parsed.push({
        type,
        text: line,
        old: note || type === 'add' ? '' : before++,
        next: note || type === 'del' ? '' : after++,
      })
    }
  }
  return parsed
})

function switchBranch(name: string, create = false) {
  if (props.canSwitch === false) return
  void mutate('branch', { name, create }, () => {
    branchMenu.value = false
    newName.value = ''
    notice.value = '已切换到 ' + name
  })
}
function addTree() {
  void mutate('worktree', { name: newName.value.trim() }, () => {
    notice.value = '工作树已创建，可在下方打开'
    newName.value = ''
  })
}
function commit() {
  if (!message.value.trim() || conflicts.value || !stagedCount.value) return
  void mutate(
    'commit',
    { message: message.value, staged_version: status.value?.staged_version },
    (data) => {
      message.value = ''
      notice.value = '已提交到本地 · ' + data.head
    },
  )
}
</script>

<template>
  <section class="git-panel" aria-label="Git 变更">
    <header>
      <button
        v-if="status?.is_repo"
        class="branch"
        :class="{ active: branchMenu }"
        :aria-expanded="branchMenu"
        :title="currentBranch"
        :disabled="busy"
        @click="
          () => {
            branchMenu = !branchMenu
            notice = ''
            if (branchMenu) refresh()
          }
        "
      >
        <GitBranch :size="15" /><span>{{ currentBranch }}</span
        ><ChevronDown :size="13" />
      </button>
      <span v-else>Git</span>
      <div class="spacer" />
      <div
        v-if="status?.files.length"
        class="stats"
        :title="status.partial ? '只统计部分文本文件' : '已暂存与未暂存的行数之和'"
      >
        {{ status.partial ? '≈' : '' }}<b>+{{ status.additions }}</b
        ><b>−{{ status.deletions }}</b>
      </div>
      <button
        title="刷新变更"
        aria-label="刷新变更"
        :disabled="busy"
        @click="
          () => {
            notice = ''
            refresh()
          }
        "
      >
        <RefreshCw :size="15" :class="{ spin: busy }" />
      </button>
    </header>
    <div v-if="error || notice" class="notice" :class="{ error }" role="status">
      <span>{{ error || notice }}</span>
      <button aria-label="关闭提示" @click="error = notice = ''"><X :size="13" /></button>
    </div>
    <div v-if="status && !status.is_repo" class="empty"><GitBranch :size="23" />{{ status.reason }}</div>
    <template v-else-if="status">
      <div v-if="branchMenu" class="refs scroll">
        <h4>新建</h4>
        <input v-model="newName" placeholder="输入新分支名称" maxlength="200" aria-label="新分支名称" />
        <div class="actions">
          <button
            :disabled="busy || !newName.trim() || canSwitch === false || !status.head"
            @click="switchBranch(newName.trim(), true)"
          >
            <GitBranch :size="14" />创建并切换
          </button>
          <button :disabled="busy || !newName.trim() || !status.head" @click="addTree">
            <GitFork :size="14" />新建工作树
          </button>
        </div>
        <p v-if="!status.head">完成首次提交后即可创建分支与工作树。</p>
        <p v-else>独立工作树基于当前提交，在项目同级目录创建。未提交的变更会保留在原目录。</p>
        <p v-if="canSwitch === false">请先保存编辑并结束运行中的任务。</p>
        <template v-if="refs">
          <h4>工作树</h4>
          <button
            v-for="tree in refs.worktrees"
            :key="tree.path"
            class="option"
            :title="tree.path"
            :aria-label="(tree.current ? '当前工作树 ' : '打开工作树 ') + (tree.branch || tree.head)"
            :disabled="busy || !tree.exists || tree.current || canSwitch === false"
            @click="emit('openProject', tree.path)"
          >
            <GitFork :size="15" /><span
              >{{ tree.branch || tree.head }}<small>{{ tree.path }}</small></span
            >
            <Check v-if="tree.current" :size="15" /><ArrowUpRight v-else :size="15" />
          </button>
          <h4>本地分支</h4>
          <p v-if="status.files.length">提交当前改动后可以切换已有分支。</p>
          <button
            v-for="branch in refs.branches"
            :key="branch"
            class="option"
            :disabled="busy || branch === status.branch || !!status.files.length || canSwitch === false"
            @click="switchBranch(branch)"
          >
            <GitBranch :size="14" /><span>{{ branch }}</span
            ><Check v-if="branch === status.branch" :size="15" />
          </button>
        </template>
      </div>
      <div v-else-if="!status.files.length" class="empty"><CircleCheck :size="23" />工作区干净</div>
      <template v-else>
        <div class="scroll review">
          <template v-for="group in groups" :key="group.title">
            <h4 v-if="group.files.length">{{ group.title }} · {{ group.files.length }}</h4>
            <article v-for="file in group.files" :key="file.path">
              <div class="file">
                <button
                  class="path"
                  :title="file.path"
                  :aria-expanded="isOpen(file.path, group.staged)"
                  @click="toggle(file.path, group.staged)"
                >
                  <ChevronDown v-if="isOpen(file.path, group.staged)" :size="14" /><ChevronRight
                    v-else
                    :size="14"
                  />
                  <span>{{ file.path }}</span>
                </button>
                <small v-if="file.conflict" class="error">冲突</small>
                <small v-else-if="file.sensitive" class="error">敏感文件</small>
                <small v-else>{{ labels[group.staged ? file.staged : file.unstaged] }}</small>
                <button
                  v-if="file.unstaged !== 'D' && file.staged !== 'D'"
                  title="在编辑器中打开"
                  aria-label="在编辑器中打开"
                  @click="emit('openFile', file.path)"
                >
                  <FileCode2 :size="14" />
                </button>
                <button
                  :disabled="busy || file.conflict"
                  :title="group.staged ? '取消暂存' : '暂存文件'"
                  :aria-label="group.staged ? '取消暂存' : '暂存文件'"
                  @click="mutate('stage', { path: file.path, staged: !group.staged })"
                >
                  <Minus v-if="group.staged" :size="16" /><Plus v-else :size="16" />
                </button>
              </div>
              <div v-if="isOpen(file.path, group.staged)" class="patch">
                <p v-if="patchError" class="error">{{ patchError }}</p>
                <p v-else-if="!patch"><LoaderCircle class="spin" :size="14" /></p>
                <p v-else-if="file.conflict">请在编辑器和终端中解决冲突。</p>
                <p v-else-if="patch.binary">二进制文件，无法显示文本差异。</p>
                <p v-else-if="!lines.length">没有可显示的文本差异。</p>
                <div v-else class="code">
                  <div v-for="(line, i) in lines" :key="i" :class="line.type">
                    <i>{{ line.old }}</i
                    ><i>{{ line.next }}</i
                    ><code>{{ line.text }}</code>
                  </div>
                </div>
                <p v-if="patch?.truncated">文件较大，仅显示部分差异。</p>
              </div>
            </article>
          </template>
        </div>
        <footer>
          <textarea
            v-model="message"
            rows="2"
            maxlength="8192"
            aria-label="提交说明"
            placeholder="提交说明"
            :disabled="saving"
            @keydown.ctrl.enter.prevent="commit"
            @keydown.meta.enter.prevent="commit"
          />
          <button
            class="commit"
            :disabled="busy || !stagedCount || !message.trim() || conflicts"
            @click="commit"
          >
            <GitCommitHorizontal :size="15" />
            {{
              conflicts
                ? '请先解决冲突'
                : stagedCount
                  ? '提交已暂存的 ' + stagedCount + ' 个文件'
                  : '请先暂存文件'
            }}
          </button>
        </footer>
      </template>
    </template>
  </section>
</template>

<style scoped>
.git-panel {
  display: flex;
  flex-direction: column;
  height: 100%;
  min-height: 0;
  min-width: 0;
  overflow: hidden;
  color: var(--text);
  background: var(--bg);
  font-size: 13px;
}
header,
.file,
.notice,
.actions,
button,
.stats {
  display: flex;
  align-items: center;
  gap: 6px;
}
header {
  padding: 9px 12px;
  border-bottom: 1px solid var(--border);
}
.spacer {
  flex: 1;
}
button {
  flex: none;
  min-width: 0;
  color: inherit;
  padding: 6px;
  font: inherit;
  border: 0;
  border-radius: 7px;
  background: none;
  cursor: pointer;
}
button:hover:not(:disabled),
button.active {
  background: var(--hover);
}
button:disabled {
  opacity: 0.5;
  cursor: default;
}
button > svg {
  flex: none;
}
button > span,
small {
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
  text-align: left;
}
.branch {
  max-width: 60%;
  font-weight: 500;
}
.stats {
  font:
    12px ui-monospace,
    monospace;
}
b:first-child {
  color: var(--green);
}
b:last-child,
.error {
  color: var(--red);
}
.scroll {
  flex: 1;
  min-height: 0;
  overflow: auto;
  padding: 0 12px 16px;
}
.notice {
  padding: 7px 12px;
  font-size: 12px;
  justify-content: space-between;
  background: var(--surface);
  overflow-wrap: anywhere;
  overflow: auto;
  max-height: 25%;
}
.empty {
  flex: 1;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 12px;
  color: var(--muted);
}
h4 {
  margin: 17px 5px 6px;
  font-size: 12px;
  font-weight: 500;
  color: var(--muted);
}
.option,
.path {
  width: 100%;
  text-align: left;
}
.option span,
.path {
  flex: 1;
}
.option {
  padding: 8px;
  gap: 10px;
}
small,
p {
  color: var(--muted);
  font-size: 12px;
}
.option small {
  display: block;
  margin-top: 3px;
  font-size: 11px;
}
p {
  margin: 7px;
  line-height: 1.6;
}
.actions {
  margin-top: 7px;
  flex-wrap: wrap;
}
.actions button {
  border: 1px solid var(--border);
  padding: 7px 10px;
  justify-content: center;
}
.file {
  gap: 2px;
  padding: 2px 0;
}
.file small {
  margin: 0 4px;
  flex: none;
}
.path span {
  direction: rtl;
  text-overflow: ellipsis;
  unicode-bidi: plaintext;
}
.patch {
  overflow: auto;
  margin: 4px 0 8px;
  border: 1px solid var(--border);
  border-radius: 8px;
}
.code {
  width: max-content;
  min-width: 100%;
  padding: 4px 0;
  font:
    12px/21px ui-monospace,
    Consolas,
    monospace;
}
.code > div {
  display: flex;
}
.code i {
  width: 40px;
  font-style: normal;
  color: var(--muted);
  text-align: right;
  user-select: none;
  padding-right: 7px;
}
.code code {
  font: inherit;
  white-space: pre;
  tab-size: 4;
  padding: 0 10px 0 5px;
}
.code .add {
  background: color-mix(in srgb, var(--green) 12%, transparent);
}
.code .del {
  background: color-mix(in srgb, var(--red) 12%, transparent);
}
.code .hunk {
  background: var(--surface);
  color: var(--muted);
}
footer {
  padding: 12px;
  border-top: 1px solid var(--border);
}
textarea,
input {
  display: block;
  width: 100%;
  padding: 9px 10px;
  border-radius: 8px;
  border: 1px solid var(--border);
  background: var(--bg);
  color: inherit;
  font: inherit;
  resize: vertical;
  max-height: 160px;
}
textarea:focus,
input:focus {
  outline: 1px solid var(--accent);
}
.commit {
  width: 100%;
  margin-top: 8px;
  justify-content: center;
  background: var(--text);
  color: var(--bg);
  padding: 8px;
}
.commit:hover:not(:disabled) {
  background: var(--text);
  opacity: 0.85;
}
.spin {
  animation: rotate 1s linear infinite;
}
@keyframes rotate {
  to {
    transform: rotate(360deg);
  }
}
</style>
