/** 瓦斯/一氧化碳复测派单流程接口：派单 → 巡检计划排定 → 回执核销 → 待复测清单。 */
import { request } from './client'

export type RetestCandidate = {
  gas_id: number
  登记编号: string
  监测位置: string
  监测时刻: string
  indicator: string
  alert_level: string
  reading: number
  reading_text: string
  threshold: number
  unit: string
  dispatched: boolean
}

export type RetestOrder = {
  id: number
  gas_id: number
  indicator: string
  登记编号: string
  监测位置: string
  监测时刻: string
  alert_level: string
  basis_reading: string
  basis_threshold: number
  unit: string
  status: string
  plan_id: number | null
  inspect_log_id: number | null
  retest_reading: string | null
  retest_conclusion: string | null
  completed_at: string | null
  dispatch_note: string
}

export type RetestOverview = {
  candidates: RetestCandidate[]
  orders: RetestOrder[]
  summary: Record<string, number>
}

export type RetestActionResult = {
  ok: boolean
  message: string
  order?: RetestOrder
  plan?: Record<string, unknown>
  linked?: number[]
  skipped?: { id: number; reason: string }[]
  missing?: number[]
  inspect_log?: Record<string, unknown>
  completed?: { id: number; gas_id: number; indicator: string; retest_reading: string }[]
  remaining?: { id: number; gas_id: number; indicator: string; status: string }[]
}

async function postJson(path: string, body: unknown): Promise<RetestActionResult> {
  const response = await request(path, { method: 'POST', body: JSON.stringify(body) })
  if (!response.ok) throw new Error(`接口返回 ${response.status}，操作未生效`)
  return (await response.json()) as RetestActionResult
}

export async function fetchRetestOverview(location = ''): Promise<RetestOverview> {
  const query = location ? `?location=${encodeURIComponent(location)}` : ''
  const response = await request(`/api/cross/gas-retest/overview${query}`)
  if (!response.ok) throw new Error('待复测清单读取失败')
  return (await response.json()) as RetestOverview
}

export function dispatchRetest(gasId: number, indicator: string): Promise<RetestActionResult> {
  return postJson('/api/cross/gas-retest/dispatch', { gas_id: gasId, indicator })
}

export function scheduleRetest(orderIds: number[], planId: number): Promise<RetestActionResult> {
  return postJson('/api/cross/gas-retest/schedule', { order_ids: orderIds, plan_id: planId })
}

export function submitRetestReceipt(
  planId: number,
  readings: Record<string, string>,
): Promise<RetestActionResult> {
  return postJson('/api/cross/gas-retest/receipt', { plan_id: planId, readings })
}
