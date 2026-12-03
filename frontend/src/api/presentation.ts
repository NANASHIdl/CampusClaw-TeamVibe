import type { AxiosRequestConfig } from 'axios'

import { copy } from '@/constants/copy'

import type { Agent, AgentInput, ChatMessage, Citation, SessionDetail, Skill } from './assistant'
import type { SessionUser } from './auth'
import type { HealthPayload } from './health'
import type { MaterialDetail } from './materials'
import type { McpServer, McpTool } from './mcp'
import type { QuizAttempt } from './quiz'

export const PRESENTATION_GUIDE_FILENAME = 'campusclaw-demo-guide.md'
export const PRESENTATION_GUIDE_TITLE = 'CampusClaw 演示讲义'
export const PRESENTATION_GUIDE_CONTENT = `# CampusClaw 课程知识库演示讲义

## 1. 班级隔离机制
CampusClaw 按班级隔离课程资料与提问会话。所有资料查询均在服务端绑定当前会话所属班级，跨班访问与资源不存在返回完全一致的 404。

## 2. 切片与出处回溯
教师上传讲义后，系统会自动切分为带字符区间的切片并写入向量库。学生在检索或提问时，每条回答都会附带资料标题与切片序号，点击即可核对原文出处。

## 3. 随堂自测与智能体
学生可在资料详情页生成随堂自测题；教师可配置智能体、教学技能与 MCP 工具，辅助课堂答疑。
`

const quizExcerpts = [
  'CampusClaw 按班级隔离课程资料与提问会话。',
  '每条回答都会附带资料标题与切片序号',
]

function quizSources(material: MaterialDetail | undefined) {
  if (material?.original_filename !== PRESENTATION_GUIDE_FILENAME) return
  const [isolation, citation] = quizExcerpts.map((excerpt) => {
    const chunk = material.chunks.find((item) => item.content.includes(excerpt))
    return chunk && { chunk_index: chunk.chunk_index, excerpt }
  })
  if (isolation && citation) return [isolation, citation] as const
}

const classId = 'presentation-class'
const tools: McpTool[] = [
  { name: 'unit_convert', description: '换算常用单位', input_schema: { type: 'object' } },
]
const server: McpServer = {
  id: 'presentation-tools',
  name: 'campus-tools',
  base_url: 'https://tools.example.com',
  connected: true,
  has_auth: false,
  last_error: null,
  tool_count: tools.length,
  created_at: '2026-12-03T00:00:00Z',
}

function createPresentation() {
  return {
    role: 'teacher' as SessionUser['role'],
    materials: new Map<string, MaterialDetail>(),
    skills: [] as Skill[],
    agents: [] as Agent[],
    quizzes: new Map<string, QuizAttempt>(),
    sessions: new Map<string, SessionDetail>(),
  }
}

let presentation: ReturnType<typeof createPresentation> | undefined

export function presentationActive(): boolean {
  return presentation !== undefined
}

export function endPresentation(): void {
  presentation = undefined
}

export function setPresentationRole(role: SessionUser['role']): SessionUser {
  if (!presentation) presentation = createPresentation()
  presentation.role = role
  return {
    id: 'presentation-' + role,
    role,
    display_name: role === 'teacher' ? '演示教师' : '演示学生',
    class_id: classId,
    classes: [{ id: classId, name: 'CampusClaw 演示班', role }],
  }
}

export function presentationHealth(): HealthPayload {
  return {
    status: 'ok',
    version: 'demo',
    commit: 'demo',
    time: new Date().toISOString(),
    deps: { db: 'up', qdrant: 'up', llm: 'up' },
  }
}

export async function presentationRequest(config: AxiosRequestConfig): Promise<unknown> {
  const state = presentation
  if (!state) throw new Error('Presentation is inactive')
  const path = config.url ?? ''
  const method = config.method?.toLowerCase() ?? 'get'
  const now = new Date().toISOString()

  if (path === '/materials') {
    if (method === 'post' && state.role === 'teacher' && config.data instanceof FormData) {
      const items = []
      for (const file of config.data.getAll('files')) {
        if (typeof file === 'string') continue
        const content = await file.text()
        const item: MaterialDetail = {
          id: 'presentation-material-' + crypto.randomUUID(),
          title: file.name,
          original_filename: file.name,
          mime: file.type,
          size_bytes: file.size,
          status: 'ready',
          failure_reason: null,
          chunk_count: 1,
          created_at: now,
          chunks: [
            {
              chunk_index: 0,
              content,
              char_count: content.length,
              char_start: 0,
              char_end: content.length,
            },
          ],
        }
        if (quizSources(item)) item.title = PRESENTATION_GUIDE_TITLE
        state.materials.set(item.id, item)
        items.push(item)
      }
      return { total: items.length, items }
    }
    if (method === 'get') {
      const items = [...state.materials.values()]
      return { items, total: items.length, page: 1, page_size: 50 }
    }
  }

  const materialMatch = /^\/materials\/([^/]+)(\/file)?$/.exec(path)
  if (materialMatch) {
    const id = materialMatch[1]
    const item = state.materials.get(id)
    if (item && method === 'get') {
      return materialMatch[2]
        ? new Blob(
            item.chunks.map((chunk) => chunk.content),
            { type: item.mime },
          )
        : item
    }
    if (item && method === 'delete' && state.role === 'teacher') {
      state.materials.delete(id)
      return { id, deleted_at: now }
    }
  }

  if (path === '/skills' && state.role === 'teacher') {
    if (method === 'get') return state.skills
    if (method === 'post') {
      const { source } = config.data as { source: string }
      const skill: Skill = {
        id: 'presentation-skill-' + (state.skills.length + 1),
        name: source.match(/^名称：(.+)$/m)?.[1] ?? '演示技能',
        trigger: '班级隔离、出处回溯',
        subject: '',
        tools: ['knowledge_search'],
        source,
        description: source.split('\n\n')[1]?.trim() ?? '',
        enabled: true,
        seed_key: null,
        created_at: now,
      }
      state.skills.push(skill)
      return skill
    }
  }

  if (path === '/agents') {
    if (method === 'get')
      return state.agents.filter((agent) => state.role === 'teacher' || agent.enabled)
    if (method === 'post' && state.role === 'teacher') {
      const agent: Agent = {
        ...(config.data as AgentInput),
        id: 'presentation-agent-' + (state.agents.length + 1),
        created_at: now,
      }
      state.agents.push(agent)
      return agent
    }
  }

  if (state.role === 'teacher' && method === 'get') {
    if (path === '/mcp/servers') return [server]
    if (path === '/mcp/tool-calls') return []
    if (path === '/mcp/servers/' + server.id + '/tools') return tools
  }

  if (path === '/quiz-attempts' && method === 'post') {
    const { material_id } = config.data as { material_id: string }
    if (!quizSources(state.materials.get(material_id))) return
    const attempt: QuizAttempt = {
      id: 'presentation-quiz-' + (state.quizzes.size + 1),
      material_id,
      questions: [
        {
          kind: 'choice',
          prompt: 'CampusClaw 按什么范围隔离课程资料？',
          options: ['班级', '全校', '个人设备', '公开网络'],
        },
        { kind: 'short', prompt: '学生怎样核对回答的依据？', options: [] },
      ],
      result: null,
    }
    state.quizzes.set(attempt.id, attempt)
    return attempt
  }

  const quizMatch = /^\/quiz-attempts\/([^/]+)(\/submission)?$/.exec(path)
  if (quizMatch) {
    const attempt = state.quizzes.get(quizMatch[1])
    if (attempt && method === 'get' && !quizMatch[2]) return attempt
    if (attempt && method === 'put' && quizMatch[2]) {
      const { answers } = config.data as { answers: string[] }
      const sources = quizSources(state.materials.get(attempt.material_id))
      if (
        !sources ||
        answers.length !== attempt.questions.length ||
        answers.some((answer) => !answer.trim())
      )
        return
      const correct = answers[0].trim() === '班级'
      attempt.result ??= {
        score: Number(correct),
        objective_total: 1,
        marks: [
          {
            answer: answers[0],
            reference: '班级',
            correct,
            source: sources[0],
          },
          {
            answer: answers[1],
            reference: '根据资料标题与切片序号核对原文。',
            correct: null,
            source: sources[1],
          },
        ],
      }
      return attempt
    }
  }

  if (path === '/search' && method === 'get') {
    const { q, mode } = config.params as { q: string; mode: string }
    const hits = [...state.materials.values()].flatMap((item) =>
      item.chunks
        .filter((chunk) => chunk.content.includes(q))
        .map((chunk) => ({
          material_id: item.id,
          title: item.title,
          chunk_index: chunk.chunk_index,
          snippet: chunk.content.slice(0, 180),
          char_start: chunk.char_start,
          char_end: Math.min(chunk.char_end, 180),
          score: 0.92,
        })),
    )
    return { mode, hits, total: hits.length, message: null }
  }

  if (path === '/sessions' && method === 'get') return [...state.sessions.values()].reverse()
  if (path === '/sessions' && method === 'post') {
    const { agent_id } = config.data as { agent_id: string }
    if (!state.agents.some((agent) => agent.enabled && agent.id === agent_id)) return
    const session: SessionDetail = {
      id: 'presentation-session-' + (state.sessions.size + 1),
      agent_id,
      title: '演示提问',
      created_at: now,
      updated_at: now,
      closed_at: null,
      messages: [],
    }
    state.sessions.set(session.id, session)
    return session
  }
  if (method === 'get' && path.startsWith('/sessions/')) {
    const session = state.sessions.get(path.slice('/sessions/'.length))
    if (session) return structuredClone(session)
  }
}

const presentationTopics = [
  { question: /班级|跨班|权限|隔离/, excerpt: /服务端绑定当前会话所属班级|按班级隔离/ },
  { question: /出处|原文|切片|检索/, excerpt: /资料标题与切片序号/ },
  { question: /上传|入库/, excerpt: /教师上传讲义后/ },
  { question: /自测|判分|答题|测验/, excerpt: /生成随堂自测题/ },
  { question: /智能体|助教|技能|MCP|工具/i, excerpt: /教师可配置智能体/ },
]

export function preparePresentationAnswer(sessionId: string, question: string) {
  const state = presentation
  const session = state?.sessions.get(sessionId)
  if (!state || !session) return
  const agent = state.agents.find((item) => item.id === session.agent_id)
  const excerpts = (agent?.material_ids ?? []).flatMap((materialId) => {
    const material = state.materials.get(materialId)
    if (!material) return []
    return material.chunks.flatMap((chunk) =>
      (chunk.content.match(/[^。！？\n]+[。！？]?/g) ?? []).map((sentence) => ({
        material_id: materialId,
        chunk_index: chunk.chunk_index,
        title: material.title,
        snippet: sentence.trim(),
      })),
    )
  })
  const citations: Citation[] = []
  for (const topic of presentationTopics) {
    if (!topic.question.test(question)) continue
    const match = excerpts.find((item) => topic.excerpt.test(item.snippet))
    if (match && !citations.some((item) => item.snippet === match.snippet)) {
      citations.push({ ...match, n: citations.length + 1 })
    }
  }
  const content = citations.length
    ? [copy.ask.presentationExcerpt, ...citations.map((item) => `\n${item.snippet} [${item.n}]`)]
    : [copy.retrieval.noHit, ` ${copy.ask.presentationHint}`]
  const skillName =
    state.skills.find(
      (skill) =>
        skill.enabled &&
        agent?.skill_ids.includes(skill.id) &&
        skill.trigger
          .split(/[、,，]/)
          .some((term) => term.trim() && question.includes(term.trim())),
    )?.name ?? null
  const firstQuestion = session.messages.length === 0
  const base = { prompt_version: null, truncated: false, created_at: new Date().toISOString() }
  const id = 'presentation-answer-' + (session.messages.length + 1)
  return {
    id,
    content,
    citations,
    skillName,
    save() {
      const messages: ChatMessage[] = [
        {
          ...base,
          id: id + '-question',
          role: 'user',
          content: question,
          citations: [],
          skill_name: null,
        },
        {
          ...base,
          id,
          role: 'assistant',
          content: content.join(''),
          citations,
          skill_name: skillName,
        },
      ]
      session.messages.push(...messages)
      if (firstQuestion) session.title = question.slice(0, 24)
      session.updated_at = base.created_at
    },
  }
}
