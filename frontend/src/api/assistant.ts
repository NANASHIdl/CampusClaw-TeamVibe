/**
 * 智能体、技能与会话接口。
 *
 * `class_id` 不在任何参数里——班级由服务端会话决定（AGENTS.md §1.2）。
 * 流式提问不走 axios（浏览器端无法读流），见 ./sse.ts。
 */

import { request } from './client'

export interface Agent {
  id: string
  name: string
  prompt: string
  enabled: boolean
  skill_ids: string[]
  material_ids: string[]
  created_at: string
}

export interface AgentInput {
  name: string
  prompt: string
  enabled: boolean
  skill_ids: string[]
  material_ids: string[]
}

export interface Skill {
  id: string
  name: string
  trigger: string
  subject: string
  tools: string[]
  description: string
  source: string
  enabled: boolean
  seed_key: string | null
  created_at: string
}

export interface SessionSummary {
  id: string
  agent_id: string
  title: string
  created_at: string
  updated_at: string
  closed_at: string | null
}

export interface Citation {
  n: number
  material_id: string
  chunk_index: number
  title: string
  snippet: string
}

export interface ToolCallEvent {
  ref: string
  status: 'ok' | 'rejected' | 'error'
  text: string
}

export interface ChatMessage {
  id: string
  role: 'user' | 'assistant'
  content: string
  citations: Citation[]
  skill_name: string | null
  prompt_version: number | null
  truncated: boolean
  created_at: string
  /** 仅本次流式应答携带（meta.tool_calls）；历史回放不含 */
  tool_calls?: ToolCallEvent[]
}

export interface SessionDetail extends SessionSummary {
  messages: ChatMessage[]
}

export async function listAgents(): Promise<Agent[]> {
  return request<Agent[]>({ url: '/agents', method: 'get' })
}

export async function createAgent(input: AgentInput): Promise<Agent> {
  return request<Agent>({ url: '/agents', method: 'post', data: input })
}

export async function updateAgent(id: string, input: AgentInput): Promise<Agent> {
  return request<Agent>({ url: `/agents/${id}`, method: 'put', data: input })
}

export async function listSkills(): Promise<Skill[]> {
  return request<Skill[]>({ url: '/skills', method: 'get' })
}

export async function createSkill(source: string): Promise<Skill> {
  return request<Skill>({ url: '/skills', method: 'post', data: { source } })
}

export async function updateSkill(id: string, source: string): Promise<Skill> {
  return request<Skill>({ url: `/skills/${id}`, method: 'put', data: { source } })
}

export async function deleteSkill(id: string): Promise<{ id: string }> {
  return request<{ id: string }>({ url: `/skills/${id}`, method: 'delete' })
}

export async function listSessions(): Promise<SessionSummary[]> {
  return request<SessionSummary[]>({ url: '/sessions', method: 'get' })
}

export async function createSession(agentId?: string): Promise<SessionSummary> {
  return request<SessionSummary>({
    url: '/sessions',
    method: 'post',
    data: agentId ? { agent_id: agentId } : {},
  })
}

export async function readSession(id: string): Promise<SessionDetail> {
  return request<SessionDetail>({ url: `/sessions/${id}`, method: 'get' })
}
