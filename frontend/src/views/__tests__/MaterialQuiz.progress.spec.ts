import { flushPromises, mount } from '@vue/test-utils'
import { beforeEach, expect, it, vi } from 'vitest'
import { createMemoryHistory, createRouter } from 'vue-router'
import { createQuiz, readQuiz, submitQuiz, type QuizAttempt } from '@/api/quiz'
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

it('QPG-01、QPG-02 进度遵循空白、部分、全部和清空边界（01 §5）', async () => {
  vi.mocked(createQuiz).mockResolvedValue(attempt)
  const { wrapper } = await setup()
  await wrapper.get('form').trigger('submit')
  await flushPromises()
  expect(wrapper.get('[role="status"]').text()).toContain('已完成 0 / 3 题')
  expect(wrapper.text()).toContain('还有 3 题未作答')
  await wrapper.get('input[type="radio"]').setValue(true)
  const fields = wrapper.findAll('input:not([type="radio"])')
  await fields[0].setValue('  ')
  expect(wrapper.get('[role="status"]').text()).toContain('已完成 1 / 3 题')
  await fields[0].setValue('秒')
  await fields[1].setValue('先校准计时器')
  expect(wrapper.get('[role="status"]').text()).toContain('已完成 3 / 3 题')
  expect(wrapper.text()).toContain('全部作答完成，可以提交')
  await fields[0].setValue('')
  expect(wrapper.get('[role="status"]').text()).toContain('已完成 2 / 3 题')
  expect(submitQuiz).not.toHaveBeenCalled()
  expect(wrapper.text()).not.toContain('客观题得分')
  wrapper.unmount()
})
it.each(['HTTP 400 参数非法', 'HTTP 401 未登录', 'HTTP 404 资源不存在', 'HTTP 503 服务不可用'])(
  'QPG-02–05 %s 不展示虚假进度（04 §3）',
  async (message) => {
    vi.mocked(createQuiz).mockRejectedValue(new Error(message))
    const { wrapper } = await setup()
    await wrapper.get('form').trigger('submit')
    await flushPromises()
    expect(wrapper.text()).toContain(message)
    expect(wrapper.find('[role="status"]').exists()).toBe(false)
    expect(submitQuiz).not.toHaveBeenCalled()
    wrapper.unmount()
  },
)
