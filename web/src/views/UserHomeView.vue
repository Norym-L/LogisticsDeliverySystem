<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { http } from '@/api/client'
import { formatTime, formatYuan, remainingLabel, type CreatedOrder, type OrderBrief, type PriceQuote, type StationView } from '@/api/types'
import EmptyState from '@/components/EmptyState.vue'
import StatusBadge from '@/components/StatusBadge.vue'

const route = useRoute()
const router = useRouter()
const stations = ref<StationView[]>([])
const stationsReady = ref(false)
const mode = ref<'ship' | 'lookup'>('ship')

watch(
  () => route.query.mode,
  (value) => {
    mode.value = value === 'lookup' ? 'lookup' : 'ship'
  },
  { immediate: true }
)

const senderName = ref('')
const senderPhone = ref('')
const receiverName = ref('')
const receiverPhone = ref('')
const fromStationId = ref<number | ''>('')
const toStationId = ref<number | ''>('')
const goodsDesc = ref('')
const weight = ref<number | ''>('')
const volumeCm3 = ref<number | ''>('')
const canPlace = computed(
  () =>
    senderName.value.trim() !== '' &&
    senderPhone.value.trim() !== '' &&
    receiverName.value.trim() !== '' &&
    receiverPhone.value.trim() !== '' &&
    fromStationId.value !== '' &&
    toStationId.value !== ''
)

const quote = ref<PriceQuote | null>(null)
const quoteError = ref('')
let quoteSeq = 0

watch([fromStationId, toStationId, weight, volumeCm3], async () => {
  const seq = ++quoteSeq
  quote.value = null
  quoteError.value = ''
  const mass = Number(weight.value)
  const volume = Number(volumeCm3.value)
  if (!fromStationId.value || !toStationId.value || !(mass > 0) || !(volume > 0)) return
  try {
    const result = await http.post<PriceQuote>('/pricing/quote', {
      weightKg: mass,
      volumeCm3: volume,
      fromStationId: fromStationId.value,
      toStationId: toStationId.value
    })
    if (seq === quoteSeq) quote.value = result
  } catch (e) {
    if (seq === quoteSeq) quoteError.value = e instanceof Error ? e.message : '试算失败'
  }
})

const phone = ref('')
const orderNoQuery = ref('')
const found = ref<OrderBrief[] | null>(null)
const message = ref('')
const error = ref('')
const busy = ref(false)

function stationIdFromQuery(value: unknown): number | null {
  const raw = Array.isArray(value) ? value[0] : value
  if (typeof raw !== 'string' || !/^\d+$/.test(raw)) return null
  const id = Number(raw)
  return stations.value.some((station) => station.id === id) ? id : null
}

function applyStationQuery() {
  const fromId = stationIdFromQuery(route.query.fromStation)
  const toId = stationIdFromQuery(route.query.toStation)
  if (fromId != null) fromStationId.value = fromId
  if (toId != null) toStationId.value = toId
}

async function ensureStations() {
  if (stationsReady.value) return
  stations.value = await http.get<StationView[]>('/station/list')
  stationsReady.value = true
  if (stations.value.length >= 2) {
    fromStationId.value = stations.value[0].id
    toStationId.value = stations.value[stations.value.length - 1].id
  }
  applyStationQuery()
}

watch(
  () => [route.query.fromStation, route.query.toStation],
  () => {
    if (!stationsReady.value) return
    applyStationQuery()
  }
)

ensureStations().catch((e) => {
  error.value = e instanceof Error ? e.message : '驿站加载失败'
})

async function place() {
  if (busy.value) return
  error.value = ''
  message.value = ''
  busy.value = true
  try {
    const created = await http.post<CreatedOrder>('/user/orders', {
      senderName: senderName.value.trim(),
      senderPhone: senderPhone.value.trim(),
      receiverName: receiverName.value.trim(),
      receiverPhone: receiverPhone.value.trim(),
      fromStationId: fromStationId.value,
      toStationId: toStationId.value,
      goodsDesc: goodsDesc.value.trim(),
      weight: weight.value === '' ? null : Number(weight.value),
      volumeCm3: volumeCm3.value === '' ? null : Number(volumeCm3.value)
    })
    message.value = `已下单 ${created.orderNo}`
    await router.push({ name: 'user-order', params: { orderNo: created.orderNo } })
  } catch (e) {
    error.value = e instanceof Error ? e.message : '下单失败'
  } finally {
    busy.value = false
  }
}

async function lookup() {
  if (busy.value) return
  error.value = ''
  message.value = ''
  busy.value = true
  try {
    found.value = await http.get<OrderBrief[]>(`/user/orders?phone=${encodeURIComponent(phone.value.trim())}`)
    mode.value = 'lookup'
  } catch (e) {
    found.value = null
    error.value = e instanceof Error ? e.message : '查询失败'
  } finally {
    busy.value = false
  }
}

async function lookupByNo() {
  const no = orderNoQuery.value.trim()
  if (!no || busy.value) return
  error.value = ''
  message.value = ''
  busy.value = true
  try {
    await http.get(`/user/orders/${encodeURIComponent(no)}`)
    await router.push({ name: 'user-order', params: { orderNo: no } })
  } catch (e) {
    error.value = e instanceof Error ? e.message : '没有找到该运单'
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <section class="sf-page">
    <p v-if="error" class="sf-alert" role="alert">{{ error }}</p>

    <form v-if="mode === 'ship'" class="sf-ship" @submit.prevent="place">
      <div class="sf-parties">
        <div class="sf-party">
          <div class="sf-party-head">
            <span class="sf-dot send">寄</span>
          </div>
          <div class="sf-field">
            <label for="sender-name"><i>*</i>姓名</label>
            <input id="sender-name" v-model="senderName" required maxlength="32" placeholder="请填写寄件人姓名" />
          </div>
          <div class="sf-field">
            <label for="sender-phone"><i>*</i>联系电话</label>
            <input id="sender-phone" v-model="senderPhone" required maxlength="11" placeholder="请填写手机号码" />
          </div>
          <div class="sf-field">
            <label for="from-station"><i>*</i>始发站</label>
            <select id="from-station" v-model="fromStationId" required>
              <option disabled value="">请选择始发站</option>
              <option v-for="station in stations" :key="station.id" :value="station.id">{{ station.name }}</option>
            </select>
          </div>
        </div>

        <div class="sf-party">
          <div class="sf-party-head">
            <span class="sf-dot recv">收</span>
          </div>
          <div class="sf-field">
            <label for="receiver-name"><i>*</i>姓名</label>
            <input id="receiver-name" v-model="receiverName" required maxlength="32" placeholder="请填写收件人姓名" />
          </div>
          <div class="sf-field">
            <label for="receiver-phone"><i>*</i>联系电话</label>
            <input id="receiver-phone" v-model="receiverPhone" required maxlength="11" placeholder="请填写手机号码" />
          </div>
          <div class="sf-field">
            <label for="to-station"><i>*</i>目的站</label>
            <select id="to-station" v-model="toStationId" required>
              <option disabled value="">请选择目的站</option>
              <option v-for="station in stations" :key="station.id" :value="station.id">{{ station.name }}</option>
            </select>
          </div>
        </div>
      </div>

      <div class="sf-card">
        <h2>物品信息</h2>
        <div class="sf-goods">
          <div class="sf-field">
            <label for="goods">货物描述</label>
            <input id="goods" v-model="goodsDesc" maxlength="255" placeholder="例如教材" />
          </div>
          <div class="sf-field">
            <label for="weight">质量 kg</label>
            <input id="weight" v-model="weight" type="number" min="0" step="0.01" placeholder="用于运费试算" />
          </div>
          <div class="sf-field">
            <label for="volume">体积 cm³</label>
            <input id="volume" v-model="volumeCm3" type="number" min="0" step="1" placeholder="例如 12000" />
          </div>
        </div>
        <p v-if="quoteError" class="sf-alert" role="alert">{{ quoteError }}</p>
        <p v-else-if="quote" class="sf-note">
          里程 {{ quote.distanceKm }} km · 计费重量 {{ quote.chargeableWeightKg }} kg
          <template v-if="quote.estimatedDays"> · 预计 {{ quote.estimatedDays }} 天</template>
          。最终运费在始发站收件核价后锁定。
        </p>
        <p v-else class="sf-note">填写起止站、质量和体积后，按现有计价规则试算。</p>
      </div>

      <div class="sf-bar">
        <div class="sf-price">
          预估总价：
          <b>{{ quote ? `¥${quote.freight}` : '¥ --' }}</b>
          <span>实际费用以始发站核价为准</span>
        </div>
        <button type="submit" :disabled="busy || !canPlace">{{ busy ? '提交中…' : '下单' }}</button>
      </div>
    </form>

    <div v-else class="sf-card sf-lookup">
      <h2>运单查询</h2>
      <form class="sf-query" @submit.prevent="lookupByNo">
        <label for="lookup-order-no">运单号</label>
        <input id="lookup-order-no" v-model="orderNoQuery" placeholder="请输入运单号" maxlength="32" />
        <button type="submit" :disabled="busy">查询</button>
      </form>
      <form class="sf-query" @submit.prevent="lookup">
        <label for="lookup-phone">手机号</label>
        <input id="lookup-phone" v-model="phone" placeholder="寄件人或收件人手机号" maxlength="11" />
        <button class="ghost" type="submit" :disabled="busy">查询</button>
      </form>

      <EmptyState v-if="found && found.length === 0" title="没有相关订单" hint="手机号需要和寄件人或收件人完全一致。" />
      <p v-else-if="!found" class="sf-note">按运单号进入详情，或按手机号列出相关订单。</p>

      <div v-else class="sf-results">
        <RouterLink
          v-for="order in found"
          :key="order.orderNo"
          class="sf-result"
          :to="{ name: 'user-order', params: { orderNo: order.orderNo } }"
        >
          <div>
            <b>{{ order.orderNo }}</b>
            <span>{{ order.fromStation ?? '—' }} → {{ order.toStation ?? '—' }}</span>
            <small>
              {{ formatTime(order.createTime) }}
              <template v-if="order.state === 'WAITING'"> · 剩余 {{ remainingLabel(order.approveDeadline) }}</template>
              <template v-if="order.priceConfirmed && order.price != null"> · 运费 {{ formatYuan(order.price) }}</template>
              <template v-else-if="order.quotedPrice != null"> · 预估 {{ formatYuan(order.quotedPrice) }}</template>
            </small>
          </div>
          <StatusBadge :state="order.state" />
        </RouterLink>
      </div>
    </div>
  </section>
</template>
