/**
 * SSE 解帧单测：帧跨分片、单分片多帧、半帧缓冲、非法 JSON 忽略。
 */

import { describe, expect, it } from 'vitest'

import { SseParser, parseSseBlock } from './sse'

const frame = (event: string, data: object): string =>
  `event: ${event}\ndata: ${JSON.stringify(data)}\n\n`

describe('parseSseBlock', () => {
  it('解析 event 与 JSON data', () => {
    const parsed = parseSseBlock('event: delta\ndata: {"text":"你好"}')
    expect(parsed).toEqual({ event: 'delta', data: { text: '你好' } })
  })

  it('缺 event 或 data 返回 null', () => {
    expect(parseSseBlock('data: {"text":"x"}')).toBeNull()
    expect(parseSseBlock('event: delta')).toBeNull()
  })

  it('非法 JSON 返回 null 而不是抛错', () => {
    expect(parseSseBlock('event: delta\ndata: {broken')).toBeNull()
  })
})

describe('SseParser', () => {
  it('单分片含多帧按序产出', () => {
    const parser = new SseParser()
    const events = parser.push(frame('meta', { status: 'ok' }) + frame('delta', { text: 'a' }))
    expect(events).toEqual([
      { event: 'meta', data: { status: 'ok' } },
      { event: 'delta', data: { text: 'a' } },
    ])
  })

  it('一帧跨两个分片仍能拼回', () => {
    const parser = new SseParser()
    const whole = frame('delta', { text: '分片测试' })
    expect(parser.push(whole.slice(0, 12))).toEqual([])
    expect(parser.push(whole.slice(12))).toEqual([{ event: 'delta', data: { text: '分片测试' } }])
  })

  it('末尾半帧保留缓冲，下一分片补齐', () => {
    const parser = new SseParser()
    const events = parser.push(frame('done', { message_id: 'm1' }) + 'event: ping\ndata: ')
    expect(events).toEqual([{ event: 'done', data: { message_id: 'm1' } }])
    expect(parser.push('{}\n\n')).toEqual([{ event: 'ping', data: {} }])
  })

  it('坏帧被跳过，不影响后续好帧', () => {
    const parser = new SseParser()
    const events = parser.push('event: delta\ndata: not-json\n\n' + frame('done', {}))
    expect(events).toEqual([{ event: 'done', data: {} }])
  })

  it('逐字符喂入与整帧喂入结果一致', () => {
    const whole =
      frame('meta', { status: 'ok' }) + frame('delta', { text: 'x' }) + frame('done', {})
    const parser = new SseParser()
    const collected: unknown[] = []
    for (const ch of whole) collected.push(...parser.push(ch))
    const direct = new SseParser().push(whole)
    expect(collected).toEqual(direct)
    expect(collected).toHaveLength(3)
  })

  it('支持跨网络分片的 CRLF 事件帧', () => {
    const whole = 'event: delta\r\ndata: {"text":"crlf"}\r\n\r\n'
    const parser = new SseParser()
    expect(parser.push(whole.slice(0, 24))).toEqual([])
    expect(parser.push(whole.slice(24))).toEqual([{ event: 'delta', data: { text: 'crlf' } }])
  })
})
