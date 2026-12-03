/**
 * SSE 解帧与流式提问。
 *
 * EventSource 只能 GET，本课用 fetch 发 POST 读 response.body（第 5 课 stream 页）。
 * 每帧 `event:` + `data:` 两行、空行结束；data 是 JSON。帧可能跨网络分片到达，
 * 解帧器按空行切分并保留半帧缓冲。
 */

import { ApiError, newUlid } from './client'
import { copy } from '@/constants/copy'
import { presentationActive, preparePresentationAnswer } from './presentation'

export interface SseEvent {
  event: string
  data: Record<string, unknown>
}

export function parseSseBlock(block: string): SseEvent | null {
  let event = ''
  let data = ''
  for (const line of block.split('\n')) {
    if (line.startsWith('event:')) event = line.slice(6).trim()
    else if (line.startsWith('data:')) data = line.slice(5).trim()
  }
  if (!event || !data) return null
  try {
    return { event, data: JSON.parse(data) as Record<string, unknown> }
  } catch {
    return null
  }
}

export class SseParser {
  private buffer = ''

  push(chunk: string): SseEvent[] {
    this.buffer += chunk
    this.buffer = this.buffer.replace(/\r\n/g, '\n')
    const events: SseEvent[] = []
    let index = this.buffer.indexOf('\n\n')
    while (index >= 0) {
      const block = this.buffer.slice(0, index)
      this.buffer = this.buffer.slice(index + 2)
      const parsed = parseSseBlock(block)
      if (parsed) events.push(parsed)
      index = this.buffer.indexOf('\n\n')
    }
    return events
  }
}

export async function* streamAsk(
  sessionId: string,
  content: string,
  signal?: AbortSignal,
): AsyncGenerator<SseEvent> {
  if (presentationActive()) {
    const answer = preparePresentationAnswer(sessionId, content)
    if (!answer) throw new ApiError(1301, copy.error.notFound)
    signal?.throwIfAborted()
    yield {
      event: 'meta',
      data: { citations: answer.citations, skill: { name: answer.skillName } },
    }
    for (const text of answer.content) {
      await new Promise((resolve) => setTimeout(resolve, 250))
      signal?.throwIfAborted()
      yield { event: 'delta', data: { text } }
    }
    signal?.throwIfAborted()
    answer.save()
    yield { event: 'done', data: { message_id: answer.id, truncated: false } }
    return
  }
  const response = await fetch(`/api/v1/sessions/${sessionId}/messages`, {
    method: 'POST',
    credentials: 'include',
    signal,
    headers: { 'Content-Type': 'application/json', 'X-Request-ID': newUlid() },
    body: JSON.stringify({ content }),
  })

  if (!response.ok) {
    let code = -1
    let message: string = copy.error.network
    let requestId = ''
    try {
      const body = (await response.json()) as {
        code?: number
        message?: string
        request_id?: string
      }
      if (typeof body.code === 'number') {
        code = body.code
        message = body.message ?? message
        requestId = body.request_id ?? ''
      }
    } catch {
      // 非 JSON 错误体：按状态码兜底
      if (response.status === 401) {
        code = 1101
        message = copy.error.unauthorized
      } else if (response.status === 404) {
        code = 1301
        message = copy.error.notFound
      }
    }
    throw new ApiError(code, message, requestId)
  }

  if (!response.body) throw new ApiError(-1, copy.error.network)
  const reader = response.body.getReader()
  const decoder = new TextDecoder()
  const parser = new SseParser()
  try {
    for (;;) {
      const { done, value } = await reader.read()
      if (done) break
      for (const event of parser.push(decoder.decode(value, { stream: true }))) {
        yield event
      }
    }
  } finally {
    try {
      await reader.cancel()
    } catch {
      // fetch 已取消时 reader 也可能已关闭。
    } finally {
      reader.releaseLock()
    }
  }
}
