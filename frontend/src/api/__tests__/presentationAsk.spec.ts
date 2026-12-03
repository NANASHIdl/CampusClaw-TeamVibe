import { afterEach, beforeEach, expect, it, vi } from 'vitest'

import { createAgent, createSession, readSession } from '../assistant'
import { getMaterial, uploadMaterials } from '../materials'
import { endPresentation, setPresentationRole } from '../presentation'
import { streamAsk } from '../sse'
import { createQuiz, readQuiz, submitQuiz } from '../quiz'
import { getHealth } from '../health'
import { listMcpServers } from '../mcp'

const sample =
  'CampusClaw 按班级隔离课程资料与提问会话。学生在检索或提问时，每条回答都会附带资料标题与切片序号，点击即可核对原文出处。学生可在资料详情页生成随堂自测题。'
const materials = async () => {
  const file = new File([sample], 'demo.md', { type: 'text/markdown' })
  Object.defineProperty(file, 'text', { value: async () => sample })
  const upload = await uploadMaterials([file])
  const material = upload.items[0]
  const agent = await createAgent({
    name: '演示助教',
    prompt: '',
    enabled: true,
    skill_ids: [],
    material_ids: [material.id],
  })
  setPresentationRole('student')
  return { material, session: await createSession(agent.id) }
}

beforeEach(() => {
  setPresentationRole('teacher')
  vi.useFakeTimers()
})

afterEach(() => {
  endPresentation()
  vi.useRealTimers()
})

async function ask(sessionId: string, question: string) {
  const read = (async () => {
    const result = []
    for await (const event of streamAsk(sessionId, question)) result.push(event)
    return result
  })()
  await vi.runAllTimersAsync()
  return read
}

it('PFX-01 页面追加临时消息后，历史只保存一条提问和一条回答', async () => {
  const { session } = await materials()
  const question = '如何核对出处？'
  const detail = await readSession(session.id)
  detail.messages.push({
    id: 'temporary',
    role: 'user',
    content: question,
    citations: [],
    skill_name: null,
    prompt_version: null,
    truncated: false,
    created_at: '',
  })

  await ask(session.id, question)

  expect(detail.messages.map((message) => message.id)).toEqual(['temporary'])
  const history = await readSession(session.id)
  expect(history.messages.map((message) => message.role)).toEqual(['user', 'assistant'])
  expect(history.messages[0].content).toBe(question)
})

it('PFX-01 / PFX-05 演示追问按主题取出处，资料无依据时不返回原答案或出处', async () => {
  const { material, session } = await materials()
  const citations = await ask(session.id, '我如何核对出处？')
  const quiz = await ask(session.id, '如何做自测？')
  const offTopic = await ask(session.id, '今天的天气如何？')

  expect(citations[0].data.citations).toEqual([
    expect.objectContaining({
      material_id: material.id,
      snippet: expect.stringContaining('切片序号'),
    }),
  ])
  expect(quiz[0].data.citations).toEqual([
    expect.objectContaining({
      material_id: material.id,
      snippet: expect.stringContaining('自测题'),
    }),
  ])
  expect(offTopic[0].data.citations).toEqual([])
  expect(offTopic[1].data.text).toContain('资料中未找到相关内容')
})

it('PFX-02 / PFX-03 样例学生越权和资源不存在返回相同代码', async () => {
  await materials()
  const rejected = { code: 1301 }
  await expect(uploadMaterials([])).rejects.toMatchObject(rejected)
  await expect(listMcpServers()).rejects.toMatchObject(rejected)
  await expect(getMaterial('other-class-material')).rejects.toMatchObject(rejected)
  await expect(readSession('missing-session')).rejects.toMatchObject(rejected)
  await expect(streamAsk('missing-session', '讲义说了什么？').next()).rejects.toMatchObject(
    rejected,
  )
})

it('PFX-04 答案数量错误时保持未提交状态', async () => {
  const { material } = await materials()
  const attempt = await createQuiz(material.id, { choice: 1, blank: 0, short: 1 })
  await expect(submitQuiz(attempt.id, ['班级'])).rejects.toMatchObject({ code: 1301 })
  expect((await readQuiz(attempt.id)).result).toBeNull()
})

it('PFX-05 无需真实服务即可读取样例体检状态', async () => {
  expect(await getHealth()).toMatchObject({ status: 'ok', version: 'demo' })
})
