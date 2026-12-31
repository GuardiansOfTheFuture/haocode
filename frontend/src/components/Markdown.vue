<script setup lang="ts">
import { computed } from 'vue'
import { marked } from 'marked'
import DOMPurify from 'dompurify'
import { copy } from '../workbench'

const props = defineProps<{ value: string }>()
const html = computed(() => {
  const safe = DOMPurify.sanitize(marked.parse(props.value, { async: false, breaks: true }), {
    ALLOWED_TAGS: [
      'p',
      'strong',
      'em',
      'a',
      'code',
      'pre',
      'br',
      'del',
      'ul',
      'ol',
      'li',
      'blockquote',
      'hr',
      'h1',
      'h2',
      'h3',
      'h4',
      'h5',
      'h6',
      'table',
      'thead',
      'tbody',
      'tr',
      'td',
      'th',
      's',
      'b',
      'i',
    ],
    ALLOWED_ATTR: ['href', 'title', 'start', 'class'],
    ALLOWED_URI_REGEXP: /^https?:\/\//i,
    ALLOW_DATA_ATTR: false,
  })
  const template = document.createElement('template')
  template.innerHTML = safe
  template.content.querySelectorAll('a').forEach((a) => {
    a.target = '_blank'
    a.rel = 'noopener noreferrer'
  })
  template.content.querySelectorAll('pre').forEach((pre) => {
    const button = document.createElement('button')
    button.textContent = '复制代码'
    pre.prepend(button)
  })
  return template.innerHTML
})
function click(e: MouseEvent) {
  const target = e.target as HTMLElement
  if (target.matches('pre > button')) copy(target.parentElement?.querySelector('code')?.textContent || '')
}
</script>
<template><div class="prose" @click="click" v-html="html"></div></template>
