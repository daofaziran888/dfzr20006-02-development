<template>
  <section class="page" data-module="gas_retest">
    <header class="page-head">
      <div>
        <h2>瓦斯复测派单</h2>
        <p class="page-desc">
          按同点瓦斯与一氧化碳读数分别核定警情，派单交巡检计划排定，复测回执逐项核销并回写待复测清单。
        </p>
      </div>
      <div class="page-actions">
        <button class="btn" type="button" data-testid="reload-retest" @click="reload">刷新清单</button>
      </div>
    </header>

    <div class="stat-row">
      <article class="stat-card">
        <span class="stat-label">可派警情</span>
        <strong class="stat-value">{{ overview.candidates.length }}</strong>
      </article>
      <article class="stat-card">
        <span class="stat-label">待复测（未排定）</span>
        <strong class="stat-value">{{ overview.summary['待复测'] ?? 0 }}</strong>
      </article>
      <article class="stat-card">
        <span class="stat-label">已排定待回执</span>
        <strong class="stat-value">{{ overview.summary['已排定'] ?? 0 }}</strong>
      </article>
      <article class="stat-card">
        <span class="stat-label">已复测核销</span>
        <strong class="stat-value">{{ overview.summary['已复测'] ?? 0 }}</strong>
      </article>
    </div>

    <p v-if="message" class="page-foot" :class="{ 'error-text': hasError }">{{ message }}</p>

    <h3 class="section-title">一、超阈值警情核定（已确认记录，逐指标判断）</h3>
    <table class="data-table" data-testid="candidate-table">
      <thead>
        <tr>
          <th>监测记录</th>
          <th>监测位置</th>
          <th>监测时刻</th>
          <th>命中指标</th>
          <th>实测读数</th>
          <th>阈值</th>
          <th>告警级别</th>
          <th>派单操作</th>
        </tr>
      </thead>
      <tbody>
        <tr v-for="candidate in overview.candidates" :key="`${candidate.gas_id}-${candidate.indicator}`">
          <td>{{ candidate.登记编号 }}</td>
          <td>{{ candidate.监测位置 }}</td>
          <td>{{ formatTime(candidate.监测时刻) }}</td>
          <td>{{ candidate.indicator }}</td>
          <td>{{ candidate.reading_text }}{{ candidate.unit }}</td>
          <td>{{ candidate.threshold }}{{ candidate.unit }}</td>
          <td>{{ levelText(candidate.alert_level) }}</td>
          <td class="row-actions">
            <button
              v-if="!candidate.dispatched"
              class="link"
              type="button"
              :data-testid="`dispatch-${candidate.gas_id}-${candidate.indicator}`"
              @click="onDispatch(candidate)"
            >
              派复测
            </button>
            <span v-else class="muted-text">已派单</span>
          </td>
        </tr>
        <tr v-if="!overview.candidates.length">
          <td colspan="8" class="empty-state">暂无已确认且超阈值的监测警情</td>
        </tr>
      </tbody>
    </table>

    <h3 class="section-title">二、瓦斯监测待复测清单（派单 → 排定 → 回执核销）</h3>
    <form class="filter-bar" @submit.prevent="reload">
      <label class="filter-item">
        <span>监测位置</span>
        <input v-model="locationFilter" data-testid="retest-location-filter" placeholder="按监测位置检索" />
      </label>
      <button class="btn" type="submit">查询</button>
    </form>
    <table class="data-table" data-testid="order-table">
      <thead>
        <tr>
          <th>派单号</th>
          <th>监测位置</th>
          <th>指标</th>
          <th>监测时刻（依据）</th>
          <th>派单依据读数</th>
          <th>状态</th>
          <th>巡检计划</th>
          <th>复测实测值</th>
          <th>复测结论</th>
          <th>操作</th>
        </tr>
      </thead>
      <tbody>
        <tr v-for="order in overview.orders" :key="order.id" :data-status="order.status">
          <td>{{ order.id }}</td>
          <td>{{ order.监测位置 }}</td>
          <td>{{ order.indicator }}</td>
          <td>{{ formatTime(order.监测时刻) }}</td>
          <td>{{ order.basis_reading }}{{ order.unit }}</td>
          <td><span class="status-badge" :class="`status-${order.status}`">{{ order.status }}</span></td>
          <td>{{ order.plan_id ?? '—' }}</td>
          <td>{{ order.retest_reading ?? '—' }}</td>
          <td>{{ order.retest_conclusion ?? '—' }}</td>
          <td class="row-actions">
            <button
              v-if="order.status !== '已复测'"
              class="link"
              type="button"
              :data-testid="`schedule-${order.id}`"
              @click="openSchedule(order)"
            >
              排定复测
            </button>
            <button
              v-if="order.status === '已排定'"
              class="link"
              type="button"
              :data-testid="`receipt-${order.id}`"
              @click="openReceipt(order)"
            >
              回填回执
            </button>
            <span v-if="order.status === '已复测'" class="muted-text">已归档</span>
          </td>
        </tr>
        <tr v-if="!overview.orders.length">
          <td colspan="10" class="empty-state">暂无复测派单，先在上方对超阈值警情派单</td>
        </tr>
      </tbody>
    </table>

    <!-- 排定弹窗：可勾选多张派单进入同一次复测 -->
    <div v-if="showSchedule" class="modal-backdrop" data-testid="schedule-modal">
      <form class="modal" @submit.prevent="submitSchedule">
        <h3>排定复测到巡检计划</h3>
        <p class="page-desc">同一次复测可挂多个预警项；已复测项会被自动跳过。</p>
        <label class="create-field">
          <span>巡检计划</span>
          <select v-model="schedulePlanId" data-testid="schedule-plan-select" required>
            <option value="" disabled>请选择巡检计划</option>
            <option v-for="plan in plans" :key="String(plan.id)" :value="Number(plan.id)">
              {{ plan.id }}｜{{ plan.巡检区域 }}（{{ plan.status }}）
            </option>
          </select>
        </label>
        <div class="create-field">
          <span>纳入本次复测的派单</span>
          <label v-for="order in schedulableOrders" :key="order.id" class="check-line">
            <input v-model="selectedOrderIds" type="checkbox" :value="order.id" />
            {{ order.id }}｜{{ order.监测位置 }}｜{{ order.indicator }}｜{{ order.status }}
          </label>
        </div>
        <div class="page-actions">
          <button class="btn" type="button" @click="showSchedule = false">取消</button>
          <button class="btn primary" data-testid="submit-schedule" type="submit" :disabled="!selectedOrderIds.length || !schedulePlanId">
            确认排定
          </button>
        </div>
      </form>
    </div>

    <!-- 回执弹窗：按计划下待核指标逐项填写，缺项保留待核 -->
    <div v-if="showReceipt" class="modal-backdrop" data-testid="receipt-modal">
      <form class="modal" @submit.prevent="submitReceipt">
        <h3>回填复测实测回执（巡检计划 {{ receiptPlanId }}）</h3>
        <p class="page-desc">只填写本次实测的指标，缺实测回执的指标继续保留待核，下一班办理。</p>
        <label v-for="order in receiptOrders" :key="order.id" class="create-field">
          <span>{{ order.indicator }}实测值（{{ order.unit }}）｜派单 {{ order.id }}｜依据 {{ order.basis_reading }}{{ order.unit }}</span>
          <input
            v-model="receiptValues[order.indicator]"
            :data-testid="`receipt-input-${order.indicator}`"
            :placeholder="`填写${order.indicator}实测值，留空表示本次未测`"
          />
        </label>
        <div class="page-actions">
          <button class="btn" type="button" @click="showReceipt = false">取消</button>
          <button class="btn primary" data-testid="submit-receipt" type="submit">提交回执</button>
        </div>
      </form>
    </div>

    <footer class="page-foot">
      <span>待办合计 {{ overview.summary['待办合计'] ?? 0 }} 项，已复测 {{ overview.summary['已复测'] ?? 0 }} 项</span>
    </footer>
  </section>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'

import { listEntries } from '@/api/backend-service'
import {
  dispatchRetest,
  fetchRetestOverview,
  scheduleRetest,
  submitRetestReceipt,
  type RetestCandidate,
  type RetestOrder,
  type RetestOverview,
} from '@/api/retest'
import type { EntryRow } from '@/data/types'

const emptyOverview: RetestOverview = { candidates: [], orders: [], summary: {} }
const overview = ref<RetestOverview>(emptyOverview)
const plans = ref<EntryRow[]>([])
const locationFilter = ref('')
const message = ref('')
const hasError = ref(false)

const showSchedule = ref(false)
const schedulePlanId = ref<number | null>(null)
const selectedOrderIds = ref<number[]>([])
const schedulableOrders = ref<RetestOrder[]>([])

const showReceipt = ref(false)
const receiptPlanId = ref<number | null>(null)
const receiptOrders = ref<RetestOrder[]>([])
const receiptValues = ref<Record<string, string>>({})

const levelTextMap: Record<string, string> = {
  emergency: '紧急停产',
  alert: '瓦斯预警',
  co_alert: '一氧化碳报警',
}

function levelText(level: string): string {
  return levelTextMap[level] ?? level
}

function formatTime(value: string): string {
  return value ? value.replace('T', ' ') : value
}

function notify(text: string, error = false): void {
  message.value = text
  hasError.value = error
}

async function reload(): Promise<void> {
  try {
    overview.value = await fetchRetestOverview(locationFilter.value.trim())
    const page = await listEntries('inspect_plan', {})
    plans.value = page.items
  } catch (error) {
    notify(error instanceof Error ? error.message : '待复测清单读取失败', true)
  }
}

async function onDispatch(candidate: RetestCandidate): Promise<void> {
  try {
    const result = await dispatchRetest(candidate.gas_id, candidate.indicator)
    notify(result.message, !result.ok)
    await reload()
  } catch (error) {
    notify(error instanceof Error ? error.message : '派单失败', true)
  }
}

function openSchedule(order: RetestOrder): void {
  // 默认勾选当前派单，并列出所有未核销派单供同次复测合并
  schedulableOrders.value = overview.value.orders.filter((item) => item.status !== '已复测')
  selectedOrderIds.value = [order.id]
  schedulePlanId.value = order.plan_id ?? null
  showSchedule.value = true
}

async function submitSchedule(): Promise<void> {
  if (!schedulePlanId.value || !selectedOrderIds.value.length) return
  try {
    const result = await scheduleRetest(selectedOrderIds.value, schedulePlanId.value)
    notify(result.message, !result.ok)
    showSchedule.value = false
    await reload()
  } catch (error) {
    notify(error instanceof Error ? error.message : '排定失败', true)
  }
}

function openReceipt(order: RetestOrder): void {
  if (!order.plan_id) return
  receiptPlanId.value = order.plan_id
  // 同计划下所有仍待核的派单都可在本次回执中按指标填写
  receiptOrders.value = overview.value.orders.filter(
    (item) => item.plan_id === order.plan_id && item.status !== '已复测',
  )
  receiptValues.value = Object.fromEntries(receiptOrders.value.map((item) => [item.indicator, '']))
  showReceipt.value = true
}

const filledReadings = computed<Record<string, string>>(() => {
  const readings: Record<string, string> = {}
  for (const [indicator, value] of Object.entries(receiptValues.value)) {
    const text = value.trim()
    if (text) readings[indicator] = text
  }
  return readings
})

async function submitReceipt(): Promise<void> {
  if (!receiptPlanId.value) return
  if (!Object.keys(filledReadings.value).length) {
    notify('至少填写一项实测值，未测指标请留空', true)
    return
  }
  try {
    const result = await submitRetestReceipt(receiptPlanId.value, filledReadings.value)
    notify(result.message, !result.ok)
    if (result.ok) {
      showReceipt.value = false
      await reload()
    }
  } catch (error) {
    notify(error instanceof Error ? error.message : '回执提交失败', true)
  }
}

onMounted(reload)
</script>

<style scoped>
.section-title {
  margin: 18px 0 8px;
  font-size: 15px;
}
.status-badge {
  display: inline-block;
  padding: 2px 8px;
  border-radius: 10px;
  font-size: 12px;
  color: #fff;
}
.status-待复测 {
  background: #94a3b8;
}
.status-已排定 {
  background: #3b82f6;
}
.status-已复测 {
  background: #22c55e;
}
.muted-text {
  color: var(--muted);
  font-size: 12px;
}
.check-line {
  display: flex;
  align-items: center;
  gap: 6px;
  font-size: 13px;
  margin-bottom: 6px;
}
</style>
