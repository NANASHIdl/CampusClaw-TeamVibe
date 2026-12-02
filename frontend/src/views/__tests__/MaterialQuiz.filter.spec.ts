import { flushPromises, mount } from '@vue/test-utils'
import { beforeEach, expect, it, vi } from 'vitest'
import { createMemoryHistory, createRouter } from 'vue-router'
import { readQuiz, submitQuiz, type QuizAttempt } from '@/api/quiz'
import MaterialQuiz from '../MaterialQuiz.vue'

vi.mock('@/api/quiz', () => ({ createQuiz: vi.fn(), readQuiz: vi.fn(), submitQuiz: vi.fn() }))
beforeEach(() => vi.resetAllMocks())
const attempt: QuizAttempt = {
  id: 'practice',
  material_id: 'lecture',
  result: null,
  questions: [
    { kind: 'choice', prompt: '第一题', options: ['A', 'B'] },
    { kind: 'blank', prompt: '第二题', options: [] },
    { kind: 'short', prompt: '第三题', options: [] },
  ],
}
const stubs = {
  ElButton: { template: '<button><slot /></button>' },
  ElInput: {
    props: ['modelValue'],
    emits: ['update:modelValue'],
    template: `<input :value="modelValue" @input="$emit('update:modelValue', $event.target.value)" />`,
  },
  ElTag: { template: '<span><slot /></span>' },
  ElSkeleton: { template: '<p>Loading</p>' },
  ElEmpty: { props: ['description'], template: '<p>{{ description }}<slot /></p>' },
}
async function setup(completed?: QuizAttempt) {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [{ path: '/materials/:id', component: MaterialQuiz }],
  })
  await router.push(completed ? '/materials/lecture?quiz=practice' : '/materials/lecture')
  vi.mocked(readQuiz).mockResolvedValue(completed ?? attempt)
  const wrapper = mount(MaterialQuiz, {
    props: { materialId: 'lecture' },
    global: { plugins: [router], stubs },
  })
  await flushPromises()
  return { wrapper, router }
}

function result(correct: (boolean | null)[] = [true, false, null]): QuizAttempt {
  return {
    ...attempt,
    questions: attempt.questions.map((question, index) => ({
      ...question,
      kind: correct[index] === null ? 'short' : index === 0 ? 'choice' : 'blank',
    })),
    result: {
      score: correct.filter((x) => x === true).length,
      objective_total: correct.filter((x) => x !== null).length,
      marks: correct.map((value, index) => ({
        answer: `作答${index}`,
        reference: `参考${index}`,
        correct: value,
        source: { chunk_index: index, excerpt: `出处${index}` },
      })),
    },
  }
}
it('QRF-01 筛选保留原题号、出处与整次成绩（01 §4）', async () => {
  const { wrapper } = await setup(result())
  expect(wrapper.findAll('li')).toHaveLength(3)
  await wrapper.get('select').setValue('incorrect')
  expect(wrapper.findAll('li')).toHaveLength(1)
  expect(wrapper.get('li').attributes('value')).toBe('2')
  expect(wrapper.get('li').text()).toContain('第二题')
  expect(wrapper.get('li').text()).toContain('参考1')
  expect(wrapper.get('li').text()).toContain('出处1')
  expect(wrapper.text()).toContain('客观题得分 1 / 2')
  await wrapper.get('select').setValue('short')
  expect(wrapper.get('li').attributes('value')).toBe('3')
  expect(wrapper.get('li').text()).toContain('简答自评')
  expect(wrapper.text()).not.toContain('作答1')
  await wrapper.get('select').setValue('all')
  expect(wrapper.findAll('li')).toHaveLength(3)
  expect(submitQuiz).not.toHaveBeenCalled()
  wrapper.unmount()
})
it('QRF-01 全对与无简答时明确显示空集合（01 §4）', async () => {
  const { wrapper } = await setup(result([true, true, true]))
  await wrapper.get('select').setValue('incorrect')
  expect(wrapper.text()).toContain('本次没有客观错题')
  expect(wrapper.findAll('li')).toHaveLength(0)
  await wrapper.get('select').setValue('short')
  expect(wrapper.text()).toContain('本次没有简答题')
  expect(wrapper.text()).toContain('客观题得分 3 / 3')
  wrapper.unmount()
})
it('QRF-01 更换练习时恢复全部题目', async () => {
  const { wrapper, router } = await setup(result())
  await wrapper.get('select').setValue('incorrect')
  vi.mocked(readQuiz).mockResolvedValue({ ...result(), id: 'next' })
  await router.push('/materials/lecture?quiz=next')
  await flushPromises()
  expect(wrapper.get('select').element.value).toBe('all')
  expect(wrapper.findAll('li')).toHaveLength(3)
  wrapper.unmount()
})
it('QRF-02 填空只填空格时保持作答界面并隐藏结果筛选（01 §5）', async () => {
  const { wrapper } = await setup(attempt)
  await wrapper.get('input[type="radio"]').setValue(true)
  const fields = wrapper.findAll('input:not([type="radio"])')
  await fields[0].setValue('   ')
  await fields[1].setValue('简答作答')
  await wrapper.get('form').trigger('submit')
  await flushPromises()

  expect(submitQuiz).not.toHaveBeenCalled()
  expect(wrapper.get('form').text()).toContain('第三题')
  expect(wrapper.find('select').exists()).toBe(false)
  expect(wrapper.text()).not.toContain('客观题得分')
  wrapper.unmount()
})
it.each(['HTTP 400 参数非法', 'HTTP 401 未登录', 'HTTP 404 资源不存在', 'HTTP 503 服务不可用'])(
  'QRF-02–05 %s 不呈现筛选结果',
  async (message) => {
    const { wrapper, router } = await setup()
    vi.mocked(readQuiz).mockRejectedValue(new Error(message))
    await router.push('/materials/lecture?quiz=missing')
    await flushPromises()
    expect(wrapper.text()).toContain(message)
    expect(wrapper.findAll('li')).toHaveLength(0)
    expect(submitQuiz).not.toHaveBeenCalled()
    wrapper.unmount()
  },
)
