import { flushPromises, mount } from '@vue/test-utils'
import { expect, it, vi } from 'vitest'

import { createSession, listAgents, listSessions, readSession } from '@/api/assistant'
import { streamAsk } from '@/api/sse'
import { copy } from '@/constants/copy'
import AskView from '../AskView.vue'

vi.mock('@/api/assistant', () => ({
  createSession: vi.fn(),
  listAgents: vi.fn(),
  listSessions: vi.fn(),
  readSession: vi.fn(),
}))
vi.mock('@/api/sse', () => ({ streamAsk: vi.fn() }))

const sessions = ['a', 'b'].map((id) => ({
  id,
  agent_id: 'agent',
  title: id,
  created_at: '',
  updated_at: '',
  closed_at: null,
}))
const Button = { template: '<button><slot /></button>' }
const Input = {
  props: { modelValue: String },
  emits: ['update:modelValue'],
  template:
    '<textarea :value="modelValue" @input="$emit(\'update:modelValue\', $event.target.value)" />',
}

it('回答途中禁止切换或新建，完整回答留在原会话', async () => {
  vi.mocked(listAgents).mockResolvedValue([])
  vi.mocked(listSessions).mockResolvedValue(sessions)
  vi.mocked(readSession).mockImplementation(async (id) => ({
    ...sessions.find((session) => session.id === id)!,
    messages: [],
  }))
  let resume: () => void = () => undefined
  const released = new Promise<void>((resolve) => {
    resume = resolve
  })
  vi.mocked(streamAsk).mockImplementation(async function* () {
    yield { event: 'meta', data: {} }
    await released
    yield { event: 'delta', data: { text: '只属于 a 的回答' } }
    yield { event: 'done', data: { message_id: 'answer' } }
  })

  const wrapper = mount(AskView, {
    global: {
      directives: { loading: {} },
      stubs: {
        ElButton: Button,
        ElInput: Input,
        ElDialog: true,
        ElTag: true,
        ElCollapse: true,
        ElCollapseItem: true,
        ElAlert: true,
        ElOption: true,
        ElSelect: true,
        ElTooltip: true,
      },
    },
  })
  await flushPromises()
  const sidebar = wrapper.findAll<HTMLButtonElement>('button.cc-ask__session')
  await wrapper.get('textarea').setValue('我的问题')
  await wrapper.get('textarea').trigger('keydown.enter')
  await flushPromises()
  expect(sidebar[1].element.disabled).toBe(true)
  await sidebar[1].trigger('click')
  const create = wrapper
    .findAll<HTMLButtonElement>('button')
    .find((button) => button.text() === copy.ask.newSession)
  expect(create?.element.disabled).toBe(true)
  await create?.trigger('click')
  expect(readSession).toHaveBeenCalledTimes(1)
  expect(createSession).not.toHaveBeenCalled()
  resume()
  await flushPromises()
  expect(wrapper.text()).toContain('只属于 a 的回答')
  expect(sidebar[1].element.disabled).toBe(false)
  await sidebar[1].trigger('click')
  await flushPromises()
  expect(readSession).toHaveBeenLastCalledWith('b')
  expect(wrapper.text()).not.toContain('只属于 a 的回答')
  wrapper.unmount()
})
