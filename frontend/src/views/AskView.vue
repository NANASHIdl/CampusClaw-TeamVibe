<script setup lang="ts">
/**
 * 提问助手：会话列表 + 流式回答 + 出处核对。
 *
 * 流式用 fetch POST 读 body 解帧（EventSource 只能 GET）；delta 是增量，逐段追加。
 * 引用列表来自服务端 meta/done，不采信模型自报的出处（06 §6）。
 */

import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { ElMessage } from 'element-plus'
import { getActivePinia } from 'pinia'

import { ApiError } from '@/api/client'
import {
  createSession,
  listAgents,
  listSessions,
  readSession,
  type Agent,
  type ChatMessage,
  type Citation,
  type SessionSummary,
  type ToolCallEvent,
} from '@/api/assistant'
import { streamAsk } from '@/api/sse'
import { copy } from '@/constants/copy'
import { useDemoStore } from '@/stores/demo'

interface PendingMessage {
  content: string
  citations: Citation[]
  skillName: string | null
  truncated: boolean
  toolCalls: ToolCallEvent[]
}

const sessions = ref<SessionSummary[]>([])
const agents = ref<Agent[]>([])
const activeId = ref('')
const messages = ref<ChatMessage[]>([])
const pending = ref<PendingMessage | null>(null)
const input = ref('')
const streaming = ref(false)
const creating = ref(false)
const loading = ref(false)
const errorText = ref('')
const dialogVisible = ref(false)
const chosenAgent = ref('')
let selectionVersion = 0
let streamController: AbortController | null = null
let demoController: AbortController | null = null
const demo = getActivePinia() ? useDemoStore() : null

watch(
  () => demo?.running,
  (running) => {
    if (!running) demoController?.abort()
  },
)

const activeSession = computed(() => sessions.value.find((item) => item.id === activeId.value))
const compactLength = computed(() => input.value.replace(/\s/g, '').length)
const canSend = computed(
  () =>
    !streaming.value &&
    !loading.value &&
    !creating.value &&
    compactLength.value >= 2 &&
    compactLength.value <= 500 &&
    !!activeId.value,
)

function skillText(name: string | null): string {
  return name ? copy.ask.skillLabel.replace('{name}', name) : copy.ask.noSkill
}

function citationCountText(count: number): string {
  return copy.ask.citations.replace('{count}', String(count))
}

function citationLocation(index: number): string {
  return copy.ask.citationLocation.replace('{index}', String(index))
}

function toolStatusText(status: ToolCallEvent['status']): string {
  if (status === 'ok') return copy.ask.toolStatusOk
  if (status === 'rejected') return copy.ask.toolStatusRejected
  return copy.ask.toolStatusError
}

function toolStatusType(status: ToolCallEvent['status']): 'success' | 'warning' | 'danger' {
  if (status === 'ok') return 'success'
  if (status === 'rejected') return 'warning'
  return 'danger'
}

async function loadSessions(): Promise<void> {
  sessions.value = await listSessions()
}

async function selectSession(id: string): Promise<void> {
  if (streaming.value) return
  const version = ++selectionVersion
  activeId.value = id
  messages.value = []
  errorText.value = ''
  pending.value = null
  loading.value = true
  try {
    const detail = await readSession(id)
    if (version === selectionVersion) messages.value = detail.messages
  } catch (error) {
    if (version === selectionVersion) errorText.value = (error as ApiError).message
  } finally {
    if (version === selectionVersion) loading.value = false
  }
}

async function handleCreateSession(): Promise<void> {
  if (streaming.value || creating.value || !chosenAgent.value) return
  creating.value = true
  try {
    const created = await createSession(chosenAgent.value || undefined)
    dialogVisible.value = false
    await loadSessions()
    await selectSession(created.id)
  } catch (error) {
    ElMessage.error((error as ApiError).message)
  } finally {
    creating.value = false
  }
}

function finalizePending(id: string, truncated: boolean): void {
  if (!pending.value) return
  messages.value.push({
    id,
    role: 'assistant',
    content: pending.value.content,
    citations: pending.value.citations,
    skill_name: pending.value.skillName,
    prompt_version: null,
    truncated,
    created_at: new Date().toISOString(),
    tool_calls: pending.value.toolCalls,
  })
  pending.value = null
}

async function send(fromDemo = false): Promise<void> {
  if (!canSend.value) {
    if (compactLength.value < 2) errorText.value = copy.ask.tooShort
    else if (compactLength.value > 500) errorText.value = copy.ask.tooLong
    return
  }
  const question = input.value.trim()
  input.value = ''
  errorText.value = ''
  streaming.value = true
  const controller = new AbortController()
  streamController = controller
  if (fromDemo) demoController = controller
  const localUserId = `local-${Date.now()}`
  messages.value.push({
    id: localUserId,
    role: 'user',
    content: question,
    citations: [],
    skill_name: null,
    prompt_version: null,
    truncated: false,
    created_at: new Date().toISOString(),
  })
  pending.value = { content: '', citations: [], skillName: null, truncated: false, toolCalls: [] }
  let gotMeta = false
  let doneId = ''
  let demoSucceeded = false
  try {
    for await (const event of streamAsk(activeId.value, question, controller.signal)) {
      if (event.event === 'meta') {
        gotMeta = true
        const data = event.data as {
          citations?: Citation[]
          skill?: { name?: string } | null
          tool_calls?: ToolCallEvent[]
        }
        pending.value.citations = data.citations ?? []
        pending.value.skillName = data.skill?.name ?? null
        pending.value.toolCalls = data.tool_calls ?? []
      } else if (event.event === 'delta') {
        pending.value.content += String((event.data as { text?: string }).text ?? '')
      } else if (event.event === 'done') {
        const data = event.data as { message_id?: string; truncated?: boolean }
        doneId = String(data.message_id ?? '')
        demoSucceeded = Boolean(
          doneId &&
            pending.value.content.trim() &&
            pending.value.citations.some(
              (citation) => citation.material_id === demo?.demoMaterialId,
            ),
        )
        finalizePending(doneId, data.truncated === true)
        await loadSessions()
        break
      } else if (event.event === 'error') {
        const data = event.data as { message?: string }
        errorText.value = data.message ?? copy.ask.streamError
        if (pending.value.content) finalizePending(doneId || `partial-${Date.now()}`, true)
        else pending.value = null
        break
      }
    }
  } catch (error) {
    if (controller.signal.aborted) {
      pending.value = null
      return
    }
    errorText.value = (error as ApiError).message
    if (!gotMeta) {
      messages.value = messages.value.filter((item) => item.id !== localUserId)
      pending.value = null
    } else {
      finalizePending(`partial-${Date.now()}`, true)
    }
  } finally {
    streamController = null
    demoController = null
    streaming.value = false
    if (fromDemo && !controller.signal.aborted) {
      const message = demoSucceeded
        ? copy.demoTour.steps.studentAsk.done
        : errorText.value ||
          (doneId ? copy.demoTour.steps.studentAsk.noCitations : copy.ask.streamError)
      demo?.completeAction('student-ask', demoSucceeded, message)
    }
  }
}

onMounted(async () => {
  const targetSessionId = demo?.pendingAskSessionId ?? ''
  const targetQuestion = demo?.pendingAskQuestion ?? ''
  if (demo) {
    demo.pendingAskSessionId = ''
    demo.pendingAskQuestion = ''
  }

  loading.value = true
  try {
    agents.value = await listAgents()
    await loadSessions()
    if (targetSessionId && sessions.value.some((item) => item.id === targetSessionId)) {
      await selectSession(targetSessionId)
    } else if (sessions.value.length > 0) {
      await selectSession(sessions.value[0].id)
    }
  } catch (error) {
    errorText.value = (error as ApiError).message
  } finally {
    loading.value = false
  }

  if (targetQuestion && demo?.running) {
    if (activeId.value === targetSessionId && !errorText.value) {
      input.value = targetQuestion
      await send(true)
    } else {
      demo.completeAction(
        'student-ask',
        false,
        errorText.value || copy.demoTour.steps.studentAsk.sessionUnavailable,
      )
    }
  }
})
onBeforeUnmount(() => {
  selectionVersion++
  streamController?.abort()
})
</script>

<template>
  <main class="cc-page">
    <div class="cc-page__head">
      <div>
        <h1 class="cc-page__title">{{ copy.ask.title }}</h1>
        <p class="cc-page__description">{{ copy.ask.description }}</p>
      </div>
      <el-button type="primary" :disabled="streaming" @click="dialogVisible = true">
        {{ copy.ask.newSession }}
      </el-button>
    </div>

    <div class="cc-ask">
      <aside class="cc-ask__sessions">
        <p v-if="sessions.length === 0" class="cc-ask__empty">{{ copy.ask.emptySessions }}</p>
        <button
          v-for="item in sessions"
          :key="item.id"
          class="cc-ask__session"
          :class="{ 'is-active': item.id === activeId }"
          type="button"
          :disabled="streaming || creating"
          @click="selectSession(item.id)"
        >
          <span class="cc-ask__session-title">{{ item.title }}</span>
          <span v-if="item.closed_at" class="cc-ask__session-closed">{{ copy.ask.closed }}</span>
        </button>
      </aside>

      <section class="cc-ask__chat">
        <p v-if="!activeId" class="cc-ask__empty">{{ copy.ask.selectSession }}</p>
        <template v-else>
          <div v-loading="loading" class="cc-ask__messages">
            <p v-if="messages.length === 0 && !pending" class="cc-ask__empty">
              {{ copy.ask.emptyMessages }}
            </p>
            <article
              v-for="message in messages"
              :key="message.id"
              class="cc-ask__message"
              :class="`is-${message.role}`"
            >
              <p class="cc-ask__content">{{ message.content }}</p>
              <p v-if="message.truncated" class="cc-ask__truncated">{{ copy.ask.truncated }}</p>
              <div v-if="message.role === 'assistant'" class="cc-ask__meta">
                <el-tag size="small" type="info">{{ skillText(message.skill_name) }}</el-tag>
              </div>
              <div v-if="message.tool_calls && message.tool_calls.length > 0" class="cc-ask__tools">
                <span class="cc-ask__tools-label">{{ copy.ask.toolCalls }}</span>
                <el-tooltip
                  v-for="call in message.tool_calls"
                  :key="call.ref"
                  :content="call.text"
                  placement="top"
                >
                  <el-tag size="small" :type="toolStatusType(call.status)">
                    {{ call.ref }} · {{ toolStatusText(call.status) }}
                  </el-tag>
                </el-tooltip>
              </div>
              <el-collapse v-if="message.citations.length > 0" class="cc-ask__citations">
                <el-collapse-item :title="citationCountText(message.citations.length)">
                  <div v-for="cite in message.citations" :key="cite.n" class="cc-ask__citation">
                    <p class="cc-ask__citation-head">
                      [{{ cite.n }}] 《{{ cite.title }}》 {{ citationLocation(cite.chunk_index) }}
                    </p>
                    <p class="cc-ask__citation-snippet">{{ cite.snippet }}</p>
                  </div>
                </el-collapse-item>
              </el-collapse>
            </article>

            <article v-if="pending" class="cc-ask__message is-assistant">
              <p class="cc-ask__content">
                {{ pending.content || copy.ask.waiting }}<span class="cc-ask__cursor">▍</span>
              </p>
              <div class="cc-ask__meta">
                <el-tag size="small" type="info">{{ skillText(pending.skillName) }}</el-tag>
              </div>
              <div v-if="pending.toolCalls.length > 0" class="cc-ask__tools">
                <span class="cc-ask__tools-label">{{ copy.ask.toolCalls }}</span>
                <el-tooltip
                  v-for="call in pending.toolCalls"
                  :key="call.ref"
                  :content="call.text"
                  placement="top"
                >
                  <el-tag size="small" :type="toolStatusType(call.status)">
                    {{ call.ref }} · {{ toolStatusText(call.status) }}
                  </el-tag>
                </el-tooltip>
              </div>
              <el-collapse v-if="pending.citations.length > 0" class="cc-ask__citations">
                <el-collapse-item :title="citationCountText(pending.citations.length)">
                  <div v-for="cite in pending.citations" :key="cite.n" class="cc-ask__citation">
                    <p class="cc-ask__citation-head">
                      [{{ cite.n }}] 《{{ cite.title }}》 {{ citationLocation(cite.chunk_index) }}
                    </p>
                    <p class="cc-ask__citation-snippet">{{ cite.snippet }}</p>
                  </div>
                </el-collapse-item>
              </el-collapse>
            </article>
          </div>

          <el-alert v-if="errorText" :title="errorText" type="error" show-icon :closable="false" />

          <div class="cc-ask__composer">
            <el-input
              v-model="input"
              type="textarea"
              :rows="3"
              :placeholder="copy.ask.placeholder"
              :disabled="streaming || activeSession?.closed_at != null"
              @keydown.enter.exact.prevent="send()"
            />
            <div class="cc-ask__composer-bar">
              <span class="cc-ask__count">{{ compactLength }} / 500</span>
              <el-button type="primary" :loading="streaming" :disabled="!canSend" @click="send()">
                {{ streaming ? copy.ask.sending : copy.ask.send }}
              </el-button>
            </div>
          </div>
        </template>
      </section>
    </div>

    <el-dialog
      v-model="dialogVisible"
      :title="copy.ask.newSessionTitle"
      width="420px"
      :close-on-click-modal="!streaming"
    >
      <el-select v-model="chosenAgent" :placeholder="copy.ask.agentLabel" style="width: 100%">
        <el-option v-for="agent in agents" :key="agent.id" :label="agent.name" :value="agent.id" />
      </el-select>
      <p v-if="agents.length === 0" class="cc-ask__empty">{{ copy.ask.noAgent }}</p>
      <template #footer>
        <el-button
          type="primary"
          :disabled="streaming || creating || !chosenAgent"
          @click="handleCreateSession"
        >
          {{ copy.ask.create }}
        </el-button>
      </template>
    </el-dialog>
  </main>
</template>

<style scoped lang="scss">
.cc-ask {
  display: grid;
  grid-template-columns: 240px 1fr;
  gap: 16px;
  align-items: start;
}

.cc-ask__sessions {
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.cc-ask__session {
  display: flex;
  justify-content: space-between;
  gap: 8px;
  padding: 10px 12px;
  border: 1px solid var(--el-border-color-lighter);
  border-radius: 8px;
  background: var(--el-bg-color);
  cursor: pointer;
  text-align: left;

  &.is-active {
    border-color: var(--el-color-primary);
    background: var(--el-color-primary-light-9);
  }
}

.cc-ask__session-title {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.cc-ask__session-closed {
  flex-shrink: 0;
  font-size: 12px;
  color: var(--el-text-color-secondary);
}

.cc-ask__chat {
  display: flex;
  flex-direction: column;
  gap: 12px;
  min-height: 420px;
}

.cc-ask__messages {
  display: flex;
  flex-direction: column;
  gap: 12px;
  min-height: 240px;
}

.cc-ask__message {
  padding: 12px 14px;
  border-radius: 10px;
  background: var(--el-fill-color-light);

  &.is-user {
    background: var(--el-color-primary-light-9);
  }
}

.cc-ask__content {
  margin: 0;
  white-space: pre-wrap;
  word-break: break-word;
}

.cc-ask__cursor {
  animation: cc-blink 1s steps(1) infinite;
}

@keyframes cc-blink {
  50% {
    opacity: 0;
  }
}

.cc-ask__truncated {
  margin: 6px 0 0;
  font-size: 12px;
  color: var(--el-color-warning);
}

.cc-ask__meta {
  margin-top: 8px;
}

.cc-ask__tools {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 6px;
  margin-top: 8px;
}

.cc-ask__tools-label {
  font-size: 12px;
  color: var(--el-text-color-secondary);
}

.cc-ask__citations {
  margin-top: 8px;
}

.cc-ask__citation-head {
  margin: 0 0 4px;
  font-weight: 600;
}

.cc-ask__citation-snippet {
  margin: 0 0 10px;
  font-size: 13px;
  color: var(--el-text-color-secondary);
  white-space: pre-wrap;
}

.cc-ask__composer-bar {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-top: 8px;
}

.cc-ask__count {
  font-size: 12px;
  color: var(--el-text-color-secondary);
}

.cc-ask__empty {
  color: var(--el-text-color-secondary);
}
</style>
