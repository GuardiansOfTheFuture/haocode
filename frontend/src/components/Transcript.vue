<script setup lang="ts">
import { nextTick, ref, watch } from 'vue'
import {
  ArrowDown,
  CheckCircle2,
  Circle,
  Copy,
  GitFork,
  LoaderCircle,
  Pencil,
  Play,
  RotateCcw,
  ShieldCheck,
  Wrench,
} from 'lucide-vue-next'
import { basename, busy, copy, engines, modes } from '../workbench'
import type { Turn } from '../workbench'
import Markdown from './Markdown.vue'
import Brand from './Brand.vue'

const props = defineProps<{ turns: Turn[]; thread: string; archived: boolean }>()
const emit = defineEmits<{
  answer: [id: string, allow: boolean]
  fork: [through: string]
  retry: [turn: Turn]
  edit: [turn: Turn]
  implement: []
}>()
const viewport = ref<HTMLElement>()
const parked = ref(false)
function scroll() {
  const el = viewport.value
  parked.value = !!el && el.scrollHeight - el.clientHeight - el.scrollTop > 100
}
function bottom() {
  parked.value = false
  nextTick(() => {
    if (viewport.value) viewport.value.scrollTop = viewport.value.scrollHeight
  })
}
watch([() => props.thread, () => props.turns.length], bottom, { immediate: true })
watch(
  () => props.turns.at(-1),
  () => {
    if (!parked.value) bottom()
  },
)
const toolLabel: Record<string, string> = {
  execute_command: '运行命令',
  apply_patch: '修改文件',
  list_directory: '查看目录',
  read_file: '读取文件',
  search_files: '搜索代码',
  replace_in_file: '编辑文件',
  write_file: '写入文件',
  web_search: '搜索网页',
}
</script>

<template>
  <div ref="viewport" class="transcript" @scroll="scroll">
    <div class="column">
      <article v-for="(t, i) of turns" :key="t.id">
        <div class="question">
          <div class="user-text">{{ t.message }}</div>
          <div v-if="t.attachments.length || t.skill" class="meta">
            <span v-for="a in t.attachments" :key="a.path"
              >{{ basename(a.path) }}{{ a.startLine ? ' L' + a.startLine + '–' + a.endLine : '' }}</span
            >
            <span v-if="t.skill">{{ t.skill.split('/').at(-2) }}</span>
          </div>
          <div class="actions">
            <button class="icon" title="复制问题" @click="copy(t.message)"><Copy /></button
            ><button v-if="!archived" class="icon" title="编辑后重新发送" @click="emit('edit', t)">
              <Pencil />
            </button>
          </div>
        </div>
        <div class="meta">
          <Brand /><strong>HaoCode</strong><span>{{ t.model || engines[t.provider] }}</span> ·
          {{ modes[t.mode].title }}
        </div>
        <details v-if="t.tools.length" class="tools">
          <summary>
            {{ busy(t.status) ? '正在处理' : '已调用工具' }} · {{ t.tools.length }} 次
            <span v-if="busy(t.status)">{{ toolLabel[t.tools.at(-1)!.name] || t.tools.at(-1)!.name }}</span>
          </summary>
          <details v-for="(tool, index) in t.tools" :key="index">
            <summary>
              <Wrench /> {{ toolLabel[tool.name] || tool.name }}
              <span>{{
                String(tool.args.path || tool.args.command || tool.args.pattern || '').slice(0, 70)
              }}</span>
              <span v-if="tool.duration != null">{{ tool.duration.toFixed(1) }}s</span>
            </summary>
            <pre>{{ JSON.stringify(tool.args, null, 2) }}{{ '\n' }}{{ tool.result }}</pre>
          </details>
        </details>
        <div v-if="t.steps.length" class="steps">
          <div v-for="(step, j) in t.steps" :key="j">
            <CheckCircle2 v-if="step.status === 'completed'" class="green" /><LoaderCircle
              v-else-if="step.status === 'inProgress' && busy(t.status)"
              class="spin"
            /><Circle v-else />{{ step.text }}
          </div>
        </div>
        <Markdown v-if="t.content" :value="t.content" />
        <div v-if="t.approval" class="approval">
          <strong><ShieldCheck />允许{{ toolLabel[t.approval.name] || t.approval.name }}？</strong>
          <p>
            {{
              t.approval.args.scope ||
              (t.approval.args.command ? '本次命令将在本机以当前用户权限运行。' : '请检查修改内容。')
            }}
          </p>
          <p v-if="t.approval.args.cwd">目录 {{ t.approval.args.cwd }}</p>
          <p v-if="t.approval.args.reason">{{ t.approval.args.reason }}</p>
          <pre>{{
            t.approval.args.command || t.approval.args.diff || JSON.stringify(t.approval.args, null, 2)
          }}</pre>
          <p v-if="t.approval.args.truncated">内容过长，预览已截断。</p>
          <div class="row">
            <button class="primary" @click="emit('answer', t.approval.id, true)">允许一次</button
            ><button @click="emit('answer', t.approval.id, false)">拒绝</button>
          </div>
        </div>
        <div v-else-if="busy(t.status)" class="meta"><LoaderCircle class="spin" />正在处理…</div>
        <div v-if="t.error" class="error-box">{{ t.error }}</div>
        <div v-if="!busy(t.status)" class="actions">
          <button v-if="t.content" class="icon" title="复制回复" @click="copy(t.content)"><Copy /></button>
          <button v-if="!archived" class="icon" title="重新生成" @click="emit('retry', t)">
            <RotateCcw />
          </button>
          <button class="icon" title="从这里分叉会话" @click="emit('fork', t.id)"><GitFork /></button>
          <span v-if="t.status === 'stopped'">已停止</span>
          <span v-if="t.ended">{{ Math.max(0, t.ended - t.started).toFixed(1) }} 秒</span>
          <span v-if="t.usage">{{ (t.usage.input + t.usage.output).toLocaleString() }} tokens</span>
          <button
            v-if="t.mode === 'plan' && t.status === 'done' && i === turns.length - 1 && !archived"
            class="outline end"
            @click="emit('implement')"
          >
            <Play />执行计划
          </button>
        </div>
      </article>
    </div>
    <button v-if="parked" class="jump icon" title="返回最新消息" @click="bottom"><ArrowDown /></button>
  </div>
</template>

<style scoped>
.transcript {
  min-height: 0;
  overflow: auto;
  flex: 1;
  padding: 26px 0 18px;
  scrollbar-gutter: stable both-edges;
}
article + article {
  margin-top: 35px;
}
.question {
  display: flex;
  flex-direction: column;
  align-items: flex-end;
  margin-bottom: 12px;
}
.user-text {
  font-size: 15px;
  line-height: 1.7;
  white-space: pre-wrap;
  overflow-wrap: anywhere;
  max-width: 86%;
  padding: 11px 17px;
  background: var(--hover);
  border-radius: 20px;
}
.meta,
.actions,
.steps > div,
.approval strong {
  display: flex;
  align-items: center;
  gap: 8px;
}
.meta,
.actions {
  flex-wrap: wrap;
  color: var(--muted);
  font-size: 12px;
  margin: 8px 0;
}
.meta strong,
.meta .brand {
  color: var(--text);
  font-size: 14px;
}
.meta .brand {
  height: 22px;
  width: 22px;
}
.actions {
  margin-top: 6px;
  gap: 5px;
}
.actions .icon {
  width: 26px;
  height: 26px;
}
.actions svg,
.steps svg,
.tools svg {
  width: 14px;
  height: 14px;
}
.question .actions {
  opacity: 0;
  margin: 3px 0;
}
.question:hover .actions,
.question:focus-within .actions {
  opacity: 1;
}
.tools,
.steps {
  background: var(--surface);
  padding: 10px 13px;
  border-radius: 11px;
  margin: 10px 0;
  font-size: 13px;
  line-height: 1.8;
}
summary {
  cursor: pointer;
  overflow-wrap: anywhere;
}
summary span {
  color: var(--muted);
  margin-left: 6px;
}
.tools details {
  padding-left: 12px;
}
.tools svg {
  vertical-align: text-bottom;
}
pre {
  max-height: 280px;
  overflow: auto;
  padding: 12px;
  background: var(--bg);
  border-radius: 9px;
  white-space: pre-wrap;
  overflow-wrap: anywhere;
  font: 12px/1.6 var(--mono);
}
.approval {
  border: 1px solid var(--border);
  border-radius: 14px;
  padding: 15px;
  background: var(--surface);
}
.approval p {
  font-size: 13px;
  color: var(--muted);
}
.jump {
  position: sticky;
  bottom: 0;
  left: calc(50% - 16px);
  background: var(--bg);
  box-shadow: var(--shadow);
  border: 1px solid var(--border);
  border-radius: 50%;
}
</style>
