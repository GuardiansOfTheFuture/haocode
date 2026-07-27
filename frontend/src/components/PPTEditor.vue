<script setup lang="ts">
import { ref, computed, watch, onMounted } from 'vue'

// Types
interface SlideData {
  title: string
  content: string[]
  layout: string
  notes: string
  subtitle: string
}

interface PPTData {
  title: string
  subtitle: string
  author: string
  template: string
  slides: SlideData[]
}

// Props
const props = defineProps<{
  pptData?: PPTData | null
}>()

// State
const isExporting = ref(false)
const localPptData = ref<PPTData | null>(null)
const currentSlideIndex = ref(0)
const editingSlide = ref<SlideData | null>(null)
const slideDirection = ref<'left' | 'right'>('right')

// 监听 prop 变化，同步到本地状态
watch(() => props.pptData, (newData) => {
  if (newData) {
    localPptData.value = newData
    currentSlideIndex.value = 0
    editingSlide.value = null
  }
}, { immediate: true })

// 从 API 加载 PPT 数据
async function loadPPTData() {
  try {
    const res = await fetch('/api/ppt/state')
    if (!res.ok) return
    const data = await res.json()
    if (data.ppt) {
      localPptData.value = data.ppt
    }
  } catch (e) {
    console.error('加载 PPT 数据失败:', e)
  }
}

onMounted(() => {
  // 如果没有 prop 数据，尝试从 API 加载
  if (!props.pptData) {
    loadPPTData()
  }
})

// Computed
const currentSlide = computed(() => {
  if (!localPptData.value || currentSlideIndex.value >= localPptData.value.slides.length) {
    return null
  }
  return localPptData.value.slides[currentSlideIndex.value]
})

const totalSlides = computed(() => localPptData.value?.slides.length || 0)

// Watch slide changes for animation direction
watch(currentSlideIndex, (newVal, oldVal) => {
  slideDirection.value = newVal > oldVal ? 'right' : 'left'
})

// Export PPT
async function exportPPT() {
  isExporting.value = true
  try {
    const res = await fetch('/api/ppt/export', { method: 'POST' })
    if (!res.ok) throw new Error(`HTTP ${res.status}`)
    const data = await res.json()

    if (data.error) {
      alert(data.error)
      return
    }

    if (!data.download_url || !data.filename) {
      alert('导出失败：服务器返回数据不完整')
      return
    }

    const link = document.createElement('a')
    link.href = data.download_url
    link.download = data.filename
    document.body.appendChild(link)
    link.click()
    document.body.removeChild(link)
  } catch (e) {
    console.error('导出 PPT 失败:', e)
    alert('导出 PPT 失败，请重试')
  } finally {
    isExporting.value = false
  }
}

// Update slide
async function updateSlide() {
  if (!editingSlide.value || !localPptData.value) return

  try {
    const res = await fetch('/api/ppt/update', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        slide_index: currentSlideIndex.value,
        title: editingSlide.value.title,
        content: editingSlide.value.content,
        notes: editingSlide.value.notes
      })
    })
    if (!res.ok) throw new Error(`HTTP ${res.status}`)
    const data = await res.json()

    if (data.error) {
      alert(data.error)
      return
    }

    if (data.slide) {
      localPptData.value.slides[currentSlideIndex.value] = data.slide
    }
    editingSlide.value = null
  } catch (e) {
    console.error('更新幻灯片失败:', e)
    alert('更新失败，请重试')
  }
}

// Add slide
async function addSlide() {
  if (!localPptData.value) return

  try {
    const res = await fetch(`/api/ppt/add-slide?index=${currentSlideIndex.value + 1}`, { method: 'POST' })
    if (!res.ok) throw new Error(`HTTP ${res.status}`)
    const data = await res.json()

    if (data.error) {
      alert(data.error)
      return
    }

    if (data.success) {
      await refreshPPTData()
      currentSlideIndex.value = currentSlideIndex.value + 1
    }
  } catch (e) {
    console.error('添加幻灯片失败:', e)
    alert('添加失败，请重试')
  }
}

// Remove slide
async function removeSlide() {
  if (!localPptData.value || localPptData.value.slides.length <= 1) {
    alert('至少保留一张幻灯片')
    return
  }

  try {
    const res = await fetch(`/api/ppt/remove-slide?index=${currentSlideIndex.value}`, { method: 'POST' })
    if (!res.ok) throw new Error(`HTTP ${res.status}`)
    const data = await res.json()

    if (data.error) {
      alert(data.error)
      return
    }

    if (data.success) {
      await refreshPPTData()
      if (currentSlideIndex.value >= (localPptData.value?.slides.length || 0)) {
        currentSlideIndex.value = Math.max(0, (localPptData.value?.slides.length || 1) - 1)
      }
    }
  } catch (e) {
    console.error('删除幻灯片失败:', e)
  }
}

// Refresh PPT data from server
async function refreshPPTData() {
  try {
    const res = await fetch('/api/ppt/state')
    if (!res.ok) throw new Error(`HTTP ${res.status}`)
    const data = await res.json()
    if (data.ppt) {
      localPptData.value = data.ppt
    }
  } catch (e) {
    console.error('刷新 PPT 数据失败:', e)
  }
}

// Start editing
function startEditing() {
  if (currentSlide.value) {
    editingSlide.value = { ...currentSlide.value }
  }
}

// Navigate slides
function goToSlide(index: number) {
  if (index >= 0 && index < totalSlides.value) {
    currentSlideIndex.value = index
    editingSlide.value = null
  }
}

function prevSlide() {
  goToSlide(currentSlideIndex.value - 1)
}

function nextSlide() {
  goToSlide(currentSlideIndex.value + 1)
}

// Reset
function reset() {
  localPptData.value = null
  currentSlideIndex.value = 0
  editingSlide.value = null
}

// Clean content for display
function cleanContent(item: string): string {
  return item.replace(/^[•\-\*]\s*/, '').replace(/^\n/, '')
}

// Keyboard navigation (忽略输入框内的按键)
function onKeydown(e: KeyboardEvent) {
  const target = e.target as HTMLElement
  if (target.tagName === 'INPUT' || target.tagName === 'TEXTAREA') return
  if (e.key === 'ArrowLeft') prevSlide()
  if (e.key === 'ArrowRight') nextSlide()
}
</script>

<template>
  <div class="ppt-editor" @keydown="onKeydown" tabindex="0">
    <!-- Header -->
    <div class="ppt-header">
      <div class="header-left">
        <div class="header-icon">
          <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="url(#ppt-gradient)" stroke-width="2">
            <defs>
              <linearGradient id="ppt-gradient" x1="0%" y1="0%" x2="100%" y2="100%">
                <stop offset="0%" stop-color="#667eea"/>
                <stop offset="100%" stop-color="#764ba2"/>
              </linearGradient>
            </defs>
            <rect x="2" y="3" width="20" height="14" rx="2" ry="2"/>
            <line x1="8" y1="21" x2="16" y2="21"/>
            <line x1="12" y1="17" x2="12" y2="21"/>
          </svg>
        </div>
        <div class="header-text">
          <h2>PPT 制作</h2>
          <span v-if="!localPptData">在聊天中描述你的需求</span>
          <span v-else>{{ localPptData.title }}</span>
        </div>
      </div>
      <div class="header-right">
        <button v-if="localPptData" class="btn-icon" @click="reset" title="新建 PPT">
          <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
            <path d="M12 5v14M5 12h14"/>
          </svg>
        </button>
        <button v-if="localPptData" class="btn-export" @click="exportPPT" :disabled="isExporting">
          <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
            <path d="M21 15v4a2 2 0 01-2 2H5a2 2 0 01-2-2v-4"/>
            <polyline points="7 10 12 15 17 10"/>
            <line x1="12" y1="15" x2="12" y2="3"/>
          </svg>
          <span>{{ isExporting ? '导出中...' : '导出 .pptx' }}</span>
        </button>
      </div>
    </div>

    <!-- Empty State -->
    <div v-if="!localPptData" class="empty-state">
      <div class="empty-icon-wrap">
        <svg width="80" height="80" viewBox="0 0 24 24" fill="none" stroke="url(#empty-grad)" stroke-width="0.8">
          <defs>
            <linearGradient id="empty-grad" x1="0%" y1="0%" x2="100%" y2="100%">
              <stop offset="0%" stop-color="#667eea" stop-opacity="0.6"/>
              <stop offset="100%" stop-color="#764ba2" stop-opacity="0.6"/>
            </linearGradient>
          </defs>
          <rect x="2" y="3" width="20" height="14" rx="2" ry="2"/>
          <line x1="8" y1="21" x2="16" y2="21"/>
          <line x1="12" y1="17" x2="12" y2="21"/>
          <path d="M7 8h4M7 11h6" stroke-linecap="round"/>
        </svg>
      </div>
      <h3 class="empty-title">PPT 制作</h3>
      <p class="empty-desc">在右侧聊天中描述你的 PPT 需求</p>
      <div class="empty-examples">
        <div class="example-tag">📊 做一个市场分析报告</div>
        <div class="example-tag">📚 学术论文答辩 PPT</div>
        <div class="example-tag">🚀 产品发布演示</div>
      </div>
    </div>

    <!-- Preview Panel -->
    <div v-if="localPptData && currentSlide" class="preview-panel">
      <!-- Slide Preview -->
      <div class="preview-main">
        <Transition :name="slideDirection === 'right' ? 'slide-right' : 'slide-left'" mode="out-in">
          <div class="slide-frame" :key="currentSlideIndex">
            <div class="slide-content">
              <!-- Cover / Title Slide -->
              <div v-if="currentSlide.layout === 'cover' || currentSlideIndex === 0" class="slide-layout cover">
                <div class="cover-decoration">
                  <div class="cover-circle c1"></div>
                  <div class="cover-circle c2"></div>
                </div>
                <div class="cover-badge">{{ localPptData.subtitle || '演示文稿' }}</div>
                <h1 class="cover-title">{{ currentSlide.title }}</h1>
                <div class="cover-divider"></div>
                <p class="cover-subtitle" v-if="currentSlide.subtitle">{{ currentSlide.subtitle }}</p>
                <p class="cover-subtitle" v-else-if="currentSlide.content.length">{{ cleanContent(currentSlide.content[0]) }}</p>
              </div>
              <!-- TOC Slide -->
              <div v-else-if="currentSlide.layout === 'toc'" class="slide-layout toc">
                <div class="slide-header">
                  <h2 class="slide-title">{{ currentSlide.title }}</h2>
                  <div class="title-accent"></div>
                </div>
                <div class="toc-grid">
                  <div v-for="(item, i) in currentSlide.content" :key="i" class="toc-card">
                    <span class="toc-num">{{ String(i + 1).padStart(2, '0') }}</span>
                    <span class="toc-text">{{ item.replace(/^\d+\.\s*/, '') }}</span>
                  </div>
                </div>
              </div>
              <!-- Summary Slide -->
              <div v-else-if="currentSlide.layout === 'summary'" class="slide-layout summary">
                <div class="summary-decoration">
                  <div class="summary-circle"></div>
                </div>
                <h2 class="summary-title">{{ currentSlide.title }}</h2>
                <div class="summary-divider"></div>
                <div class="summary-items">
                  <div v-for="(item, i) in currentSlide.content" :key="i" class="summary-item">
                    {{ cleanContent(item) }}
                  </div>
                </div>
              </div>
              <!-- Two Column Layout -->
              <div v-else-if="currentSlide.layout === 'two_column'" class="slide-layout two-column">
                <div class="slide-header">
                  <h2 class="slide-title">{{ currentSlide.title }}</h2>
                  <p v-if="currentSlide.subtitle" class="slide-subtitle">{{ currentSlide.subtitle }}</p>
                  <div class="title-accent"></div>
                </div>
                <div class="two-col-grid">
                  <div v-for="(item, i) in currentSlide.content" :key="i" class="two-col-item">
                    <span class="item-dot"></span>
                    <span>{{ cleanContent(item) }}</span>
                  </div>
                </div>
              </div>
              <!-- Timeline Layout -->
              <div v-else-if="currentSlide.layout === 'timeline'" class="slide-layout timeline">
                <div class="slide-header">
                  <h2 class="slide-title">{{ currentSlide.title }}</h2>
                  <p v-if="currentSlide.subtitle" class="slide-subtitle">{{ currentSlide.subtitle }}</p>
                  <div class="title-accent"></div>
                </div>
                <div class="timeline-track">
                  <div v-for="(item, i) in currentSlide.content" :key="i" class="timeline-node">
                    <div class="timeline-dot"></div>
                    <div class="timeline-content">{{ cleanContent(item) }}</div>
                  </div>
                </div>
              </div>
              <!-- Metrics Layout -->
              <div v-else-if="currentSlide.layout === 'metrics'" class="slide-layout metrics">
                <div class="slide-header">
                  <h2 class="slide-title">{{ currentSlide.title }}</h2>
                  <p v-if="currentSlide.subtitle" class="slide-subtitle">{{ currentSlide.subtitle }}</p>
                  <div class="title-accent"></div>
                </div>
                <div class="metrics-grid">
                  <div v-for="(item, i) in currentSlide.content" :key="i" class="metric-card">
                    <span class="metric-value">{{ cleanContent(item) }}</span>
                  </div>
                </div>
              </div>
              <!-- Default Content -->
              <div v-else class="slide-layout content">
                <div class="slide-header">
                  <h2 class="slide-title">{{ currentSlide.title }}</h2>
                  <p v-if="currentSlide.subtitle" class="slide-subtitle">{{ currentSlide.subtitle }}</p>
                  <div class="title-accent"></div>
                </div>
                <ul class="content-list">
                  <li v-for="(item, i) in currentSlide.content" :key="i" class="content-item"
                      :class="{
                        'highlight': item.startsWith('\n'),
                        'citation-item': item.includes('📚 来源'),
                        'so-what-item': item.includes('💡 核心解读')
                      }">
                    <span class="item-bullet" v-if="!item.startsWith('\n') && !item.includes('📚') && !item.includes('💡')"></span>
                    <span class="item-text"
                          :class="{
                            'highlight-text': item.startsWith('\n'),
                            'citation-text': item.includes('📚 来源'),
                            'so-what-text': item.includes('💡 核心解读')
                          }">{{ cleanContent(item) }}</span>
                  </li>
                </ul>
              </div>
            </div>
          </div>
        </Transition>

        <!-- Navigation -->
        <div class="slide-nav">
          <button class="nav-btn" @click="prevSlide" :disabled="currentSlideIndex === 0">
            <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5">
              <polyline points="15 18 9 12 15 6"/>
            </svg>
          </button>
          
          <div class="nav-info">
            <span class="nav-current">{{ currentSlideIndex + 1 }}</span>
            <span class="nav-sep">/</span>
            <span class="nav-total">{{ totalSlides }}</span>
          </div>

          <button class="nav-btn" @click="nextSlide" :disabled="currentSlideIndex === totalSlides - 1">
            <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5">
              <polyline points="9 18 15 12 9 6"/>
            </svg>
          </button>

          <div class="nav-divider"></div>

          <button class="nav-btn" @click="startEditing" title="编辑幻灯片">
            <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
              <path d="M11 4H4a2 2 0 00-2 2v14a2 2 0 002 2h14a2 2 0 002-2v-7"/>
              <path d="M18.5 2.5a2.121 2.121 0 013 3L12 15l-4 1 1-4 9.5-9.5z"/>
            </svg>
          </button>
          <button class="nav-btn" @click="addSlide" title="添加幻灯片">
            <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
              <line x1="12" y1="5" x2="12" y2="19"/>
              <line x1="5" y1="12" x2="19" y2="12"/>
            </svg>
          </button>
          <button class="nav-btn danger" @click="removeSlide" title="删除幻灯片">
            <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
              <polyline points="3 6 5 6 21 6"/>
              <path d="M19 6v14a2 2 0 01-2 2H7a2 2 0 01-2-2V6m3 0V4a2 2 0 012-2h4a2 2 0 012 2v2"/>
            </svg>
          </button>
        </div>
      </div>

      <!-- Thumbnails -->
      <div class="thumbnails-bar">
        <div class="thumbnails-scroll">
          <div
            v-for="(slide, i) in localPptData.slides"
            :key="i"
            class="thumb-item"
            :class="{ active: i === currentSlideIndex, cover: i === 0 }"
            @click="goToSlide(i)"
          >
            <span class="thumb-num">{{ i + 1 }}</span>
            <span class="thumb-label">{{ slide.title }}</span>
          </div>
        </div>
      </div>

      <!-- Edit Panel -->
      <Transition name="slide-up">
        <div v-if="editingSlide" class="edit-panel">
          <div class="edit-header">
            <h3>编辑幻灯片 {{ currentSlideIndex + 1 }}</h3>
            <button class="btn-close" @click="editingSlide = null">
              <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                <line x1="18" y1="6" x2="6" y2="18"/>
                <line x1="6" y1="6" x2="18" y2="18"/>
              </svg>
            </button>
          </div>
          <div class="edit-body">
            <div class="edit-field">
              <label>标题</label>
              <input v-model="editingSlide.title" class="edit-input" placeholder="输入幻灯片标题" />
            </div>
            <div class="edit-field">
              <label>内容（每行一条）</label>
              <textarea
                :value="editingSlide.content.join('\n')"
                @input="editingSlide.content = ($event.target as HTMLTextAreaElement).value.split('\n').filter(line => line.trim())"
                class="edit-textarea"
                rows="6"
                placeholder="输入内容，每行一条"
              />
            </div>
          </div>
          <div class="edit-footer">
            <button class="btn-cancel" @click="editingSlide = null">取消</button>
            <button class="btn-save" @click="updateSlide">保存修改</button>
          </div>
        </div>
      </Transition>
    </div>
  </div>
</template>

<style scoped>
/* ============================================
   PPT Editor - Premium Design
   ============================================ */

.ppt-editor {
  height: 100%;
  display: flex;
  flex-direction: column;
  background: #F8FAFC;
  font-family: 'Inter', -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif;
  color: #1E293B;
  outline: none;
}

/* ============================================
   Header
   ============================================ */

.ppt-header {
  height: 52px;
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 0 16px;
  background: white;
  border-bottom: 1px solid rgba(0, 0, 0, 0.06);
  flex-shrink: 0;
}

.header-left {
  display: flex;
  align-items: center;
  gap: 10px;
}

.header-icon {
  width: 32px;
  height: 32px;
  display: flex;
  align-items: center;
  justify-content: center;
  background: linear-gradient(135deg, rgba(102, 126, 234, 0.1), rgba(118, 75, 162, 0.1));
  border-radius: 8px;
}

.header-text h2 {
  font-size: 14px;
  font-weight: 600;
  margin: 0;
  color: #0F172A;
}

.header-text span {
  font-size: 11px;
  color: #94A3B8;
}

.header-right {
  display: flex;
  align-items: center;
  gap: 6px;
}

.btn-icon {
  width: 30px;
  height: 30px;
  display: flex;
  align-items: center;
  justify-content: center;
  border: none;
  background: #F1F5F9;
  border-radius: 7px;
  color: #64748B;
  cursor: pointer;
  transition: all 0.15s;
}

.btn-icon:hover {
  background: #E2E8F0;
  color: #475569;
}

.btn-export {
  display: flex;
  align-items: center;
  gap: 5px;
  padding: 6px 12px;
  background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
  color: white;
  border: none;
  border-radius: 7px;
  font-size: 12px;
  font-weight: 500;
  cursor: pointer;
  transition: all 0.2s;
  box-shadow: 0 2px 8px rgba(102, 126, 234, 0.3);
}

.btn-export:hover {
  transform: translateY(-1px);
  box-shadow: 0 4px 12px rgba(102, 126, 234, 0.4);
}

.btn-export:disabled {
  opacity: 0.7;
  cursor: not-allowed;
  transform: none;
}

/* ============================================
   Empty State
   ============================================ */

.empty-state {
  flex: 1;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 16px;
  padding: 40px;
}

.empty-icon-wrap {
  opacity: 0.5;
  animation: float 4s ease-in-out infinite;
}

@keyframes float {
  0%, 100% { transform: translateY(0); }
  50% { transform: translateY(-10px); }
}

.empty-title {
  font-size: 20px;
  font-weight: 700;
  color: #334155;
  margin: 0;
}

.empty-desc {
  font-size: 13px;
  color: #94A3B8;
  margin: 0;
}

.empty-examples {
  display: flex;
  gap: 8px;
  margin-top: 8px;
  flex-wrap: wrap;
  justify-content: center;
}

.example-tag {
  padding: 6px 12px;
  background: white;
  border: 1px solid #E2E8F0;
  border-radius: 20px;
  font-size: 12px;
  color: #64748B;
  transition: all 0.2s;
}

.example-tag:hover {
  border-color: #667eea;
  color: #667eea;
}

/* ============================================
   Preview Panel
   ============================================ */

.preview-panel {
  flex: 1;
  display: flex;
  flex-direction: column;
  overflow: hidden;
}

.preview-main {
  flex: 1;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  padding: 20px;
  min-height: 0;
}

/* ============================================
   Slide Frame
   ============================================ */

.slide-frame {
  width: 100%;
  max-width: 480px;
  aspect-ratio: 16 / 9;
  background: white;
  border-radius: 12px;
  box-shadow: 
    0 4px 6px -1px rgba(0, 0, 0, 0.1),
    0 2px 4px -2px rgba(0, 0, 0, 0.1),
    0 0 0 1px rgba(0, 0, 0, 0.05);
  overflow: hidden;
}

.slide-content {
  width: 100%;
  height: 100%;
  padding: 20px;
}

.slide-layout {
  height: 100%;
  display: flex;
  flex-direction: column;
}

/* ============================================
   Cover Slide
   ============================================ */

.slide-layout.cover {
  align-items: center;
  justify-content: center;
  text-align: center;
  background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
  color: white;
  position: relative;
  overflow: hidden;
}

.cover-decoration {
  position: absolute;
  top: 0;
  left: 0;
  right: 0;
  bottom: 0;
  pointer-events: none;
}

.cover-circle {
  position: absolute;
  border-radius: 50%;
  background: rgba(255, 255, 255, 0.08);
}

.cover-circle.c1 {
  width: 200px;
  height: 200px;
  top: -60px;
  right: -40px;
}

.cover-circle.c2 {
  width: 150px;
  height: 150px;
  bottom: -40px;
  left: -30px;
}

.cover-badge {
  font-size: 10px;
  font-weight: 600;
  text-transform: uppercase;
  letter-spacing: 3px;
  opacity: 0.8;
  margin-bottom: 12px;
  position: relative;
  z-index: 1;
}

.cover-title {
  font-size: 20px;
  font-weight: 700;
  margin: 0 0 12px 0;
  line-height: 1.3;
  position: relative;
  z-index: 1;
}

.cover-divider {
  width: 48px;
  height: 2px;
  background: rgba(255,255,255,0.4);
  margin-bottom: 12px;
  position: relative;
  z-index: 1;
}

.cover-subtitle {
  font-size: 11px;
  opacity: 0.9;
  margin: 0;
  position: relative;
  z-index: 1;
}

/* ============================================
   Slide Header (shared)
   ============================================ */

.slide-header {
  margin-bottom: 12px;
}

.slide-title {
  font-size: 14px;
  font-weight: 700;
  color: #0F172A;
  margin: 0 0 4px 0;
}

.slide-subtitle {
  font-size: 10px;
  color: #94A3B8;
  margin: 0 0 6px 0;
}

.title-accent {
  width: 32px;
  height: 3px;
  background: linear-gradient(90deg, #667eea, #764ba2);
  border-radius: 2px;
}

/* ============================================
   Content Slide
   ============================================ */

.slide-layout.content {
  background: white;
}

.content-list {
  list-style: none;
  padding: 0;
  margin: 0;
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.content-item {
  display: flex;
  align-items: flex-start;
  gap: 8px;
  font-size: 11px;
  color: #475569;
  line-height: 1.5;
}

.content-item.highlight {
  background: linear-gradient(135deg, rgba(102, 126, 234, 0.08), rgba(118, 75, 162, 0.08));
  padding: 8px 12px;
  border-radius: 8px;
  border-left: 3px solid #667eea;
}

.item-bullet {
  width: 5px;
  height: 5px;
  background: linear-gradient(135deg, #667eea, #764ba2);
  border-radius: 50%;
  margin-top: 6px;
  flex-shrink: 0;
}

.item-text {
  flex: 1;
}

.highlight-text {
  font-weight: 600;
  color: #667eea;
}

/* 学术风格：引用来源 */
.content-item.citation-item {
  background: #F8FAFC;
  padding: 6px 10px;
  border-radius: 6px;
  border-left: 3px solid #94A3B8;
  font-size: 10px;
}

.citation-text {
  color: #64748B;
  font-style: italic;
}

/* 学术风格：So What 解读 */
.content-item.so-what-item {
  background: linear-gradient(135deg, rgba(16, 185, 129, 0.08), rgba(5, 150, 105, 0.08));
  padding: 8px 12px;
  border-radius: 8px;
  border-left: 3px solid #10B981;
}

.so-what-text {
  font-weight: 600;
  color: #059669;
  font-size: 11px;
}

/* ============================================
   TOC Slide
   ============================================ */

.slide-layout.toc {
  background: white;
}

.toc-grid {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 8px;
}

.toc-card {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 8px 10px;
  background: #F8FAFC;
  border-radius: 8px;
  border: 1px solid #E2E8F0;
  transition: all 0.15s;
}

.toc-card:hover {
  border-color: #CBD5E1;
  background: #F1F5F9;
}

.toc-num {
  font-size: 14px;
  font-weight: 700;
  color: #667eea;
  min-width: 24px;
}

.toc-text {
  font-size: 10px;
  color: #475569;
  line-height: 1.3;
}

/* ============================================
   Summary Slide
   ============================================ */

.slide-layout.summary {
  background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
  color: white;
  align-items: center;
  justify-content: center;
  text-align: center;
  position: relative;
  overflow: hidden;
}

.summary-decoration {
  position: absolute;
  top: 0;
  left: 0;
  right: 0;
  bottom: 0;
  pointer-events: none;
}

.summary-circle {
  position: absolute;
  width: 300px;
  height: 300px;
  border-radius: 50%;
  background: rgba(255, 255, 255, 0.05);
  top: -100px;
  right: -100px;
}

.summary-title {
  font-size: 18px;
  font-weight: 700;
  margin: 0 0 10px 0;
  position: relative;
  z-index: 1;
}

.summary-divider {
  width: 48px;
  height: 2px;
  background: rgba(255,255,255,0.4);
  margin-bottom: 14px;
  position: relative;
  z-index: 1;
}

.summary-items {
  display: flex;
  flex-direction: column;
  gap: 8px;
  position: relative;
  z-index: 1;
}

.summary-item {
  font-size: 11px;
  opacity: 0.9;
  padding: 4px 12px;
  background: rgba(255, 255, 255, 0.1);
  border-radius: 6px;
}

/* ============================================
   Two Column Layout
   ============================================ */

.slide-layout.two-column {
  background: white;
}

.two-col-grid {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 8px;
}

.two-col-item {
  display: flex;
  align-items: flex-start;
  gap: 6px;
  font-size: 10px;
  color: #475569;
  line-height: 1.4;
  padding: 6px 8px;
  background: #F8FAFC;
  border-radius: 6px;
}

.item-dot {
  width: 4px;
  height: 4px;
  background: linear-gradient(135deg, #667eea, #764ba2);
  border-radius: 50%;
  margin-top: 5px;
  flex-shrink: 0;
}

/* ============================================
   Timeline Layout
   ============================================ */

.slide-layout.timeline {
  background: white;
}

.timeline-track {
  display: flex;
  flex-direction: column;
  gap: 10px;
  padding-left: 12px;
}

.timeline-node {
  display: flex;
  align-items: flex-start;
  gap: 12px;
  position: relative;
}

.timeline-node::before {
  content: '';
  position: absolute;
  left: 4px;
  top: 14px;
  bottom: -10px;
  width: 1px;
  background: #E2E8F0;
}

.timeline-node:last-child::before {
  display: none;
}

.timeline-dot {
  width: 9px;
  height: 9px;
  background: linear-gradient(135deg, #667eea, #764ba2);
  border-radius: 50%;
  margin-top: 4px;
  flex-shrink: 0;
  position: relative;
  z-index: 1;
}

.timeline-content {
  font-size: 10px;
  color: #475569;
  line-height: 1.4;
}

/* ============================================
   Metrics Layout
   ============================================ */

.slide-layout.metrics {
  background: white;
}

.metrics-grid {
  display: grid;
  grid-template-columns: repeat(2, 1fr);
  gap: 8px;
}

.metric-card {
  padding: 12px;
  background: linear-gradient(135deg, rgba(102, 126, 234, 0.05), rgba(118, 75, 162, 0.05));
  border: 1px solid rgba(102, 126, 234, 0.15);
  border-radius: 8px;
  text-align: center;
}

.metric-value {
  font-size: 10px;
  color: #334155;
  font-weight: 500;
}

/* ============================================
   Navigation
   ============================================ */

.slide-nav {
  display: flex;
  align-items: center;
  gap: 6px;
  margin-top: 16px;
  padding: 6px 10px;
  background: white;
  border-radius: 10px;
  box-shadow: 0 1px 3px rgba(0,0,0,0.08);
}

.nav-btn {
  width: 30px;
  height: 30px;
  display: flex;
  align-items: center;
  justify-content: center;
  border: none;
  background: transparent;
  border-radius: 7px;
  color: #64748B;
  cursor: pointer;
  transition: all 0.15s;
}

.nav-btn:hover:not(:disabled) {
  background: #F1F5F9;
  color: #475569;
}

.nav-btn:disabled {
  opacity: 0.3;
  cursor: not-allowed;
}

.nav-btn.danger:hover {
  background: #FEF2F2;
  color: #EF4444;
}

.nav-info {
  display: flex;
  align-items: baseline;
  gap: 3px;
  min-width: 40px;
  justify-content: center;
}

.nav-current {
  font-size: 15px;
  font-weight: 700;
  color: #0F172A;
}

.nav-sep {
  color: #CBD5E1;
  font-size: 12px;
}

.nav-total {
  font-size: 11px;
  color: #94A3B8;
}

.nav-divider {
  width: 1px;
  height: 18px;
  background: #E2E8F0;
}

/* ============================================
   Thumbnails
   ============================================ */

.thumbnails-bar {
  padding: 10px 16px;
  background: white;
  border-top: 1px solid rgba(0,0,0,0.06);
}

.thumbnails-scroll {
  display: flex;
  gap: 6px;
  overflow-x: auto;
  padding-bottom: 2px;
}

.thumbnails-scroll::-webkit-scrollbar {
  height: 3px;
}

.thumbnails-scroll::-webkit-scrollbar-thumb {
  background: #CBD5E1;
  border-radius: 2px;
}

.thumb-item {
  flex-shrink: 0;
  display: flex;
  align-items: center;
  gap: 5px;
  padding: 5px 10px;
  background: #F8FAFC;
  border: 1px solid #E2E8F0;
  border-radius: 6px;
  cursor: pointer;
  transition: all 0.15s;
}

.thumb-item:hover {
  background: #F1F5F9;
  border-color: #CBD5E1;
}

.thumb-item.active {
  background: linear-gradient(135deg, rgba(102, 126, 234, 0.1), rgba(118, 75, 162, 0.1));
  border-color: #667eea;
}

.thumb-item.cover {
  background: linear-gradient(135deg, rgba(102, 126, 234, 0.05), rgba(118, 75, 162, 0.05));
}

.thumb-num {
  font-size: 10px;
  font-weight: 700;
  color: #667eea;
}

.thumb-label {
  font-size: 10px;
  color: #64748B;
  max-width: 80px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

/* ============================================
   Edit Panel
   ============================================ */

.edit-panel {
  background: white;
  border-top: 1px solid rgba(0,0,0,0.1);
  box-shadow: 0 -4px 12px rgba(0,0,0,0.05);
}

.edit-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 10px 16px;
  border-bottom: 1px solid #F1F5F9;
}

.edit-header h3 {
  font-size: 13px;
  font-weight: 600;
  color: #0F172A;
  margin: 0;
}

.btn-close {
  width: 24px;
  height: 24px;
  display: flex;
  align-items: center;
  justify-content: center;
  border: none;
  background: #F1F5F9;
  border-radius: 6px;
  color: #64748B;
  cursor: pointer;
  transition: all 0.15s;
}

.btn-close:hover {
  background: #E2E8F0;
}

.edit-body {
  padding: 12px 16px;
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.edit-field label {
  display: block;
  font-size: 11px;
  font-weight: 600;
  color: #64748B;
  margin-bottom: 4px;
  text-transform: uppercase;
  letter-spacing: 0.5px;
}

.edit-input, .edit-textarea {
  width: 100%;
  padding: 8px 10px;
  background: #F8FAFC;
  border: 1px solid #E2E8F0;
  border-radius: 7px;
  font-size: 13px;
  font-family: inherit;
  color: #1E293B;
  outline: none;
  transition: all 0.15s;
}

.edit-input:focus, .edit-textarea:focus {
  border-color: #667eea;
  background: white;
  box-shadow: 0 0 0 3px rgba(102, 126, 234, 0.1);
}

.edit-textarea {
  resize: vertical;
  min-height: 80px;
}

.edit-footer {
  display: flex;
  gap: 8px;
  justify-content: flex-end;
  padding: 10px 16px;
  border-top: 1px solid #F1F5F9;
}

.btn-cancel, .btn-save {
  padding: 7px 14px;
  border: none;
  border-radius: 7px;
  font-size: 12px;
  font-weight: 500;
  cursor: pointer;
  transition: all 0.15s;
}

.btn-cancel {
  background: #F1F5F9;
  color: #64748B;
}

.btn-cancel:hover {
  background: #E2E8F0;
}

.btn-save {
  background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
  color: white;
}

.btn-save:hover {
  box-shadow: 0 2px 8px rgba(102, 126, 234, 0.3);
}

/* ============================================
   Transitions
   ============================================ */

.slide-right-enter-active,
.slide-right-leave-active,
.slide-left-enter-active,
.slide-left-leave-active {
  transition: all 0.25s ease;
}

.slide-right-enter-from {
  opacity: 0;
  transform: translateX(20px);
}

.slide-right-leave-to {
  opacity: 0;
  transform: translateX(-20px);
}

.slide-left-enter-from {
  opacity: 0;
  transform: translateX(-20px);
}

.slide-left-leave-to {
  opacity: 0;
  transform: translateX(20px);
}

.slide-up-enter-active, .slide-up-leave-active {
  transition: all 0.3s ease;
}

.slide-up-enter-from, .slide-up-leave-to {
  transform: translateY(100%);
  opacity: 0;
}
</style>
