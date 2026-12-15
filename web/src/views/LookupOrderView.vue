<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { http } from '@/api/client'
import { formatTime, formatYuan, stateLabel, type OrderBrief, type OrderDetail } from '@/api/types'
import EmptyState from '@/components/EmptyState.vue'
import StatusBadge from '@/components/StatusBadge.vue'
import TrackMap from '@/components/TrackMap.vue'
import Trajectory from '@/components/Trajectory.vue'

type Tab = 'transit' | 'pending' | 'done' | 'all'

const TAB_STATES: Record<Exclude<Tab, 'all'>, ReadonlySet<string>> = {
  transit: new Set(['SENDING', 'DELIVERING']),
  pending: new Set(['WAITING', 'AWAITING_RECEIPT', 'APPROVED', 'REJECTED']),
  done: new Set(['RECEIVED', 'REFUSED', 'CANCELLED'])
}

const q = ref('')
const tab = ref<Tab>('all')
const orders = ref<OrderBrief[]>([])
const detail = ref<OrderDetail | null>(null)
const loading = ref(false)
const detailLoading = ref(false)
const error = ref('')
const detailCache = new Map<string, OrderDetail>()

const visibleOrders = computed(() => {
  if (tab.value === 'all') return orders.value
  const allowed = TAB_STATES[tab.value]
  return orders.value.filter((order) => allowed.has(order.state))
})

function isFullOrderNo(value: string): boolean {
  return /^LD\d{8}[0-9a-fA-F]{12}$/.test(value)
}

function remember(order: OrderDetail) {
  detailCache.set(order.orderNo, order)
}

function toBrief(order: OrderDetail): OrderBrief {
  return {
    orderNo: order.orderNo,
    state: order.state,
    fromStation: order.fromStation?.name ?? null,
    toStation: order.toStation?.name ?? null,
    createTime: order.events?.createdAt ?? '',
    quotedPrice: order.quotedPrice,
    price: order.price,
    priceConfirmed: order.priceConfirmed
  }
}

async function loadExact(orderNo: string): Promise<OrderDetail | null> {
  try {
    const found = await http.get<OrderDetail>(`/admin/orders/${encodeURIComponent(orderNo)}`)
    remember(found)
    return found
  } catch {
    return null
  }
}

async function loadList(query: string) {
  loading.value = true
  error.value = ''
  try {
    const path = query ? `/admin/orders?q=${encodeURIComponent(query)}` : '/admin/orders'
    const found = await http.get<OrderBrief[]>(path)
    if (query && found.length === 0 && isFullOrderNo(query)) {
      const exact = await loadExact(query)
      if (exact) {
        orders.value = [toBrief(exact)]
        detail.value = exact
        tab.value = 'all'
        return
      }
    }
    orders.value = found
    if (detail.value && !found.some((order) => order.orderNo === detail.value?.orderNo)) {
      detail.value = null
    }
  } catch (e) {
    error.value = e instanceof Error ? e.message : '查询失败'
  } finally {
    loading.value = false
  }
}

function search() {
  if (loading.value) return
  void loadList(q.value.trim())
}

async function open(orderNo: string) {
  const no = orderNo.trim()
  if (!no || detailLoading.value) return
  error.value = ''
  const cached = detailCache.get(no)
  if (cached && detail.value?.orderNo !== no) detail.value = cached
  detailLoading.value = true
  try {
    const found = await http.get<OrderDetail>(`/admin/orders/${encodeURIComponent(no)}`)
    remember(found)
    detail.value = found
  } catch (e) {
    if (detail.value?.orderNo !== no) {
      error.value = e instanceof Error ? e.message : '查询失败'
    }
  } finally {
    detailLoading.value = false
  }
}

onMounted(() => {
  void loadList('')
})
</script>

<template>
  <section class="sf-page">
    <header class="page-head">
      <div>
        <p class="page-index">02 / 03 · 查单</p>
        <h1>查单</h1>
        <p>查看订单列表，按在途、待处理或已完成筛选，也可按运单号、手机号或姓名查询。</p>
      </div>
    </header>

    <div class="workspace">
      <div class="pane-list lookup-pane">
        <form class="filters" @submit.prevent="search">
          <label class="hint" for="order-q">查询</label>
          <input id="order-q" v-model="q" placeholder="运单号 / 手机号 / 姓名" />
          <button class="small" type="submit" :disabled="loading">{{ loading ? '查询中…' : '查询' }}</button>
        </form>

        <div class="tabs" role="tablist">
          <button type="button" :class="{ 'is-on': tab === 'transit' }" @click="tab = 'transit'">在途</button>
          <button type="button" :class="{ 'is-on': tab === 'pending' }" @click="tab = 'pending'">待处理</button>
          <button type="button" :class="{ 'is-on': tab === 'done' }" @click="tab = 'done'">已完成</button>
          <button type="button" :class="{ 'is-on': tab === 'all' }" @click="tab = 'all'">全部</button>
        </div>

        <p v-if="error" class="error" role="alert">{{ error }}</p>
        <p v-if="loading && orders.length === 0" class="hint" style="margin-top: 20px">正在读取订单…</p>

        <div v-else-if="visibleOrders.length === 0" class="pane-empty">
          <EmptyState
            :title="orders.length === 0 ? '没有符合条件的订单' : '这个分类下没有订单'"
            :hint="orders.length === 0 ? '可以按运单号、寄收件人手机号或姓名再查一次。' : '切换上方分类，或查看「全部」。'"
          />
        </div>

        <div v-else class="list lookup-list">
          <article
            v-for="order in visibleOrders"
            :key="order.orderNo"
            class="card clickable order-row lookup-row"
            :class="{ 'is-selected': detail?.orderNo === order.orderNo }"
            role="button"
            tabindex="0"
            :aria-label="`${order.orderNo}，${stateLabel(order.state)}`"
            @click="open(order.orderNo)"
            @keydown.enter.prevent="open(order.orderNo)"
            @keydown.space.prevent="open(order.orderNo)"
          >
            <span class="lookup-row__route">{{ order.fromStation ?? '—' }} → {{ order.toStation ?? '—' }}</span>
            <span class="lookup-row__meta">
              {{ order.orderNo }} · {{ formatTime(order.createTime) }}
              <template v-if="order.priceConfirmed"> · 运费 {{ formatYuan(order.price) }}</template>
              <template v-else-if="order.quotedPrice != null"> · 预估 {{ formatYuan(order.quotedPrice) }}</template>
            </span>
            <StatusBadge :state="order.state" />
          </article>
        </div>
      </div>

      <aside class="pane-detail">
        <div v-if="detailLoading && !detail" class="pane-empty">
          <EmptyState title="正在读取订单" hint="稍等片刻，详情、地图和路线会显示在这里。" />
        </div>

        <div v-else-if="!detail" class="pane-empty">
          <EmptyState title="从左侧选择一单" hint="详情里可以看到固化路线、预估价和最终运费。" />
        </div>

        <template v-else>
          <div class="kv">
            <div>
              <span>单号</span>
              <b>{{ detail.orderNo }}</b>
            </div>
            <div>
              <span>状态</span>
              <b><StatusBadge :state="detail.state" /></b>
            </div>
            <div>
              <span>始发</span>
              <b>{{ detail.fromStation?.name ?? '—' }}</b>
            </div>
            <div>
              <span>目的</span>
              <b>{{ detail.toStation?.name ?? '—' }}</b>
            </div>
            <div>
              <span>当前所在</span>
              <b>{{ detail.currentStation?.name ?? '—' }}</b>
            </div>
            <div v-if="detail.estimatedDays">
              <span>预计时效</span>
              <b>{{ detail.estimatedDays }} 天<template v-if="detail.estimatedDeliveryAt"> · {{ formatTime(detail.estimatedDeliveryAt) }}</template></b>
            </div>
            <div>
              <span>货物</span>
              <b>{{ detail.goodsDesc ?? '—' }} · {{ detail.weight ?? '—' }} kg<template v-if="detail.volumeCm3 != null"> · {{ detail.volumeCm3 }} cm³</template></b>
            </div>
            <div>
              <span>预估价</span>
              <b>{{ formatYuan(detail.quotedPrice) }}</b>
            </div>
            <div>
              <span>最终运费</span>
              <b>{{ detail.priceConfirmed ? formatYuan(detail.price) : '尚未核价' }}</b>
            </div>
            <div>
              <span>收件人</span>
              <b>{{ detail.receiverName }} {{ detail.receiverPhone }}</b>
            </div>
            <div>
              <span>下单时间</span>
              <b>{{ formatTime(detail.events?.createdAt) }}</b>
            </div>
          </div>

          <div v-if="detail.state === 'WAITING'" class="compose-actions">
            <RouterLink class="approve-jump" :to="{ name: 'pending', query: { order: detail.orderNo } }">去审批</RouterLink>
          </div>

          <p v-if="detail.rejectReason" class="hint">拒绝原因：{{ detail.rejectReason }}</p>
          <p v-if="detail.returnOrderNo" class="hint">
            退回单号：
            <button type="button" class="ghost tiny" @click="open(detail.returnOrderNo)">{{ detail.returnOrderNo }}</button>
          </p>
          <p v-if="detail.originalOrderNo" class="hint">
            这是退回单，原单号
            <button type="button" class="ghost tiny" @click="open(detail.originalOrderNo)">{{ detail.originalOrderNo }}</button>
          </p>
          <p v-if="detailLoading" class="hint">正在切换订单…</p>

          <div class="detail-block">
            <h2>轨迹地图</h2>
            <TrackMap
              :nodes="detail.trajectory"
              :position="detail.currentPosition"
              :from-station="detail.fromStation"
              :to-station="detail.toStation"
            />
          </div>

          <div class="detail-block">
            <h2>固化路线</h2>
            <p v-if="detail.trajectory.length === 0" class="hint">路线尚未生成。</p>
            <Trajectory v-else :nodes="detail.trajectory" />
          </div>
        </template>
      </aside>
    </div>
  </section>
</template>
