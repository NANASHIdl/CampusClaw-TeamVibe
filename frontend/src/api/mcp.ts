/**
 * MCP 服务器管理与调用记录接口（教师）。
 *
 * 令牌只进不出：登记/修改时提交，列表只回 has_auth（MC-01）。
 */

import { request } from './client'

export interface McpServer {
  id: string
  name: string
  base_url: string
  connected: boolean
  has_auth: boolean
  last_error: string | null
  tool_count: number
  created_at: string
}

export interface McpServerInput {
  name: string
  base_url: string
  credential_ref?: string
}

export interface McpTool {
  name: string
  description: string
  input_schema: Record<string, unknown>
}

export interface McpToolCall {
  id: string
  tool_ref: string
  server_name: string
  tool_name: string
  status: 'ok' | 'rejected' | 'error'
  detail: string
  user_id: string
  session_id: string
  round: number
  created_at: string
}

export async function listMcpServers(): Promise<McpServer[]> {
  return request<McpServer[]>({ url: '/mcp/servers', method: 'get' })
}

export async function createMcpServer(input: McpServerInput): Promise<McpServer> {
  return request<McpServer>({ url: '/mcp/servers', method: 'post', data: input })
}

export async function updateMcpServer(id: string, input: McpServerInput): Promise<McpServer> {
  return request<McpServer>({ url: `/mcp/servers/${id}`, method: 'put', data: input })
}

export async function deleteMcpServer(id: string): Promise<{ id: string }> {
  return request<{ id: string }>({ url: `/mcp/servers/${id}`, method: 'delete' })
}

export async function connectMcpServer(id: string): Promise<McpServer> {
  return request<McpServer>({ url: `/mcp/servers/${id}/connect`, method: 'post' })
}

export async function disconnectMcpServer(id: string): Promise<McpServer> {
  return request<McpServer>({ url: `/mcp/servers/${id}/disconnect`, method: 'post' })
}

export async function listMcpTools(id: string): Promise<McpTool[]> {
  return request<McpTool[]>({ url: `/mcp/servers/${id}/tools`, method: 'get' })
}

export async function listMcpToolCalls(): Promise<McpToolCall[]> {
  return request<McpToolCall[]>({ url: '/mcp/tool-calls', method: 'get' })
}
