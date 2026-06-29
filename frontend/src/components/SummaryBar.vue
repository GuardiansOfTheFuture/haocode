<script setup lang="ts">
import { NText, NSpin } from 'naive-ui'

defineProps<{
  summary: string
  isRunning: boolean
}>()
</script>

<template>
  <div style="height: 50px; min-height: 40px; max-height: 60px; background: #1e1e1e; border-top: 1px solid #2d2d2d; display: flex; align-items: center; padding: 0 16px">
    <n-spin v-if="isRunning && !summary" :size="14" style="margin-right: 8px" />
    <n-text depth="3" style="font-size: 13px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap">
      <template v-if="isRunning && !summary">AI 正在分析并修改代码...</template>
      <template v-else-if="summary">{{ summary }}</template>
      <template v-else>等待 AI 任务...</template>
    </n-text>
  </div>
</template>
