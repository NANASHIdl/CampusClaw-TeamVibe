<script setup lang="ts">
/**
 * 技能管理（教师）：整份 source 文件提交，服务端解析中文键元数据。
 * 校验失败的可读提示直接来自后端 message，前端不复述规则。
 */

import { computed, onMounted, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'

import { ApiError } from '@/api/client'
import { createSkill, deleteSkill, listSkills, updateSkill, type Skill } from '@/api/assistant'
import { copy } from '@/constants/copy'
import { useAuthStore } from '@/stores/auth'

const auth = useAuthStore()
const isTeacher = computed(() => auth.user?.role === 'teacher')

const skills = ref<Skill[]>([])
const loading = ref(false)
const errorText = ref('')
const dialogVisible = ref(false)
const editingId = ref('')
const source = ref('')

const SOURCE_TEMPLATE = `名称：
适用条件：
资料：
工具：knowledge_search
启用：是

在这里写引导规程（不超过 2000 字）。
`

function openCreate(): void {
  editingId.value = ''
  source.value = SOURCE_TEMPLATE
  dialogVisible.value = true
}

function openEdit(skill: Skill): void {
  editingId.value = skill.id
  source.value = skill.source
  dialogVisible.value = true
}

async function save(): Promise<void> {
  try {
    if (editingId.value) {
      await updateSkill(editingId.value, source.value)
    } else {
      await createSkill(source.value)
    }
    dialogVisible.value = false
    ElMessage.success(copy.skills.saved)
    skills.value = await listSkills()
  } catch (error) {
    ElMessage.error((error as ApiError).message)
  }
}

async function remove(skill: Skill): Promise<void> {
  try {
    await ElMessageBox.confirm(copy.skills.deleteConfirm, copy.skills.delete, {
      type: 'warning',
    })
  } catch {
    return
  }
  try {
    await deleteSkill(skill.id)
    ElMessage.success(copy.skills.deleted)
    skills.value = await listSkills()
  } catch (error) {
    ElMessage.error((error as ApiError).message)
  }
}

onMounted(async () => {
  if (!isTeacher.value) return
  loading.value = true
  try {
    skills.value = await listSkills()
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
        <h1 class="cc-page__title">{{ copy.skills.title }}</h1>
        <p class="cc-page__description">{{ copy.skills.description }}</p>
      </div>
      <el-button v-if="isTeacher" type="primary" @click="openCreate">
        {{ copy.skills.create }}
      </el-button>
    </div>

    <el-alert v-if="errorText" :title="errorText" type="error" show-icon :closable="false" />
    <el-empty v-if="!isTeacher" :description="copy.skills.studentOnly" />

    <el-table v-else v-loading="loading" :data="skills" style="width: 100%">
      <el-table-column :label="copy.skills.columnName" min-width="160">
        <template #default="{ row }">
          {{ row.name }}
          <el-tag v-if="row.seed_key" size="small" type="warning">{{ copy.skills.preset }}</el-tag>
        </template>
      </el-table-column>
      <el-table-column prop="trigger" :label="copy.skills.columnTrigger" min-width="200" />
      <el-table-column prop="subject" :label="copy.skills.columnSubject" width="90" />
      <el-table-column :label="copy.skills.columnTools" min-width="160">
        <template #default="{ row }">{{ row.tools.join('、') }}</template>
      </el-table-column>
      <el-table-column :label="copy.skills.columnStatus" width="100">
        <template #default="{ row }">
          <el-tag :type="row.enabled ? 'success' : 'info'" size="small">
            {{ row.enabled ? copy.skills.enabledYes : copy.skills.enabledNo }}
          </el-tag>
        </template>
      </el-table-column>
      <el-table-column :label="copy.skills.columnActions" width="140">
        <template #default="{ row }">
          <el-button link type="primary" @click="openEdit(row)">{{ copy.skills.edit }}</el-button>
          <el-button link type="danger" @click="remove(row)">{{ copy.skills.delete }}</el-button>
        </template>
      </el-table-column>
      <template #empty>{{ copy.skills.empty }}</template>
    </el-table>

    <el-dialog
      v-model="dialogVisible"
      :title="editingId ? copy.skills.edit : copy.skills.create"
      width="640px"
    >
      <p class="cc-skills__hint">{{ copy.skills.sourceHint }}</p>
      <el-input
        v-model="source"
        type="textarea"
        :rows="14"
        :placeholder="copy.skills.source"
        class="cc-skills__source"
      />
      <template #footer>
        <el-button type="primary" @click="save">{{ copy.skills.save }}</el-button>
      </template>
    </el-dialog>
  </main>
</template>

<style scoped lang="scss">
.cc-skills__hint {
  margin: 0 0 8px;
  font-size: 13px;
  color: var(--el-text-color-secondary);
}

.cc-skills__source :deep(textarea) {
  font-family: ui-monospace, SFMono-Regular, Consolas, monospace;
}
</style>
