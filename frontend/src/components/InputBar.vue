<script setup lang="ts">
import { ref } from 'vue'
import { NInput, NButton, NIcon } from 'naive-ui'
import { SendOutline } from '@vicons/ionicons5'

const props = defineProps<{ disabled: boolean }>()
const emit = defineEmits<{ submit: [prompt: string] }>()

const input = ref('')

function onSubmit() {
  const text = input.value.trim()
  if (!text || props.disabled) return
  emit('submit', text)
  input.value = ''
}

function onKeydown(e: KeyboardEvent) {
  if (e.key === 'Enter' && !e.shiftKey) {
    e.preventDefault()
    onSubmit()
  }
}
</script>

<template>
  <div style="background: #252526; border-top: 1px solid #2d2d2d; padding: 12px 16px">
    <div style="display: flex; gap: 8px; max-width: 1200px; margin: 0 auto">
      <n-input
        v-model:value="input"
        @keydown="onKeydown"
        :disabled="disabled"
        placeholder="Describe your code changes... (Enter to send)"
        size="large"
        :theme-overrides="{
          color: '#3c3c3c',
          colorFocus: '#3c3c3c',
          border: '1px solid #404040',
          borderHover: '#007acc',
          borderFocus: '#007acc',
          textColor: '#d4d4d4',
          placeholderColor: '#666',
          caretColor: '#d4d4d4',
        }"
      />
      <n-button
        type="primary"
        size="large"
        :disabled="disabled || !input.trim()"
        @click="onSubmit"
      >
        <template #icon>
          <n-icon><SendOutline /></n-icon>
        </template>
        Send
      </n-button>
    </div>
  </div>
</template>
