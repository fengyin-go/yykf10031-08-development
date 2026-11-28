<template>
  <section class="page" :data-module="meta.key">
    <header class="page-head">
      <div>
        <h2>{{ meta.name }}</h2>
        <p class="page-desc">{{ meta.desc }}</p>
      </div>
      <div class="page-actions">
        <button class="btn primary" data-testid="open-create" type="button" @click="openCreate">
          登记{{ meta.entity }}
        </button>
        <button class="btn" data-testid="export" type="button" @click="exportRows">
          导出{{ meta.name }}清单
        </button>
      </div>
    </header>

    <div class="stat-row">
      <article v-for="item in stats" :key="item.label" class="stat-card">
        <span class="stat-label">{{ item.label }}</span>
        <strong class="stat-value">{{ item.value }}</strong>
      </article>
    </div>

    <p class="status-legend">
      <span v-for="item in statusSummary" :key="item.status" class="legend-item">
        {{ item.status }}：{{ item.count }}
      </span>
    </p>

    <form class="filter-bar" @submit.prevent="reload">
      <label v-for="field in filterFields" :key="field" class="filter-item">
        <span>{{ field }}</span>
        <input v-model="filters[field]" :data-testid="`filter-${field}`" :placeholder="`按${field}检索`" />
      </label>
      <button class="btn" data-testid="query" type="submit">查询</button>
      <button class="btn ghost" data-testid="reset" type="button" @click="resetFilters">重置条件</button>
    </form>

    <!-- 跨模块联动面板：按模块显示关联业务信息 -->
    <div v-if="crossModuleInfo.show" class="cross-module-panel">
      <h4>{{ crossModuleInfo.title }}</h4>
      <ul class="cross-module-list">
        <li v-for="item in crossModuleInfo.items" :key="item.key" class="cross-module-item">
          <span class="cm-label">{{ item.label }}：</span>
          <span :class="{ 'cm-warn': item.warning }">{{ item.value }}</span>
        </li>
      </ul>
    </div>

    <!-- 展演调度交接：调度员持交接回执，按收到的节目逐场确认开演 -->
    <div v-if="props.moduleKey === 'exhibition'" class="handover-panel" data-testid="confirm-panel">
      <h4>展演调度交接</h4>
      <div class="handover-toolbar">
        <label class="handover-field">
          <span>交接回执编号</span>
          <input
            v-model="confirmReceiptNo"
            data-testid="confirm-receipt-input"
            placeholder="如 JJ006-0001"
            @keyup.enter="loadConfirmReceipt"
          />
        </label>
        <button class="btn" data-testid="confirm-receipt-load" type="button" :disabled="confirmBusy" @click="loadConfirmReceipt">
          查询回执
        </button>
      </div>
      <div v-if="confirmReceipt" class="handover-receipt" data-testid="confirm-receipt">
        <p class="handover-meta">
          回执 {{ confirmReceipt.receipt_no }} ｜ {{ confirmReceipt.节庆名称 }} ｜ 会场：{{ confirmReceipt.venue }} ｜ 导出于 {{ confirmReceipt.exported_at }}
        </p>
        <table class="data-table">
          <thead>
            <tr>
              <th>展演编号</th>
              <th>展演名称</th>
              <th>时段</th>
              <th>快照状态</th>
              <th>开演确认</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="item in confirmReceipt.items" :key="item.展演编号" :data-testid="`confirm-item-${item.展演编号}`">
              <td>{{ item.展演编号 }}</td>
              <td>{{ item.展演名称 }}</td>
              <td>{{ item.时段 }}</td>
              <td>{{ item.快照状态 }}</td>
              <td>
                <span v-if="confirmedMap.has(item.展演编号)" class="confirm-done">
                  已确认开演 {{ confirmedMap.get(item.展演编号) }}
                </span>
                <button
                  v-else
                  class="link"
                  type="button"
                  :data-testid="`confirm-start-${item.展演编号}`"
                  :disabled="confirmBusy"
                  @click="confirmItem(item)"
                >
                  确认开演
                </button>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
      <p v-if="confirmMessage" class="handover-message" data-testid="confirm-message">{{ confirmMessage }}</p>
    </div>

    <table class="data-table">
      <thead>
        <tr>
          <th v-for="column in meta.fields" :key="column">{{ column }}</th>
          <th>当前状态</th>
          <th>可执行动作</th>
        </tr>
      </thead>
      <tbody>
        <tr v-for="row in rows" :key="String(row.id)" :data-testid="`row-${row.id}`" :data-status="String(row.status)">
          <td v-for="column in meta.fields" :key="column">{{ row[column] ?? '—' }}</td>
          <td>{{ row.status }}</td>
          <td class="row-actions">
            <button
              v-for="action in meta.actions"
              :key="action"
              class="link"
              type="button"
              :data-testid="`action-${row.id}-${action}`"
              @click="runAction(action, row)"
            >
              {{ action }}
            </button>
            <button
              v-if="props.moduleKey === 'festival'"
              class="link"
              type="button"
              :data-testid="`handover-${row.id}`"
              @click="openHandover(row)"
            >
              节目交接
            </button>
          </td>
        </tr>
        <tr v-if="!rows.length">
          <td :colspan="meta.fields.length + 2" class="empty-state">
            暂无{{ meta.name }}数据，可先登记{{ meta.entity }}
          </td>
        </tr>
      </tbody>
    </table>

    <div v-if="showCreate" class="modal-backdrop" data-testid="create-modal">
      <form class="modal" @submit.prevent="submitCreate">
        <h3>登记{{ meta.entity }}</h3>
        <label v-for="field in meta.fields" :key="field" class="create-field">
          <span>{{ field }}</span>
          <input v-model="createValues[field]" :data-testid="`create-${field}`" required />
        </label>
        <div class="page-actions">
          <button class="btn" type="button" @click="showCreate = false">取消</button>
          <button class="btn primary" data-testid="submit-create" type="submit" :disabled="creating">
            {{ creating ? '提交中…' : '确认登记' }}
          </button>
        </div>
      </form>
    </div>

    <!-- 节目交接包：按会场导出节目单，交给展演调度 -->
    <div v-if="handoverFestival" class="modal-backdrop" data-testid="handover-modal">
      <div class="modal">
        <h3>节目交接包 — {{ handoverFestival['节庆名称'] }}</h3>
        <p class="handover-meta">当前状态：{{ handoverFestival.status }}（公开发布后才能导出交接包）</p>

        <div v-if="handoverReceipts.length" class="handover-existing">
          <span>已发出的交接包：</span>
          <button
            v-for="receipt in handoverReceipts"
            :key="receipt.receipt_no"
            class="link"
            type="button"
            :data-testid="`handover-existing-${receipt.receipt_no}`"
            @click="viewHandoverReceipt(receipt)"
          >
            {{ receipt.receipt_no }}（{{ receipt.venue }}）
          </button>
        </div>

        <div class="handover-toolbar">
          <label class="handover-field">
            <span>会场</span>
            <input v-model="handoverVenue" data-testid="handover-venue" placeholder="按会场导出，如 武陵主会场" />
          </label>
          <button class="btn primary" data-testid="handover-export" type="button" :disabled="handoverBusy" @click="submitHandoverExport">
            导出并交接
          </button>
          <button class="btn" data-testid="handover-query" type="button" :disabled="handoverBusy" @click="queryHandoverReceipt">
            查询回执
          </button>
        </div>

        <div v-if="handoverReceipt" class="handover-receipt" data-testid="handover-receipt">
          <p class="handover-meta">
            回执 {{ handoverReceipt.receipt_no }} ｜ 会场：{{ handoverReceipt.venue }} ｜ 导出于 {{ handoverReceipt.exported_at }}
          </p>
          <table class="data-table">
            <thead>
              <tr>
                <th>展演编号</th>
                <th>展演名称</th>
                <th>时段</th>
                <th>快照状态</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="item in handoverReceipt.items" :key="item.展演编号">
                <td>{{ item.展演编号 }}</td>
                <td>{{ item.展演名称 }}</td>
                <td>{{ item.时段 }}</td>
                <td>{{ item.快照状态 }}</td>
              </tr>
            </tbody>
          </table>
          <p class="handover-meta" data-testid="handover-confirmed">
            已确认场次：{{
              handoverReceipt.confirmations.length
                ? handoverReceipt.confirmations.map((c) => `${c.展演名称}（${c.时段}）`).join('、')
                : '暂无'
            }}
          </p>
          <button class="btn" data-testid="handover-download" type="button" @click="downloadHandover">
            下载节目包原文件
          </button>
        </div>

        <p v-if="handoverMessage" class="handover-message" data-testid="handover-message">{{ handoverMessage }}</p>

        <div class="page-actions">
          <button class="btn" data-testid="handover-close" type="button" @click="closeHandover">关闭</button>
        </div>
      </div>
    </div>

    <footer class="page-foot">
      <span>共 {{ total }} 条{{ meta.name }}记录</span>
      <span v-if="errorMessage" class="error-text">{{ errorMessage }}</span>
    </footer>
  </section>
</template>

<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'

import {
  confirmStart,
  createEntry,
  downloadEntries,
  downloadHandoverPackage,
  exportHandover,
  getHandoverByReceiptNo,
  getHandoverReceipt,
  listEntries,
  listHandoverReceipts,
  moduleMeta,
  runAction as applyAction,
} from '@/api/backend-service'
import type { EntryRow, HandoverItem, HandoverReceipt } from '@/data/types'

const props = defineProps<{ moduleKey: string }>()
const meta = computed(() => moduleMeta(props.moduleKey))
const rows = ref<EntryRow[]>([])
const total = ref(0)
const errorMessage = ref('')
const filters = ref<Record<string, string>>({})
const filterFields = computed(() => meta.value.fields.slice(0, 3))
const showCreate = ref(false)
const creating = ref(false)
const createValues = ref<Record<string, string>>({})
const stats = computed(() => [
  { label: meta.value.metrics[0], value: total.value },
  { label: meta.value.metrics[1], value: rows.value.filter((row) => row.status === meta.value.statuses[1]).length },
  {
    label: meta.value.metrics[2],
    value: rows.value.filter((row) => row.status === meta.value.statuses[meta.value.statuses.length - 1]).length,
  },
])
const statusSummary = computed(() =>
  meta.value.statuses.map((status) => ({
    status,
    count: rows.value.filter((row) => String(row.status) === status).length,
  })),
)

// 跨模块联动数据
const crossInheritorRows = ref<EntryRow[]>([])
const crossMediaRows = ref<EntryRow[]>([])

const crossModuleInfo = computed(() => {
  // 评估模块：显示关联传承人审批状态
  if (props.moduleKey === 'evaluation') {
    const inheritors = crossInheritorRows.value
    const items = inheritors.length > 0
      ? inheritors.map((r: EntryRow) => ({
          key: String(r.id),
          label: `${r['姓名'] || '—'}（${r['传承项目'] || '—'}）`,
          value: `${r.status || '—'} | ${r['传承状态'] || '—'}`,
          warning: String(r.status || '').includes('待审核') || String(r.status || '').includes('草稿'),
        }))
      : [{ key: 'none', label: '关联传承人', value: '暂无数据', warning: false }]
    return { show: true, title: '关联传承人审批状态', items }
  }

  // 展演模块：显示关联媒体报道统计
  if (props.moduleKey === 'exhibition') {
    const media = crossMediaRows.value
    const total = media.length
    const published = media.filter((r: EntryRow) => String(r.status) === '已收录').length
    const pending = media.filter((r: EntryRow) => String(r.status) === '待审核').length
    return {
      show: true,
      title: '关联媒体报道统计',
      items: [
        { key: 'total', label: '报道总数', value: String(total), warning: false },
        { key: 'published', label: '已收录', value: String(published), warning: false },
        { key: 'pending', label: '待审核', value: String(pending), warning: pending > 0 },
      ],
    }
  }

  return { show: false, title: '', items: [] }
})

// ── 节目交接包（民俗节庆按会场导出） ──
const handoverFestival = ref<EntryRow | null>(null)
const handoverVenue = ref('')
const handoverReceipt = ref<HandoverReceipt | null>(null)
const handoverReceipts = ref<HandoverReceipt[]>([])
const handoverMessage = ref('')
const handoverBusy = ref(false)

async function openHandover(row: EntryRow) {
  handoverFestival.value = row
  handoverVenue.value = ''
  handoverReceipt.value = null
  handoverMessage.value = ''
  handoverBusy.value = true
  try {
    handoverReceipts.value = await listHandoverReceipts(Number(row.id))
  } catch {
    handoverReceipts.value = []
  } finally {
    handoverBusy.value = false
  }
}

function closeHandover() {
  handoverFestival.value = null
}

function viewHandoverReceipt(receipt: HandoverReceipt) {
  handoverReceipt.value = receipt
  handoverVenue.value = receipt.venue
  handoverMessage.value = ''
}

async function submitHandoverExport() {
  if (!handoverFestival.value) return
  handoverBusy.value = true
  handoverMessage.value = ''
  try {
    const festivalId = Number(handoverFestival.value.id)
    const result = await exportHandover(festivalId, handoverVenue.value)
    handoverMessage.value = result.message
    const receipt = (result.entry?.receipt ?? null) as HandoverReceipt | null
    if (result.ok && receipt) {
      handoverReceipt.value = receipt
      handoverReceipts.value = await listHandoverReceipts(festivalId)
    }
  } catch (error) {
    handoverMessage.value = error instanceof Error ? error.message : '导出失败'
  } finally {
    handoverBusy.value = false
  }
}

async function queryHandoverReceipt() {
  if (!handoverFestival.value) return
  handoverBusy.value = true
  handoverMessage.value = ''
  try {
    const festivalId = Number(handoverFestival.value.id)
    const receipt = await getHandoverReceipt(festivalId, handoverVenue.value)
    handoverReceipt.value = receipt
    handoverMessage.value = receipt
      ? `已找到原交接回执 ${receipt.receipt_no}`
      : `会场「${handoverVenue.value}」还没有交接回执`
  } catch (error) {
    handoverMessage.value = error instanceof Error ? error.message : '查询失败'
  } finally {
    handoverBusy.value = false
  }
}

async function downloadHandover() {
  if (!handoverFestival.value || !handoverReceipt.value) return
  handoverMessage.value = ''
  try {
    await downloadHandoverPackage(Number(handoverFestival.value.id), handoverReceipt.value.venue)
  } catch (error) {
    handoverMessage.value = error instanceof Error ? error.message : '节目包下载失败'
  }
}

// ── 展演调度交接（凭交接回执逐场确认开演） ──
const CONFIRM_STORAGE_KEY = 'exhibition-handover-receipt'
const confirmReceiptNo = ref('')
const confirmReceipt = ref<HandoverReceipt | null>(null)
const confirmMessage = ref('')
const confirmBusy = ref(false)

const confirmedMap = computed(() => {
  const map = new Map<number, string>()
  for (const record of confirmReceipt.value?.confirmations ?? []) {
    map.set(record.展演编号, record.confirmed_at)
  }
  return map
})

async function loadConfirmReceipt() {
  const receiptNo = confirmReceiptNo.value.trim()
  if (!receiptNo) {
    confirmReceipt.value = null
    confirmMessage.value = '请输入交接回执编号'
    return
  }
  confirmBusy.value = true
  confirmMessage.value = ''
  try {
    const receipt = await getHandoverByReceiptNo(receiptNo)
    confirmReceipt.value = receipt
    if (receipt) {
      localStorage.setItem(CONFIRM_STORAGE_KEY, receiptNo)
      confirmMessage.value = `已加载交接回执 ${receipt.receipt_no}（${receipt.节庆名称} · ${receipt.venue}）`
    } else {
      confirmMessage.value = `交接回执「${receiptNo}」不存在`
    }
  } catch (error) {
    confirmMessage.value = error instanceof Error ? error.message : '回执读取失败'
  } finally {
    confirmBusy.value = false
  }
}

async function confirmItem(item: HandoverItem) {
  if (!confirmReceipt.value) return
  confirmBusy.value = true
  confirmMessage.value = ''
  try {
    const receiptNo = confirmReceipt.value.receipt_no
    const result = await confirmStart(item.展演编号, receiptNo, item.时段)
    confirmMessage.value = result.message
    const receipt = await getHandoverByReceiptNo(receiptNo)
    if (receipt) confirmReceipt.value = receipt
  } catch (error) {
    confirmMessage.value = error instanceof Error ? error.message : '确认开演失败'
  } finally {
    confirmBusy.value = false
  }
}

// 监听模块切换，加载跨模块数据
watch(
  () => props.moduleKey,
  async (newKey: string) => {
    crossInheritorRows.value = []
    crossMediaRows.value = []
    filters.value = {}
    await reload()
    if (newKey === 'evaluation') {
      try {
        const result = await listEntries('inheritor', {})
        crossInheritorRows.value = result.items
      } catch { /* 静默失败 */ }
    } else if (newKey === 'exhibition') {
      // 退出交接页面返回后仍能查原回执
      if (!confirmReceipt.value) {
        const saved = localStorage.getItem(CONFIRM_STORAGE_KEY)
        if (saved) {
          confirmReceiptNo.value = saved
          await loadConfirmReceipt()
        }
      }
      try {
        const result = await listEntries('media_coverage', {})
        crossMediaRows.value = result.items
      } catch { /* 静默失败 */ }
    }
  },
  { immediate: true },
)

function resetFilters() {
  filters.value = {}
  void reload()
}

async function exportRows() {
  errorMessage.value = ''
  try {
    await downloadEntries(meta.value.key, filters.value)
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '导出失败'
  }
}

function openCreate() {
  createValues.value = Object.fromEntries(meta.value.fields.map((field) => [field, '']))
  errorMessage.value = ''
  showCreate.value = true
}

async function submitCreate() {
  creating.value = true
  errorMessage.value = ''
  try {
    const result = await createEntry(meta.value.key, createValues.value)
    if (!result.ok) throw new Error(result.message)
    showCreate.value = false
    await reload()
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '登记失败'
  } finally {
    creating.value = false
  }
}

async function runAction(action: string, row: EntryRow) {
  errorMessage.value = ''
  try {
    const result = await applyAction(meta.value.key, Number(row.id), action)
    if (!result.ok) throw new Error(result.message)
    await reload()
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '操作失败'
  }
}

async function reload() {
  errorMessage.value = ''
  try {
    const payload = await listEntries(meta.value.key, filters.value)
    rows.value = payload.items
    total.value = payload.total
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '业务列表读取失败'
  }
}

onMounted(reload)
</script>
