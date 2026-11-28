import { request } from './client'
import { moduleMeta } from '@/data/modules'
import type { ActionResult, EntryRow, HandoverReceipt, OverviewResult, PageResult } from '@/data/types'

export { moduleMeta }

export async function listEntries(
  key: string,
  filters: Record<string, string> = {},
): Promise<PageResult> {
  const query = new URLSearchParams(filters).toString()
  const response = await request(`/api/${key}?${query}`)
  if (!response.ok) throw new Error('业务数据读取失败')
  return await response.json()
}

export async function createEntry(
  key: string,
  values: Record<string, string>,
): Promise<ActionResult> {
  const response = await request(`/api/${key}`, {
    method: 'POST',
    body: JSON.stringify({ values }),
  })
  return await response.json()
}

export async function runAction(
  key: string,
  id: number,
  action: string,
): Promise<ActionResult> {
  const response = await request(`/api/${key}/${id}/actions`, {
    method: 'POST',
    body: JSON.stringify({ action }),
  })
  return await response.json()
}

export async function downloadEntries(
  key: string,
  filters: Record<string, string> = {},
): Promise<void> {
  const query = new URLSearchParams(filters).toString()
  const response = await request(`/api/${key}/export?${query}`)
  if (!response.ok) throw new Error('业务数据导出失败')
  const url = URL.createObjectURL(await response.blob())
  const anchor = document.createElement('a')
  anchor.href = url
  anchor.download = `${key}.csv`
  document.body.appendChild(anchor)
  anchor.click()
  document.body.removeChild(anchor)
  URL.revokeObjectURL(url)
}

export async function loadOverview(): Promise<OverviewResult> {
  const response = await request('/api/overview')
  if (!response.ok) throw new Error('运营概览读取失败')
  return await response.json()
}

// ── 节目交接包：民俗节庆按会场导出，展演组织凭回执逐场确认开演 ──

export async function exportHandover(festivalId: number, venue: string): Promise<ActionResult> {
  const response = await request(`/api/festival/${festivalId}/handover`, {
    method: 'POST',
    body: JSON.stringify({ venue }),
  })
  return await response.json()
}

export async function listHandoverReceipts(festivalId: number): Promise<HandoverReceipt[]> {
  const response = await request(`/api/festival/${festivalId}/handover`)
  if (!response.ok) throw new Error('交接回执读取失败')
  return await response.json()
}

export async function getHandoverReceipt(
  festivalId: number,
  venue: string,
): Promise<HandoverReceipt | null> {
  const query = new URLSearchParams({ venue }).toString()
  const response = await request(`/api/festival/${festivalId}/handover?${query}`)
  if (response.status === 404) return null
  if (!response.ok) throw new Error('交接回执读取失败')
  return await response.json()
}

export async function getHandoverByReceiptNo(receiptNo: string): Promise<HandoverReceipt | null> {
  const response = await request(`/api/handover/${encodeURIComponent(receiptNo)}`)
  if (response.status === 404) return null
  if (!response.ok) throw new Error('交接回执读取失败')
  return await response.json()
}

export async function downloadHandoverPackage(festivalId: number, venue: string): Promise<void> {
  const query = new URLSearchParams({ venue }).toString()
  const response = await request(`/api/festival/${festivalId}/handover/download?${query}`)
  if (!response.ok) throw new Error('节目包下载失败')
  const disposition = response.headers.get('Content-Disposition') ?? ''
  const match = /filename="?([^";]+)"?/.exec(disposition)
  const url = URL.createObjectURL(await response.blob())
  const anchor = document.createElement('a')
  anchor.href = url
  anchor.download = match?.[1] ?? `festival-${festivalId}-handover.csv`
  document.body.appendChild(anchor)
  anchor.click()
  document.body.removeChild(anchor)
  URL.revokeObjectURL(url)
}

export async function confirmStart(
  exhibitionId: number,
  receiptNo: string,
  slot?: string,
): Promise<ActionResult> {
  const response = await request(`/api/exhibition/${exhibitionId}/confirm-start`, {
    method: 'POST',
    body: JSON.stringify({ receipt_no: receiptNo, slot }),
  })
  return await response.json()
}
