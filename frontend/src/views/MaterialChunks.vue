<script setup lang="ts">
import { onScopeDispose, ref, watch } from 'vue'
import { getMaterial, type Chunk } from '@/api/materials'
import { copy } from '@/constants/copy'

const props = defineProps<{ materialId: string; chunkCount: number; initialChunks: Chunk[] }>()
const pageSize = 200
const page = ref(1)
const chunks = ref(props.initialChunks)
const state = ref<'ready' | 'loading' | 'error'>('ready')
const errorMessage = ref('')
let requestedPage = 1
let operation = 0

async function loadPage(next: number): Promise<void> {
  if (!Number.isInteger(next) || next < 1 || next > Math.ceil(props.chunkCount / pageSize)) return
  const current = ++operation
  const id = props.materialId
  requestedPage = next
  state.value = 'loading'
  errorMessage.value = ''
  try {
    const detail = await getMaterial(id, next)
    if (current !== operation) return
    if (detail.id !== props.materialId) throw new Error(copy.error.notFound)
    chunks.value = detail.chunks
    page.value = next
    state.value = 'ready'
  } catch (cause) {
    if (current !== operation) return
    chunks.value = []
    errorMessage.value = (cause as Error).message || copy.error.unknown
    state.value = 'error'
  }
}

watch(
  () => [props.materialId, props.initialChunks] as const,
  () => {
    operation++
    page.value = requestedPage = 1
    chunks.value = props.initialChunks
    errorMessage.value = ''
    state.value = 'ready'
  },
)
onScopeDispose(() => operation++)
</script>

<template>
  <section :aria-label="copy.chunkPages.label">
    <el-skeleton v-if="state === 'loading'" :rows="3" animated />
    <el-empty v-else-if="state === 'error'" :description="errorMessage">
      <el-button type="primary" @click="loadPage(requestedPage)">
        <span>{{ copy.viewState.errorRetry }}</span>
      </el-button>
    </el-empty>
    <el-empty v-else-if="chunks.length === 0" :description="copy.chunkPages.empty" />
    <ol v-else class="cc-chunks">
      <li v-for="chunk in chunks" :key="chunk.chunk_index" class="cc-chunk">
        <div class="cc-chunk__head">
          <span class="cc-chunk__index">#{{ chunk.chunk_index }}</span>
          <span class="cc-hint">{{
            copy.materials.chunkRange
              .replace('{start}', String(chunk.char_start))
              .replace('{end}', String(chunk.char_end))
          }}</span>
        </div>
        <p class="cc-chunk__body">{{ chunk.content }}</p>
      </li>
    </ol>
    <el-pagination
      v-if="chunkCount > pageSize"
      :aria-label="copy.chunkPages.label"
      :current-page="page"
      :page-size="pageSize"
      :total="chunkCount"
      :disabled="state === 'loading'"
      layout="prev, pager, next"
      @current-change="loadPage"
    />
  </section>
</template>
