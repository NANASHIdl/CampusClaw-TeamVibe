import { flushPromises, mount } from '@vue/test-utils'
import { beforeEach, expect, it, vi } from 'vitest'
import { getMaterial, type MaterialDetail } from '@/api/materials'
import MaterialChunks from '../MaterialChunks.vue'
import MaterialDetailView from '../MaterialDetailView.vue'
import { createMemoryHistory, createRouter } from 'vue-router'
vi.mock('@/api/materials', () => ({ getMaterial: vi.fn(), downloadMaterialFile: vi.fn() }))
beforeEach(() => vi.resetAllMocks())
const chunk = (index: number, content = `正文${index}`) => ({
  chunk_index: index,
  content,
  char_start: index * 10,
  char_end: index * 10 + 10,
  char_count: 10,
})
function setup(count = 201) {
  return mount(MaterialChunks, {
    props: {
      materialId: 'lecture',
      chunkCount: count,
      initialChunks: count === 0 ? [] : [chunk(0)],
    },
    global: {
      stubs: {
        ElPagination: {
          name: 'ElPagination',
          props: ['currentPage'],
          emits: ['current-change'],
          template: `<button @click="$emit('current-change', 2)">下一页 {{ currentPage }}</button>`,
        },
        ElButton: { template: '<button><slot /></button>' },
        ElSkeleton: { template: '<p>Loading</p>' },
        ElEmpty: { props: ['description'], template: '<p>{{ description }}<slot /></p>' },
      },
    },
  })
}
function detail(id = 'lecture', index = 200): MaterialDetail {
  return {
    id,
    title: '讲义',
    original_filename: 'lecture.md',
    mime: 'text/markdown',
    size_bytes: 10,
    status: 'ready',
    failure_reason: null,
    chunk_count: 201,
    created_at: '',
    chunks: [chunk(index)],
  }
}
it('MCPG-01 201 条资料可到第二页，保留真实序号和范围（01 §4）', async () => {
  const wrapper = setup()
  expect(wrapper.text()).toContain('正文0')
  expect(getMaterial).not.toHaveBeenCalled()
  vi.mocked(getMaterial).mockResolvedValue(detail())
  await wrapper.get('button').trigger('click')
  await flushPromises()
  expect(getMaterial).toHaveBeenCalledWith('lecture', 2)
  expect(wrapper.text()).toContain('#200')
  expect(wrapper.text()).toContain('正文200')
  expect(wrapper.text()).not.toContain('正文0')
  wrapper.unmount()
})
it.each([0, 200])('MCPG-01 %i 条边界不显示多余翻页', (count) => {
  const wrapper = setup(count)
  expect(wrapper.findAll('button')).toHaveLength(0)
  expect(getMaterial).not.toHaveBeenCalled()
  wrapper.unmount()
})
it('MCPG-02 越界页码不发请求', async () => {
  const wrapper = setup()
  const pager = wrapper.findComponent({ name: 'ElPagination' })
  pager.vm.$emit('current-change', 0)
  pager.vm.$emit('current-change', 3)
  await flushPromises()
  expect(getMaterial).not.toHaveBeenCalled()
  expect(wrapper.text()).toContain('正文0')
  wrapper.unmount()
})
it.each(['HTTP 401 未登录', 'HTTP 404 资源不存在', 'HTTP 503 服务不可用'])(
  'MCPG-03–05 %s 不展示旧正文，可重试原页',
  async (message) => {
    const wrapper = setup()
    vi.mocked(getMaterial).mockRejectedValueOnce(new Error(message)).mockResolvedValueOnce(detail())
    await wrapper.get('button').trigger('click')
    await flushPromises()
    expect(wrapper.text()).toContain(message)
    expect(wrapper.text()).not.toContain('正文0')
    await wrapper.get('button').trigger('click')
    await flushPromises()
    expect(getMaterial).toHaveBeenLastCalledWith('lecture', 2)
    expect(wrapper.text()).toContain('正文200')
    wrapper.unmount()
  },
)
it('MCPG-01 翻页时加载，更换资料后旧响应不覆盖新正文', async () => {
  const wrapper = setup()
  let resolve!: (value: MaterialDetail) => void
  vi.mocked(getMaterial).mockImplementation(
    () =>
      new Promise((done) => {
        resolve = done
      }),
  )
  await wrapper.get('button').trigger('click')
  expect(wrapper.text()).toContain('Loading')
  await wrapper.setProps({ materialId: 'other', initialChunks: [chunk(0, '新资料')] })
  resolve(detail())
  await flushPromises()
  expect(wrapper.text()).toContain('新资料')
  expect(wrapper.text()).not.toContain('正文200')
  wrapper.unmount()
})
it('MCPG-01 空页明确提示，不使用 HTML 渲染正文', async () => {
  const wrapper = setup()
  vi.mocked(getMaterial).mockResolvedValue({ ...detail(), chunks: [] })
  await wrapper.get('button').trigger('click')
  await flushPromises()
  expect(wrapper.text()).toContain('本页暂无切片')
  await wrapper.setProps({ initialChunks: [chunk(0, '<script>danger</script>')] })
  expect(wrapper.text()).toContain('<script>danger</script>')
  expect(wrapper.find('script').exists()).toBe(false)
  wrapper.unmount()
})

it('MCPG-01 详情翻页不卸载自测，不丢失未提交作答（01 §5）', async () => {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [{ path: '/materials/:id', component: MaterialDetailView }],
  })
  await router.push('/materials/lecture')
  vi.mocked(getMaterial).mockResolvedValueOnce(detail('lecture', 0)).mockResolvedValueOnce(detail())
  const wrapper = mount(MaterialDetailView, {
    global: {
      plugins: [router],
      stubs: {
        MaterialQuiz: { template: '<input aria-label="待提交作答" />' },
        ElPagination: {
          name: 'ElPagination',
          emits: ['current-change'],
          template: `<button data-page @click="$emit('current-change', 2)">下一页</button>`,
        },
        ElButton: { template: '<button><slot /></button>' },
        ElTag: { template: '<span><slot /></span>' },
        ElSkeleton: true,
        ElEmpty: true,
        ElAlert: true,
      },
    },
  })
  await flushPromises()
  const input = wrapper.get('input')
  await input.setValue('我的未提交作答')
  await wrapper.get('button[data-page]').trigger('click')
  await flushPromises()
  expect(wrapper.get('input').element).toBe(input.element)
  expect((wrapper.get('input').element as HTMLInputElement).value).toBe('我的未提交作答')
  expect(getMaterial).toHaveBeenLastCalledWith('lecture', 2)
  expect(wrapper.text()).toContain('正文200')
  wrapper.unmount()
})

it.each(['成功', '失败'])('MCPG-01 切换资料后忽略旧首屏请求的%s结果（01 §4）', async (outcome) => {
  let resolveOld!: (value: MaterialDetail) => void
  let rejectOld!: (reason: Error) => void
  const pending = new Promise<MaterialDetail>((resolve, reject) => {
    resolveOld = resolve
    rejectOld = reject
  })
  vi.mocked(getMaterial).mockImplementation((id) =>
    id === 'a' ? pending : Promise.resolve({ ...detail('b', 1), title: '讲义 B' }),
  )
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [{ path: '/materials/:id', component: MaterialDetailView }],
  })
  await router.push('/materials/a')
  const wrapper = mount(MaterialDetailView, {
    global: {
      plugins: [router],
      stubs: {
        MaterialQuiz: true,
        ElPagination: true,
        ElButton: true,
        ElTag: true,
        ElSkeleton: true,
        ElEmpty: { props: ['description'], template: '<p>{{ description }}</p>' },
        ElAlert: true,
      },
    },
  })
  try {
    await router.push('/materials/b')
    await flushPromises()
    expect(wrapper.get('h1').text()).toBe('讲义 B')

    if (outcome === '成功') resolveOld({ ...detail('a', 0), title: '讲义 A' })
    else rejectOld(new Error('旧资料加载失败'))
    await flushPromises()

    expect(getMaterial).toHaveBeenNthCalledWith(1, 'a')
    expect(getMaterial).toHaveBeenNthCalledWith(2, 'b')
    expect(wrapper.get('h1').text()).toBe('讲义 B')
    expect(wrapper.get('.cc-chunk__body').text()).toBe('正文1')
    expect(wrapper.text()).not.toContain('旧资料加载失败')
  } finally {
    wrapper.unmount()
  }
})
