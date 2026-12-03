import { createPinia, setActivePinia } from 'pinia'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { createMemoryHistory, createRouter } from 'vue-router'

const {
  showPresentationRoleMock,
  leavePresentationMock,
  pushMock,
  replaceMock,
  listMaterialsMock,
  uploadMaterialsMock,
  getMaterialMock,
  listAgentsMock,
  createSessionMock,
  createSkillMock,
  createAgentMock,
  listSkillsMock,
  listMcpServersMock,
  listMcpToolsMock,
  createQuizMock,
  submitQuizMock,
  getHealthMock,
  demoAgents,
  demoSkills,
} = vi.hoisted(() => ({
  showPresentationRoleMock: vi.fn(),
  leavePresentationMock: vi.fn(),
  pushMock: vi.fn(),
  replaceMock: vi.fn(),
  listMaterialsMock: vi.fn(),
  uploadMaterialsMock: vi.fn(),
  getMaterialMock: vi.fn(),
  listAgentsMock: vi.fn(),
  createSessionMock: vi.fn(),
  createSkillMock: vi.fn(),
  createAgentMock: vi.fn(),
  listSkillsMock: vi.fn(),
  listMcpServersMock: vi.fn(),
  listMcpToolsMock: vi.fn(),
  createQuizMock: vi.fn(),
  submitQuizMock: vi.fn(),
  getHealthMock: vi.fn(),
  demoAgents: [] as {
    id: string
    name: string
    prompt: string
    enabled: boolean
    skill_ids: string[]
    material_ids: string[]
  }[],
  demoSkills: [] as { id: string; name: string; source: string; enabled: boolean }[],
}))

vi.mock('@/stores/auth', () => ({
  useAuthStore: () => ({
    showPresentationRole: showPresentationRoleMock,
    leavePresentation: leavePresentationMock,
  }),
}))

vi.mock('@/router', () => ({
  router: {
    push: pushMock,
    replace: replaceMock,
  },
}))

vi.mock('@/api/materials', () => ({
  listMaterials: listMaterialsMock,
  uploadMaterials: uploadMaterialsMock,
  getMaterial: getMaterialMock,
}))

vi.mock('@/api/assistant', () => ({
  listAgents: listAgentsMock,
  createSession: createSessionMock,
  listSkills: listSkillsMock,
  createSkill: createSkillMock,
  createAgent: createAgentMock,
}))

vi.mock('@/api/health', () => ({ getHealth: getHealthMock }))
vi.mock('@/api/mcp', () => ({
  listMcpServers: listMcpServersMock,
  listMcpTools: listMcpToolsMock,
}))
vi.mock('@/api/quiz', () => ({
  createQuiz: createQuizMock,
  submitQuiz: submitQuizMock,
}))

import { useDemoStore } from '../demo'

describe('useDemoStore', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    vi.clearAllMocks()
    pushMock.mockImplementation(async (route) => {
      const store = useDemoStore()
      if (route.query?.quiz) store.completeAction('student-quiz', true, '已显示自测成绩')
      if (route.name === 'search') store.completeAction('student-search', true, '检索命中演示讲义')
      if (route.name === 'ask') store.completeAction('student-ask', true, '已收到带出处的回答')
    })
    replaceMock.mockResolvedValue(undefined)
    listMaterialsMock.mockResolvedValue({
      total: 1,
      page: 1,
      page_size: 20,
      items: [
        {
          id: 'mat-demo-1',
          title: 'CampusClaw 演示讲义',
          original_filename: 'campusclaw-demo-guide.md',
          mime: 'text/markdown',
          size_bytes: 512,
          status: 'ready',
          failure_reason: null,
          chunk_count: 3,
          created_at: '2026-12-01T00:00:00Z',
        },
      ],
    })
    demoAgents.length = 0
    demoSkills.length = 0
    listAgentsMock.mockImplementation(async () => [...demoAgents])
    listSkillsMock.mockImplementation(async () => [...demoSkills])
    createSkillMock.mockImplementation(async (source: string) => {
      const created = {
        id: 'skill-demo-1',
        name: source.match(/^名称：(.+)$/m)?.[1] ?? '',
        source,
        enabled: true,
      }
      demoSkills.push(created)
      return created
    })
    createAgentMock.mockImplementation(async (input) => {
      const created = { id: 'agent-demo-1', ...input, created_at: '' }
      demoAgents.push(created)
      return created
    })
    listMcpServersMock.mockResolvedValue([])
    listMcpToolsMock.mockResolvedValue([])
    createSessionMock.mockResolvedValue({ id: 'sess-1' })
    createQuizMock.mockResolvedValue({
      id: 'quiz-1',
      questions: [
        { kind: 'choice', prompt: '讲义概念', options: ['本班'] },
        { kind: 'short', prompt: '讲义要点', options: [] },
      ],
    })
    submitQuizMock.mockResolvedValue({
      id: 'quiz-1',
      questions: [
        { kind: 'choice', prompt: '讲义概念', options: ['本班'] },
        { kind: 'short', prompt: '讲义要点', options: [] },
      ],
      result: {
        score: 0,
        objective_total: 0,
        marks: [
          {
            answer: '演示作答',
            reference: '参考答案',
            correct: null,
            source: { chunk_index: 0, excerpt: '出处' },
          },
        ],
      },
    })
    getHealthMock.mockResolvedValue({ status: 'ok', deps: { db: 'up', qdrant: 'up', llm: 'up' } })
  })

  async function advanceSteps(store: ReturnType<typeof useDemoStore>, count: number) {
    for (let index = 0; index < count; index++) {
      await vi.waitFor(() => expect(store.canAdvance, store.warningText).toBe(true))
      store.nextStep()
    }
  }

  it('PST-01 / PUI-01 手动演示在提前进入检索页或提问页后仍能完成', async () => {
    listMcpServersMock.mockResolvedValue([{ id: 'tools-1', connected: true }])
    listMcpToolsMock.mockResolvedValue([{ name: 'unit_convert' }])
    const route = { path: '/search', component: {} }
    const router = createRouter({ history: createMemoryHistory(), routes: [route] })
    await router.push('/search')
    const duplicate = await router.push('/search')
    const push = pushMock.getMockImplementation()
    pushMock.mockImplementation(async (target) => {
      await push?.(target)
      if (target.name === 'search' || target.name === 'ask') return duplicate
    })
    const store = useDemoStore()
    const run = store.start()
    await advanceSteps(store, 4)
    await vi.waitFor(() => expect(store.canAdvance).toBe(true))
    expect(store.currentStep.id).toBe('teacher-skills')
    expect(store.currentStep.description).toContain('引导助教')
    expect(listMcpToolsMock).not.toHaveBeenCalled()

    store.nextStep()
    await vi.waitFor(() => expect(store.canAdvance).toBe(true))
    expect(store.currentStep.id).toBe('teacher-tools')
    expect(store.currentStep.description).toContain('授权的外部工具')
    expect(listMcpToolsMock).toHaveBeenCalledWith('tools-1')
    expect(showPresentationRoleMock.mock.calls).toEqual([['teacher']])

    await advanceSteps(store, 5)
    await run

    expect(store.active).toBe(true)
    expect(store.finished, store.warningText).toBe(true)
    expect(store.running).toBe(false)
    expect(store.currentStep.id).toBe('system-health')

    expect(showPresentationRoleMock.mock.calls).toEqual([['teacher'], ['student']])

    const routes = [...replaceMock.mock.calls, ...pushMock.mock.calls].map(
      ([target]) => target.name,
    )
    expect(routes).toEqual(expect.arrayContaining(['materials', 'material-detail', 'agents']))
    expect(routes).toEqual(expect.arrayContaining(['skills', 'mcp', 'search', 'ask', 'health']))
    expect(store.actionViewKey).toBe(2)

    expect(store.pendingSearchQuery).toBe('班级隔离')
    expect(store.pendingAskSessionId).toBe('sess-1')
    expect(store.pendingAskQuestion).toContain('跨班隔离')
    expect(createSkillMock).toHaveBeenCalledTimes(1)
    expect(createAgentMock).toHaveBeenCalledWith(
      expect.objectContaining({
        material_ids: ['mat-demo-1'],
        skill_ids: ['skill-demo-1'],
        enabled: true,
      }),
    )
    expect(createQuizMock).toHaveBeenCalledWith('mat-demo-1', { choice: 1, blank: 0, short: 1 })
    expect(submitQuizMock).toHaveBeenCalledWith('quiz-1', [
      '本班',
      expect.stringContaining('资料出处'),
    ])
    expect(createSessionMock).toHaveBeenCalledWith('agent-demo-1')
    await store.exit()
    expect(leavePresentationMock).toHaveBeenCalledOnce()
    expect(replaceMock).toHaveBeenLastCalledWith({ name: 'login' })
  })

  it('演示讲义未存在时上传新讲义并轮询至就绪', async () => {
    listMaterialsMock.mockResolvedValueOnce({ total: 0, page: 1, page_size: 20, items: [] })
    uploadMaterialsMock.mockResolvedValueOnce({
      total: 1,
      items: [{ id: 'mat-new-1', status: 'pending' }],
    })
    getMaterialMock.mockResolvedValueOnce({ id: 'mat-new-1', status: 'ready' })

    const store = useDemoStore()
    const run = store.start()
    await advanceSteps(store, 1)
    await vi.waitFor(() => expect(store.canAdvance).toBe(true))
    expect(store.currentStep.id).toBe('teacher-upload')
    expect(store.currentStep.description).toContain('本班学生就能查看')

    expect(uploadMaterialsMock).toHaveBeenCalledTimes(1)
    expect(getMaterialMock).toHaveBeenCalledWith('mat-new-1')
    store.nextStep()
    await vi.waitFor(() => expect(store.canAdvance).toBe(true))
    expect(pushMock).toHaveBeenCalledWith({
      name: 'material-detail',
      params: { id: 'mat-new-1' },
    })
    await store.exit()
    await run
  })

  it('PST-01 演示说明可不限时阅读，只有一次点击才进入下一步', async () => {
    vi.useFakeTimers()
    const store = useDemoStore()
    const run = store.start()
    try {
      await vi.advanceTimersByTimeAsync(60_000)
      expect(store.currentStep.id).toBe('teacher-login')
      expect(store.canAdvance).toBe(true)
      expect(listMaterialsMock).not.toHaveBeenCalled()

      store.nextStep()
      store.nextStep()
      await vi.advanceTimersByTimeAsync(60_000)
      expect(store.currentStep.id).toBe('teacher-upload')
      expect(store.canAdvance).toBe(true)
      expect(pushMock).not.toHaveBeenCalled()
    } finally {
      await store.exit()
      await run
      vi.useRealTimers()
    }
  })

  it('支持中途停止演示并清理状态', async () => {
    const store = useDemoStore()
    const run = store.start()
    await store.exit()
    await run

    expect(store.active).toBe(false)
    expect(store.running).toBe(false)
    expect(store.finished).toBe(false)
  })

  it('PST-05 搜索未完成时停留在搜索步骤，失败后不再显示演示完成', async () => {
    const store = useDemoStore()
    let searchReached!: () => void
    let continueNavigation!: () => void
    const reached = new Promise<void>((resolve) => {
      searchReached = resolve
    })
    const continuePromise = new Promise<void>((resolve) => {
      continueNavigation = resolve
    })
    pushMock.mockImplementation(async (route) => {
      if (route.query?.quiz) store.completeAction('student-quiz', true, '已显示自测成绩')
      if (route.name === 'search') {
        searchReached()
        await continuePromise
      }
    })

    const run = store.start()
    await advanceSteps(store, 8)
    await reached
    expect(store.currentStep.id).toBe('student-search')
    expect(store.finished).toBe(false)

    continueNavigation()
    store.nextStep()
    expect(store.currentStep.id).toBe('student-search')
    expect(createSessionMock).not.toHaveBeenCalled()
    store.completeAction('student-search', false, '检索未命中演示讲义')
    await run

    expect(store.finished).toBe(false)
    expect(store.running).toBe(false)
    expect(store.currentStep.id).toBe('student-search')
    expect(store.warningText).toBe('检索未命中演示讲义')
  })
})
