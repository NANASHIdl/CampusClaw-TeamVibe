import { defineStore } from 'pinia'
import { computed, ref } from 'vue'
import { isNavigationFailure, NavigationFailureType } from 'vue-router'

import { createAgent, createSession, createSkill, listAgents, listSkills } from '@/api/assistant'
import { getHealth } from '@/api/health'
import { listMcpServers, listMcpTools } from '@/api/mcp'
import { getMaterial, listMaterials, uploadMaterials } from '@/api/materials'
import * as presentation from '@/api/presentation'
import { createQuiz, submitQuiz } from '@/api/quiz'
import { copy } from '@/constants/copy'
import { router } from '@/router'
import { useAuthStore } from '@/stores/auth'

export type DemoRole = 'teacher' | 'student' | 'system'

export interface DemoStepMeta {
  id: string
  role: DemoRole
  title: string
  description: string
  status: string
}

const DEMO_SKILL_NAME = 'CampusClaw 演示引导'
const DEMO_SKILL_BODY =
  '回答时先概括讲义要点，再说明班级隔离与出处回溯如何配合。只依据绑定的本班资料，避免扩展为讲义之外的结论。'
const DEMO_AGENT_NAME = 'CampusClaw 演示助教'
const DEMO_AGENT_PROMPT = '使用绑定的 CampusClaw 演示讲义回答问题，优先引用本班资料并解释出处。'
const DEMO_SEARCH_QUERY = '班级隔离'
const DEMO_ASK_QUESTION = '本班资料如何保证跨班隔离与出处回溯？'
const ACTION_TIMEOUT_MS = 45000

function demoSkillSource(name: string): string {
  return `名称：${name}
适用条件：班级隔离,出处回溯
工具：knowledge_search
启用：是

${DEMO_SKILL_BODY}
`
}

const steps = copy.demoTour.steps
const DEMO_STEPS: DemoStepMeta[] = [
  { id: 'teacher-login', role: 'teacher', ...steps.teacherLogin },
  { id: 'teacher-upload', role: 'teacher', ...steps.teacherUpload },
  { id: 'teacher-detail', role: 'teacher', ...steps.teacherDetail },
  { id: 'teacher-agents', role: 'teacher', ...steps.teacherAgents },
  { id: 'teacher-skills', role: 'teacher', ...steps.teacherSkills },
  { id: 'teacher-tools', role: 'teacher', ...steps.teacherTools },
  { id: 'student-login', role: 'student', ...steps.studentLogin },
  { id: 'student-quiz', role: 'student', ...steps.studentQuiz },
  { id: 'student-search', role: 'student', ...steps.studentSearch },
  { id: 'student-ask', role: 'student', ...steps.studentAsk },
  { id: 'system-health', role: 'system', ...steps.systemHealth },
]

export const useDemoStore = defineStore('demo', () => {
  const active = ref(false)
  const running = ref(false)
  const finished = ref(false)
  const currentIndex = ref(0)
  const statusText = ref('')
  const warningText = ref('')
  const canAdvance = ref(false)
  const actionViewKey = ref(0)

  const demoMaterialId = ref('')
  const demoQuizId = ref('')
  const pendingSearchQuery = ref('')
  const pendingAskSessionId = ref('')
  const pendingAskQuestion = ref('')

  let runToken = 0
  let releaseStep: (() => void) | undefined
  let finishAction: ((error?: Error) => void) | undefined
  let runInProgress = false

  const currentStep = computed(() => DEMO_STEPS[currentIndex.value] ?? DEMO_STEPS[0])
  const totalSteps = DEMO_STEPS.length

  function enterStep(index = currentIndex.value + 1): void {
    currentIndex.value = index
    statusText.value = currentStep.value.status
    warningText.value = ''
  }

  function completeAction(stepId: string, succeeded: boolean, message: string): void {
    if (!running.value || currentStep.value.id !== stepId || !finishAction) return
    if (succeeded) statusText.value = message
    finishAction(succeeded ? undefined : new Error(message))
  }

  async function showAction(route: Parameters<typeof router.push>[0]): Promise<void> {
    let resolveAction!: () => void
    let actionError: Error | undefined
    const completed = new Promise<void>((resolve) => {
      resolveAction = resolve
    })
    finishAction = (error) => {
      actionError = error
      finishAction = undefined
      resolveAction()
    }
    const timer = setTimeout(
      () => finishAction?.(new Error(copy.demoTour.actionTimeout)),
      ACTION_TIMEOUT_MS,
    )
    try {
      const failure = await router.push(route)
      if (isNavigationFailure(failure, NavigationFailureType.duplicated)) {
        // 目标页已打开时，让页面重新挂载以消费刚设置的演示操作。
        actionViewKey.value++
      } else if (failure) {
        throw new Error(copy.demoTour.navigationFailed)
      }
      await completed
      if (actionError) throw actionError
    } finally {
      clearTimeout(timer)
      finishAction = undefined
    }
  }

  async function waitForNext(token: number): Promise<boolean> {
    if (token !== runToken) return false
    await new Promise<void>((resolve) => {
      releaseStep = resolve
      canAdvance.value = true
    })
    return token === runToken
  }

  function nextStep(): void {
    const advance = releaseStep
    releaseStep = undefined
    canAdvance.value = false
    advance?.()
  }

  function stop(): void {
    runToken++
    finishAction?.()
    active.value = false
    running.value = false
    finished.value = false
    statusText.value = ''
    warningText.value = ''
    demoMaterialId.value = ''
    demoQuizId.value = ''
    pendingSearchQuery.value = ''
    pendingAskSessionId.value = ''
    pendingAskQuestion.value = ''
    nextStep()
  }

  async function exit(): Promise<void> {
    stop()
    useAuthStore().leavePresentation()
    await router.replace({ name: 'login' })
  }

  async function ensureDemoMaterial(token: number): Promise<string> {
    let page = 1
    let materialId: string | undefined
    for (;;) {
      const listing = await listMaterials({ page, page_size: 50 })
      if (token !== runToken) return ''
      const material = listing.items.find(
        (item) =>
          item.original_filename === presentation.PRESENTATION_GUIDE_FILENAME &&
          item.title === presentation.PRESENTATION_GUIDE_TITLE &&
          item.status !== 'failed',
      )
      if (material?.status === 'ready') {
        statusText.value = copy.demoTour.steps.teacherUpload.reused
        return material.id
      }
      if (material) {
        materialId = material.id
        break
      }
      if (!listing.items.length || page * listing.page_size >= listing.total) break
      page++
    }
    if (!materialId) {
      const file = new File(
        [presentation.PRESENTATION_GUIDE_CONTENT],
        presentation.PRESENTATION_GUIDE_FILENAME,
        { type: 'text/markdown' },
      )
      const uploaded = await uploadMaterials([file])
      materialId = uploaded.items[0]?.id
    }
    if (!materialId) throw new Error(copy.demoTour.steps.teacherUpload.failed)
    const deadline = Date.now() + 30000
    while (token === runToken && Date.now() < deadline) {
      const detail = await getMaterial(materialId)
      if (token !== runToken) return ''
      if (detail.status === 'ready') {
        statusText.value = copy.demoTour.steps.teacherUpload.ready.replace(
          '{count}',
          String(detail.chunk_count),
        )
        return materialId
      }
      if (detail.status === 'failed')
        throw new Error(detail.failure_reason || copy.demoTour.steps.teacherUpload.failed)
      await new Promise((resolve) => setTimeout(resolve, 500))
    }
    if (token !== runToken) return ''
    throw new Error(copy.demoTour.steps.teacherUpload.failed)
  }

  async function ensureDemoSkill(token: number): Promise<string> {
    const skills = await listSkills()
    if (token !== runToken) return ''
    const reusable = skills.find(
      (skill) => skill.enabled && skill.source.trim() === demoSkillSource(skill.name).trim(),
    )
    if (reusable) return reusable.id

    const baseName = DEMO_SKILL_NAME
    const existingNames = new Set(skills.map((skill) => skill.name))
    let name = baseName
    for (let suffix = 2; existingNames.has(name); suffix++) {
      name = `${baseName} ${suffix}`
    }
    const created = await createSkill(demoSkillSource(name))
    return created.id
  }

  async function ensureDemoAgent(
    materialId: string,
    skillId: string,
    token: number,
  ): Promise<string> {
    const agents = await listAgents()
    if (token !== runToken) return ''
    const reusable = agents.find(
      (agent) =>
        agent.prompt === DEMO_AGENT_PROMPT &&
        agent.enabled &&
        agent.material_ids.length === 1 &&
        agent.material_ids[0] === materialId &&
        agent.skill_ids.length === 1 &&
        agent.skill_ids[0] === skillId,
    )
    if (reusable) return reusable.id

    const existingNames = new Set(agents.map((agent) => agent.name))
    let name = DEMO_AGENT_NAME
    for (let suffix = 2; existingNames.has(name); suffix++) {
      name = `${DEMO_AGENT_NAME} ${suffix}`
    }
    const created = await createAgent({
      name,
      prompt: DEMO_AGENT_PROMPT,
      enabled: true,
      skill_ids: [skillId],
      material_ids: [materialId],
    })
    return created.id
  }

  async function completeDemoQuiz(materialId: string, token: number): Promise<string> {
    const attempt = await createQuiz(materialId, { choice: 1, blank: 0, short: 1 })
    if (token !== runToken) return ''
    if (attempt.questions.length === 0) throw new Error(copy.demoTour.steps.studentQuiz.noQuestions)
    const answers = attempt.questions.map((question) =>
      question.kind === 'choice'
        ? (question.options[0] ?? '')
        : '本班资料按班级隔离，回答会附上资料出处。',
    )
    const submitted = await submitQuiz(attempt.id, answers)
    if (token !== runToken) return ''
    if (!submitted.result?.marks.length) throw new Error(copy.demoTour.steps.studentQuiz.noResult)
    return submitted.id
  }

  async function inspectMcpTools(token: number): Promise<void> {
    const servers = await listMcpServers()
    if (token !== runToken) return
    const connected = servers.find((server) => server.connected)
    if (!connected) {
      warningText.value = copy.demoTour.steps.teacherTools.noConnectedMcp
      return
    }
    const tools = await listMcpTools(connected.id)
    if (token !== runToken) return
    statusText.value = copy.demoTour.steps.teacherTools.mcpReady.replace(
      '{count}',
      String(tools.length),
    )
  }

  async function start(): Promise<void> {
    if (active.value || runInProgress) return
    runInProgress = true
    const token = ++runToken
    const auth = useAuthStore()

    active.value = true
    running.value = true
    finished.value = false

    try {
      enterStep(0)
      auth.showPresentationRole('teacher')
      await router.replace({ name: 'materials' })
      if (token !== runToken) return
      statusText.value = steps.teacherLogin.done
      if (!(await waitForNext(token))) return

      enterStep()
      const materialId = await ensureDemoMaterial(token)
      if (token !== runToken) return
      demoMaterialId.value = materialId
      if (!(await waitForNext(token))) return

      enterStep()
      await router.push({ name: 'material-detail', params: { id: materialId } })
      if (token !== runToken) return
      statusText.value = steps.teacherDetail.done
      if (!(await waitForNext(token))) return

      enterStep()
      const skillId = await ensureDemoSkill(token)
      if (token !== runToken) return
      const targetAgentId = await ensureDemoAgent(materialId, skillId, token)
      if (token !== runToken) return
      statusText.value = copy.demoTour.steps.teacherAgents.configured
      await router.push({ name: 'agents' })
      if (!(await waitForNext(token))) return

      enterStep()
      const configuredSkills = await listSkills()
      if (token !== runToken) return
      if (!configuredSkills.some((skill) => skill.enabled && skill.id === skillId)) {
        throw new Error(steps.teacherSkills.skillMissing)
      }
      await router.push({ name: 'skills' })
      if (token !== runToken) return
      statusText.value = steps.teacherSkills.done
      if (!(await waitForNext(token))) return

      enterStep()
      try {
        await inspectMcpTools(token)
      } catch (error) {
        if (token !== runToken) return
        warningText.value = error instanceof Error ? error.message : copy.error.unknown
      }
      if (token !== runToken) return
      await router.push({ name: 'mcp' })
      if (!(await waitForNext(token))) return

      enterStep()
      auth.showPresentationRole('student')
      await router.replace({ name: 'materials' })
      if (token !== runToken) return
      statusText.value = steps.studentLogin.done
      if (!(await waitForNext(token))) return

      enterStep()
      const quizId = await completeDemoQuiz(materialId, token)
      if (token !== runToken) return
      demoQuizId.value = quizId
      await showAction({
        name: 'material-detail',
        params: { id: materialId },
        query: { quiz: demoQuizId.value },
      })
      if (!(await waitForNext(token))) return

      enterStep()
      pendingSearchQuery.value = DEMO_SEARCH_QUERY
      await showAction({ name: 'search' })
      if (!(await waitForNext(token))) return

      enterStep()
      const agents = await listAgents()
      if (token !== runToken) return
      if (!agents.some((agent) => agent.id === targetAgentId && agent.enabled)) {
        throw new Error(copy.demoTour.steps.studentAsk.noAgent)
      }
      const session = await createSession(targetAgentId)
      if (token !== runToken) return
      pendingAskSessionId.value = session.id
      pendingAskQuestion.value = DEMO_ASK_QUESTION
      await showAction({ name: 'ask' })
      if (!(await waitForNext(token))) return

      enterStep()
      await router.push({ name: 'health' })
      if (token !== runToken) return
      const health = await getHealth()
      if (token !== runToken) return
      if (health.status !== 'ok') throw new Error(copy.demoTour.steps.systemHealth.degraded)

      finished.value = true
      running.value = false
      statusText.value = copy.demoTour.steps.systemHealth.done
    } catch (error) {
      if (token !== runToken) return
      running.value = false
      pendingSearchQuery.value = ''
      pendingAskSessionId.value = ''
      pendingAskQuestion.value = ''
      warningText.value = error instanceof Error ? error.message : copy.error.unknown
    } finally {
      runInProgress = false
    }
  }

  return {
    active,
    running,
    finished,
    currentIndex,
    currentStep,
    totalSteps,
    statusText,
    warningText,
    canAdvance,
    actionViewKey,
    demoMaterialId,
    demoQuizId,
    pendingSearchQuery,
    pendingAskSessionId,
    pendingAskQuestion,
    start,
    nextStep,
    completeAction,
    exit,
  }
})
