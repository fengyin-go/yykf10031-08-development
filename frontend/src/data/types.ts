/** 纯前端数据层的公共类型：与全栈版后端返回的结构保持一致，换回后端时页面不用改。 */

export type EntryRow = {
  id: number
  status: string
  pending: boolean
  abnormal: boolean
  [field: string]: string | number | boolean
}

export type ModuleMeta = {
  key: string
  name: string
  entity: string
  desc: string
  fields: string[]
  statuses: string[]
  actions: string[]
  actionTargets: Record<string, string>
  metrics: string[]
}

export type PageResult = {
  items: EntryRow[]
  total: number
  page: number
  size: number
}

export type ActionResult = {
  ok: boolean
  message: string
  entry?: Record<string, unknown> | null
}

/** 节目交接包节目单条目（导出时的快照）。 */
export type HandoverItem = {
  展演编号: number
  展演名称: string
  时段: string
  会场: string
  快照状态: string
}

/** 开演记录：调度员凭回执逐场确认后留下。 */
export type HandoverConfirmation = {
  id: number
  receipt_no: string
  festival_id: number
  节庆名称: string
  venue: string
  展演编号: number
  展演名称: string
  时段: string
  confirmed_at: string
}

/** 交接回执：节目单快照 + 当时已经确认的场次。 */
export type HandoverReceipt = {
  receipt_no: string
  festival_id: number
  节庆名称: string
  venue: string
  exported_at: string
  package_file: string
  items: HandoverItem[]
  confirmations: HandoverConfirmation[]
}

export type OverviewResult = {
  cards: { label: string; value: number }[]
  modules: { name: string; created: number; pending: number; abnormal: number }[]
}
