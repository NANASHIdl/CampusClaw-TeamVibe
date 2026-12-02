import { flushPromises, mount } from '@vue/test-utils'
import { expect, it, vi } from 'vitest'
import { createMemoryHistory, createRouter } from 'vue-router'

import { createQuiz, readQuiz, submitQuiz, type QuizAttempt } from '@/api/quiz'
import MaterialQuiz from '../MaterialQuiz.vue'

vi.mock('@/api/quiz', () => ({ createQuiz: vi.fn(), readQuiz: vi.fn(), submitQuiz: vi.fn() }))

const attempt: QuizAttempt = {
  id: 'my-attempt',
  material_id: 'lecture',
  questions: [
    { kind: 'choice', prompt: '记号是____。', options: ['A', 'B', 'C', 'D'] },
    { kind: 'blank', prompt: '时间单位是____。', options: [] },
    { kind: 'short', prompt: '解释如何测量时间。', options: [] },
  ],
  result: null,
}

const answered: QuizAttempt = {
  ...attempt,
  result: {
    score: 1,
    objective_total: 2,
    marks: [
      {
        answer: 'A',
        reference: 'A',
        correct: true,
        source: { chunk_index: 0, excerpt: '记号是A。' },
      },
      {
        answer: '小时',
        reference: '秒',
        correct: false,
        source: { chunk_index: 1, excerpt: '时间单位是秒。' },
      },
      {
        answer: '使用计时器',
        reference: '先校准计时器。',
        correct: null,
        source: { chunk_index: 2, excerpt: '先校准计时器。' },
      },
    ],
  },
}

it('QZ-01、QZ-06 在资料详情配置、答题并恢复个人结果', async () => {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [{ path: '/materials/:id', component: MaterialQuiz }],
  })
  await router.push('/materials/lecture')
  vi.mocked(createQuiz).mockResolvedValue(attempt)
  vi.mocked(submitQuiz).mockResolvedValue(answered)
  vi.mocked(readQuiz).mockResolvedValue(answered)
  const options = {
    props: { materialId: 'lecture' },
    global: {
      plugins: [router],
      stubs: {
        ElButton: { template: '<button><slot /></button>' },
        ElInput: {
          props: ['modelValue'],
          emits: ['update:modelValue'],
          template: `<input :value="modelValue" @input="$emit('update:modelValue', $event.target.value)" />`,
        },
        ElTag: { template: '<span><slot /></span>' },
        ElSkeleton: true,
        ElEmpty: true,
      },
    },
  }
  const wrapper = mount(MaterialQuiz, options)
  for (const select of wrapper.findAll('select')) await select.setValue('1')
  await wrapper.get('form').trigger('submit')
  await flushPromises()
  expect(createQuiz).toHaveBeenCalledWith('lecture', { choice: 1, blank: 1, short: 1 })
  expect(router.currentRoute.value.query.quiz).toBe('my-attempt')
  expect(wrapper.text()).not.toContain('先校准计时器')
  await wrapper.get('input[type="radio"]').setValue(true)
  const fields = wrapper.findAll('input:not([type="radio"])')
  await fields[0].setValue('小时')
  await fields[1].setValue('使用计时器')
  await wrapper.get('form').trigger('submit')
  await flushPromises()
  expect(submitQuiz).toHaveBeenCalledWith('my-attempt', ['A', '小时', '使用计时器'])
  expect(wrapper.text()).toContain('客观题得分 1 / 2')
  expect(wrapper.text()).toContain('简答自评')
  expect(wrapper.text()).toContain('出处 · 切片 #2 · 先校准计时器。')
  wrapper.unmount()

  const refreshed = mount(MaterialQuiz, options)
  await flushPromises()
  expect(readQuiz).toHaveBeenCalledWith('my-attempt')
  expect(refreshed.text()).toContain('客观题得分 1 / 2')
  refreshed.unmount()
})
