<script setup lang="ts">
/**
 * 智能体管理（教师）。绑定是关系不是快照：保存后下一次提问即按新关系作答。
 * 学生进入本页只看到提示——写权限由服务端强制，前端隐藏不是授权手段（03 §2）。
 */

import { computed, onMounted, ref } from 'vue'
import { ElMessage } from 'element-plus'

import { ApiError } from '@/api/client'
import {
  createAgent,
  listAgents,
  listSkills,
  updateAgent,
  type Agent,
  type AgentInput,
  type Skill,
} from '@/api/assistant'
import { listMaterials, type Material } from '@/api/materials'
import { copy } from '@/constants/copy'
import { useAuthStore } from '@/stores/auth'

const auth = useAuthStore()
const isTeacher = computed(() => auth.user?.role === 'teacher')

const agents = ref<Agent[]>([])
const skills = ref<Skill[]>([])
const materials = ref<Material[]>([])
const loading = ref(false)
const errorText = ref('')
const dialogVisible = ref(false)
const editingId = ref('')
const form = ref<AgentInput>({
  name: '',
  prompt: '',
  enabled: true,
  skill_ids: [],
  material_ids: [],
})

function openCreate(): void {
  editingId.value = ''
  form.value = { name: '', prompt: '', enabled: true, skill_ids: [], material_ids: [] }
  dialogVisible.value = true
}

function openEdit(agent: Agent): void {
  editingId.value = agent.id
  form.value = {
    name: agent.name,
    prompt: agent.prompt,
    enabled: agent.enabled,
    skill_ids: [...agent.skill_ids],
    material_ids: [...agent.material_ids],
  }
  dialogVisible.value = true
}

async function save(): Promise<void> {
  try {
    if (editingId.value) {
      await updateAgent(editingId.value, form.value)
    } else {
      await createAgent(form.value)
    }
    dialogVisible.value = false
    ElMessage.success(copy.agents.saved)
    agents.value = await listAgents()
  } catch (error) {
    ElMessage.error((error as ApiError).message)
  }
}

// 后端单页上限 50（02 §8 越界即 1004），绑定选择需要全量资料，只能逐页取齐
async function loadAllMaterials(): Promise<Material[]> {
  const items: Material[] = []
  let page = 1
  let total = Number.POSITIVE_INFINITY
  while (items.length < total) {
    const result = await listMaterials({ page, page_size: 50 })
    total = result.total
    if (result.items.length === 0) break
    items.push(...result.items)
    page += 1
  }
  return items
}

onMounted(async () => {
  if (!isTeacher.value) return
  loading.value = true
  try {
    const [agentList, skillList, materialList] = await Promise.all([
      listAgents(),
      listSkills(),
      loadAllMaterials(),
    ])
    agents.value = agentList
    skills.value = skillList
    materials.value = materialList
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
        <h1 class="cc-page__title">{{ copy.agents.title }}</h1>
        <p class="cc-page__description">{{ copy.agents.description }}</p>
      </div>
      <el-button v-if="isTeacher" type="primary" @click="openCreate">
        {{ copy.agents.create }}
      </el-button>
    </div>

    <el-alert v-if="errorText" :title="errorText" type="error" show-icon :closable="false" />
    <el-empty v-if="!isTeacher" :description="copy.agents.studentOnly" />

    <el-table v-else v-loading="loading" :data="agents" style="width: 100%">
      <el-table-column prop="name" :label="copy.agents.columnName" min-width="160" />
      <el-table-column :label="copy.agents.columnStatus" width="100">
        <template #default="{ row }">
          <el-tag :type="row.enabled ? 'success' : 'info'" size="small">
            {{ row.enabled ? copy.agents.enabledYes : copy.agents.enabledNo }}
          </el-tag>
        </template>
      </el-table-column>
      <el-table-column :label="copy.agents.columnSkills" width="90">
        <template #default="{ row }">{{ row.skill_ids.length }}</template>
      </el-table-column>
      <el-table-column :label="copy.agents.columnMaterials" width="90">
        <template #default="{ row }">{{ row.material_ids.length }}</template>
      </el-table-column>
      <el-table-column :label="copy.agents.columnActions" width="100">
        <template #default="{ row }">
          <el-button link type="primary" @click="openEdit(row)">{{ copy.agents.edit }}</el-button>
        </template>
      </el-table-column>
      <template #empty>{{ copy.agents.empty }}</template>
    </el-table>

    <el-dialog
      v-model="dialogVisible"
      :title="editingId ? copy.agents.edit : copy.agents.create"
      width="560px"
    >
      <el-form label-width="90px">
        <el-form-item :label="copy.agents.name">
          <el-input v-model="form.name" :placeholder="copy.agents.namePlaceholder" maxlength="64" />
        </el-form-item>
        <el-form-item :label="copy.agents.prompt">
          <el-input
            v-model="form.prompt"
            type="textarea"
            :rows="4"
            :placeholder="copy.agents.promptPlaceholder"
            maxlength="2000"
          />
        </el-form-item>
        <el-form-item :label="copy.agents.enabled">
          <el-switch v-model="form.enabled" />
        </el-form-item>
        <el-form-item :label="copy.agents.skills">
          <el-select
            v-model="form.skill_ids"
            multiple
            style="width: 100%"
            :placeholder="copy.agents.skillsPlaceholder"
          >
            <el-option
              v-for="skill in skills"
              :key="skill.id"
              :label="skill.name"
              :value="skill.id"
            />
          </el-select>
        </el-form-item>
        <el-form-item :label="copy.agents.materials">
          <el-select
            v-model="form.material_ids"
            multiple
            style="width: 100%"
            :placeholder="copy.agents.materialsPlaceholder"
          >
            <el-option
              v-for="material in materials"
              :key="material.id"
              :label="material.title"
              :value="material.id"
            />
          </el-select>
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button type="primary" @click="save">{{ copy.agents.save }}</el-button>
      </template>
    </el-dialog>
  </main>
</template>
