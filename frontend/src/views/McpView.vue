<script setup lang="ts">
/**
 * MCP 工具管理（教师）：登记/连接/断开 + 工具清单 + 只增不改的调用记录。
 * 令牌只进不出：编辑时留空表示清除，列表只回 has_auth（MC-01）。
 */

import { computed, onMounted, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'

import { ApiError } from '@/api/client'
import {
  connectMcpServer,
  createMcpServer,
  deleteMcpServer,
  disconnectMcpServer,
  listMcpServers,
  listMcpToolCalls,
  listMcpTools,
  updateMcpServer,
  type McpServer,
  type McpTool,
  type McpToolCall,
} from '@/api/mcp'
import { copy } from '@/constants/copy'
import { useAuthStore } from '@/stores/auth'

const auth = useAuthStore()
const isTeacher = computed(() => auth.user?.role === 'teacher')

const servers = ref<McpServer[]>([])
const calls = ref<McpToolCall[]>([])
const loading = ref(false)
const errorText = ref('')
const dialogVisible = ref(false)
const editingId = ref('')
const form = ref({ name: '', base_url: '', credential_ref: '' })
const clearCredential = ref(false)
const busyId = ref('')
const toolsVisible = ref(false)
const toolsLoading = ref(false)
const tools = ref<McpTool[]>([])
const toolsServerName = ref('')

function statusText(status: McpToolCall['status']): string {
  if (status === 'ok') return copy.mcp.statusOk
  if (status === 'rejected') return copy.mcp.statusRejected
  return copy.mcp.statusError
}

function statusType(status: McpToolCall['status']): 'success' | 'warning' | 'danger' {
  if (status === 'ok') return 'success'
  if (status === 'rejected') return 'warning'
  return 'danger'
}

async function reload(): Promise<void> {
  servers.value = await listMcpServers()
  calls.value = await listMcpToolCalls()
}

function openCreate(): void {
  editingId.value = ''
  form.value = { name: '', base_url: '', credential_ref: '' }
  clearCredential.value = false
  dialogVisible.value = true
}

function openEdit(server: McpServer): void {
  editingId.value = server.id
  form.value = { name: server.name, base_url: server.base_url, credential_ref: '' }
  clearCredential.value = false
  dialogVisible.value = true
}

async function save(): Promise<void> {
  try {
    if (editingId.value) {
      await updateMcpServer(editingId.value, {
        ...form.value,
        credential_ref: clearCredential.value ? '' : form.value.credential_ref.trim() || undefined,
      })
    } else {
      await createMcpServer(form.value)
    }
    dialogVisible.value = false
    ElMessage.success(copy.mcp.saved)
    await reload()
  } catch (error) {
    ElMessage.error((error as ApiError).message)
  }
}

async function remove(server: McpServer): Promise<void> {
  try {
    await ElMessageBox.confirm(copy.mcp.deleteConfirm, copy.mcp.delete, { type: 'warning' })
  } catch {
    return
  }
  try {
    await deleteMcpServer(server.id)
    ElMessage.success(copy.mcp.deleted)
    await reload()
  } catch (error) {
    ElMessage.error((error as ApiError).message)
  }
}

async function connect(server: McpServer): Promise<void> {
  busyId.value = server.id
  try {
    await connectMcpServer(server.id)
    ElMessage.success(copy.mcp.connected)
    await reload()
  } catch (error) {
    ElMessage.error((error as ApiError).message)
    await reload()
  } finally {
    busyId.value = ''
  }
}

async function disconnect(server: McpServer): Promise<void> {
  busyId.value = server.id
  try {
    await disconnectMcpServer(server.id)
    ElMessage.success(copy.mcp.disconnected)
    await reload()
  } catch (error) {
    ElMessage.error((error as ApiError).message)
  } finally {
    busyId.value = ''
  }
}

async function showTools(server: McpServer): Promise<void> {
  toolsServerName.value = server.name
  toolsVisible.value = true
  toolsLoading.value = true
  try {
    tools.value = await listMcpTools(server.id)
  } catch (error) {
    ElMessage.error((error as ApiError).message)
    tools.value = []
  } finally {
    toolsLoading.value = false
  }
}

onMounted(async () => {
  if (!isTeacher.value) return
  loading.value = true
  try {
    await reload()
  } catch (error) {
    errorText.value = (error as ApiError).message
  } finally {
    loading.value = false
  }
})
</script>

<template>
  <main class="cc-page">
    <div class="cc-page__head">
      <div>
        <h1 class="cc-page__title">{{ copy.mcp.title }}</h1>
        <p class="cc-page__description">{{ copy.mcp.description }}</p>
      </div>
      <el-button v-if="isTeacher" type="primary" @click="openCreate">
        {{ copy.mcp.create }}
      </el-button>
    </div>

    <el-alert v-if="errorText" :title="errorText" type="error" show-icon :closable="false" />
    <el-empty v-if="!isTeacher" :description="copy.mcp.studentOnly" />

    <template v-else>
      <el-table v-loading="loading" :data="servers" style="width: 100%">
        <el-table-column prop="name" :label="copy.mcp.columnName" min-width="140" />
        <el-table-column prop="base_url" :label="copy.mcp.columnBaseUrl" min-width="200" />
        <el-table-column :label="copy.mcp.columnStatus" width="100">
          <template #default="{ row }">
            <el-tag :type="row.connected ? 'success' : 'info'" size="small">
              {{ row.connected ? copy.mcp.connectedYes : copy.mcp.connectedNo }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column :label="copy.mcp.columnAuth" width="90">
          <template #default="{ row }">
            {{ row.has_auth ? copy.mcp.hasAuthYes : copy.mcp.hasAuthNo }}
          </template>
        </el-table-column>
        <el-table-column prop="tool_count" :label="copy.mcp.columnTools" width="80" />
        <el-table-column :label="copy.mcp.columnError" min-width="160">
          <template #default="{ row }">{{ row.last_error ?? '—' }}</template>
        </el-table-column>
        <el-table-column :label="copy.mcp.columnActions" width="280">
          <template #default="{ row }">
            <el-button
              v-if="!row.connected"
              link
              type="primary"
              :loading="busyId === row.id"
              @click="connect(row)"
            >
              {{ copy.mcp.connect }}
            </el-button>
            <el-button
              v-else
              link
              type="warning"
              :loading="busyId === row.id"
              @click="disconnect(row)"
            >
              {{ copy.mcp.disconnect }}
            </el-button>
            <el-button link type="primary" @click="showTools(row)">
              {{ copy.mcp.tools }}
            </el-button>
            <el-button link type="primary" @click="openEdit(row)">{{ copy.mcp.edit }}</el-button>
            <el-button link type="danger" @click="remove(row)">{{ copy.mcp.delete }}</el-button>
          </template>
        </el-table-column>
        <template #empty>{{ copy.mcp.empty }}</template>
      </el-table>

      <section class="cc-mcp__audit">
        <h2 class="cc-mcp__audit-title">{{ copy.mcp.auditTitle }}</h2>
        <el-table :data="calls" style="width: 100%">
          <el-table-column prop="tool_ref" :label="copy.mcp.columnRef" min-width="180" />
          <el-table-column :label="copy.mcp.columnResult" width="90">
            <template #default="{ row }">
              <el-tag :type="statusType(row.status)" size="small">
                {{ statusText(row.status) }}
              </el-tag>
            </template>
          </el-table-column>
          <el-table-column prop="detail" :label="copy.mcp.columnDetail" min-width="220" />
          <el-table-column prop="round" :label="copy.mcp.columnRound" width="70" />
          <el-table-column prop="created_at" :label="copy.mcp.columnTime" min-width="180" />
          <template #empty>{{ copy.mcp.auditEmpty }}</template>
        </el-table>
      </section>
    </template>

    <el-dialog
      v-model="dialogVisible"
      :title="editingId ? copy.mcp.edit : copy.mcp.create"
      width="520px"
    >
      <el-form label-width="90px">
        <el-form-item :label="copy.mcp.name">
          <el-input v-model="form.name" :placeholder="copy.mcp.namePlaceholder" maxlength="64" />
        </el-form-item>
        <el-form-item :label="copy.mcp.baseUrl">
          <el-input
            v-model="form.base_url"
            :placeholder="copy.mcp.baseUrlPlaceholder"
            maxlength="200"
          />
        </el-form-item>
        <el-form-item :label="copy.mcp.credentialRef">
          <el-input
            v-model="form.credential_ref"
            :placeholder="copy.mcp.credentialRefPlaceholder"
            :disabled="clearCredential"
            maxlength="200"
          />
          <p class="cc-mcp__hint">{{ copy.mcp.authTokenHint }}</p>
          <el-button v-if="editingId" link @click="clearCredential = !clearCredential">
            {{ clearCredential ? copy.mcp.keepCredential : copy.mcp.clearCredential }}
          </el-button>
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button type="primary" @click="save">{{ copy.mcp.save }}</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="toolsVisible" :title="toolsServerName" width="640px">
      <el-empty v-if="!toolsLoading && tools.length === 0" :description="copy.mcp.toolsEmpty" />
      <div v-loading="toolsLoading" class="cc-mcp__tools">
        <article v-for="tool in tools" :key="tool.name" class="cc-mcp__tool">
          <p class="cc-mcp__tool-name">{{ tool.name }}</p>
          <p class="cc-mcp__tool-desc">{{ tool.description }}</p>
          <p class="cc-mcp__tool-schema-label">{{ copy.mcp.schemaLabel }}</p>
          <pre class="cc-mcp__tool-schema">{{ JSON.stringify(tool.input_schema, null, 2) }}</pre>
        </article>
      </div>
    </el-dialog>
  </main>
</template>

<style scoped lang="scss">
.cc-mcp__audit {
  margin-top: 24px;
}

.cc-mcp__audit-title {
  margin: 0 0 12px;
  font-size: 16px;
}

.cc-mcp__hint {
  margin: 4px 0 0;
  font-size: 12px;
  color: var(--el-text-color-secondary);
}

.cc-mcp__tool {
  padding: 10px 0;
  border-bottom: 1px solid var(--el-border-color-lighter);
}

.cc-mcp__tool-name {
  margin: 0 0 4px;
  font-weight: 600;
}

.cc-mcp__tool-desc {
  margin: 0 0 8px;
  color: var(--el-text-color-secondary);
}

.cc-mcp__tool-schema-label {
  margin: 0 0 4px;
  font-size: 12px;
  color: var(--el-text-color-secondary);
}

.cc-mcp__tool-schema {
  margin: 0;
  padding: 8px;
  border-radius: 6px;
  background: var(--el-fill-color-light);
  font-size: 12px;
  overflow: auto;
}
</style>
