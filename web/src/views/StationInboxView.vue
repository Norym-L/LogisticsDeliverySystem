<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, reactive, ref, watch } from 'vue'
import { http } from '@/api/client'
import { formatTime, formatYuan, type PostmanInfo, type PriceQuote, type StationInboxItem } from '@/api/types'
import EmptyState from '@/components/EmptyState.vue'
import StatusBadge from '@/components/StatusBadge.vue'

type Bucket = StationInboxItem['bucket']

const items = ref<StationInboxItem[]>([])
const postmen = ref<PostmanInfo[]>([])
const loading = ref(false)
const busyNo = ref('')
const error = ref('')
const message = ref('')
const trips = reactive<Record<string, string>>({})
const couriers = reactive<Record<string, number | ''>>({})
const measures = reactive<Record<string, { volume: number | ''; weight: number | '' }>>({})
const selectedKey = ref('')
const tab = ref<Bucket>('RECEIVE')
const quote = ref<PriceQuote | null>(null)
const quoteError = ref('')
const quoting = ref(false)
let tabChosen = false
let quoteSeq = 0
let quoteTimer = 0

const receipts = computed(() => items.value.filter((item) => item.bucket === 'RECEIVE'))
const departures = computed(() => items.value.filter((item) => item.bucket === 'DEPART'))
const arrivals = computed(() => items.value.filter((item) => item.bucket === 'ARRIVE'))
const dispatches = computed(() => items.value.filter((item) => item.bucket === 'DISPATCH'))
const activeItems = computed(() => items.value.filter((item) => item.bucket === tab.value))

const selected = computed(() => activeItems.value.find((item) => keyOf(item) === selectedKey.value) ?? null)

const emptyCopy = computed(() => {
  if (tab.value === 'RECEIVE') return { title: '没有待收件', hint: '路径管理员批准后，始发站会先看到待收件的订单。' }
  if (tab.value === 'DEPART') return { title: '没有待发运', hint: '确认收件并锁定运费后，订单会出现在待发运。' }
  if (tab.value === 'ARRIVE') return { title: '没有待到货', hint: '上一站发运后，下一站在这里确认到货。' }
  return { title: '没有待派单', hint: '货物到达目的站后，在这里派给本站快递员。' }
})

function keyOf(item: StationInboxItem) {
  return `${item.bucket}-${item.orderNo}`
}

function bucketLabel(bucket: Bucket) {
  if (bucket === 'RECEIVE') return '待收件'
  if (bucket === 'DEPART') return '待发运'
  if (bucket === 'ARRIVE') return '待到货'
  return '待派单'
}

function defaultTab(): Bucket {
  if (receipts.value.length) return 'RECEIVE'
  if (departures.value.length) return 'DEPART'
  if (arrivals.value.length) return 'ARRIVE'
  if (dispatches.value.length) return 'DISPATCH'
  return 'RECEIVE'
}

function measureOf(item: StationInboxItem) {
  if (!measures[item.orderNo]) {
    measures[item.orderNo] = {
      volume: item.volumeCm3 ?? '',
      weight: item.weight ?? ''
    }
  }
  return measures[item.orderNo]
}

function open(item: StationInboxItem) {
  selectedKey.value = keyOf(item)
}

function chooseTab(next: Bucket) {
  tabChosen = true
  tab.value = next
  const list = items.value.filter((item) => item.bucket === next)
  if (list.some((item) => keyOf(item) === selectedKey.value)) return
  selectedKey.value = list[0] ? keyOf(list[0]) : ''
}

function bindSelection() {
  if (!tabChosen) tab.value = defaultTab()
  const list = items.value.filter((item) => item.bucket === tab.value)
  if (list.some((item) => keyOf(item) === selectedKey.value)) return
  selectedKey.value = list[0] ? keyOf(list[0]) : ''
}

function scheduleQuote() {
  window.clearTimeout(quoteTimer)
  quoteSeq += 1
  const item = selected.value
  quote.value = null
  quoteError.value = ''
  quoting.value = false
  if (!item || item.bucket !== 'RECEIVE') return
  const measure = measures[item.orderNo]
  const volume = Number(measure?.volume)
  const weight = Number(measure?.weight)
  if (!(volume > 0) || !(weight > 0)) return
  const orderNo = item.orderNo
  const seq = quoteSeq
  quoteTimer = window.setTimeout(() => {
    void requestQuote(orderNo, volume, weight, seq)
  }, 250)
}

async function requestQuote(orderNo: string, volume: number, weight: number, seq: number) {
  if (seq !== quoteSeq) return
  quoting.value = true
  quoteError.value = ''
  try {
    const result = await http.post<PriceQuote>('/pricing/quote', {
      orderNo,
      weightKg: weight,
      volumeCm3: volume
    })
    if (seq !== quoteSeq) return
    quote.value = result
  } catch (e) {
    if (seq !== quoteSeq) return
    quote.value = null
    quoteError.value = e instanceof Error ? e.message : '试算失败'
  } finally {
    if (seq === quoteSeq) quoting.value = false
  }
}

watch(
  () => {
    const item = selected.value
    if (!item || item.bucket !== 'RECEIVE') return ''
    const measure = measures[item.orderNo]
    return `${item.orderNo}:${measure?.volume ?? ''}:${measure?.weight ?? ''}`
  },
  () => scheduleQuote()
)

async function load() {
  loading.value = true
  error.value = ''
  try {
    const [inbox, people] = await Promise.all([
      http.get<StationInboxItem[]>('/admin/orders/inbox'),
      http.get<PostmanInfo[]>('/admin/postmen')
    ])
    items.value = inbox
    postmen.value = people.filter((person) => person.status === 1)
    for (const item of inbox) {
      if (item.bucket === 'DEPART') {
        // 下一段车次和刚到货的上一段不是同一班。到货时看到的车次号不能留在发运输入框里。
        trips[item.orderNo] = item.tripNo ?? ''
      }
      if (item.bucket === 'RECEIVE') measureOf(item)
    }
    bindSelection()
  } catch (e) {
    error.value = e instanceof Error ? e.message : '加载失败'
  } finally {
    loading.value = false
  }
}

async function run(orderNo: string, action: () => Promise<unknown>, ok: string) {
  if (busyNo.value) return
  busyNo.value = orderNo
  error.value = ''
  message.value = ''
  try {
    const result = await action()
    message.value = typeof result === 'string' ? result : ok
    await load()
  } catch (e) {
    error.value = e instanceof Error ? e.message : '操作失败'
  } finally {
    busyNo.value = ''
  }
}

function registerTrip(item: StationInboxItem) {
  return run(item.orderNo, () => http.post(`/admin/orders/${item.orderNo}/trip`, {
    tripNo: (trips[item.orderNo] ?? '').trim()
  }), `${item.orderNo} 已登记车次`)
}

function receive(item: StationInboxItem) {
  const measure = measureOf(item)
  const volume = Number(measure.volume)
  const weight = Number(measure.weight)
  if (!(volume > 0) || !(weight > 0)) {
    error.value = '确认收件前请录入体积和质量'
    return
  }
  if (!window.confirm('确认收件并锁定运费？')) return
  return run(item.orderNo, async () => {
    const locked = await http.post<PriceQuote>(`/admin/orders/${item.orderNo}/receive`, {
      volumeCm3: volume,
      weightKg: weight
    })
    return `${item.orderNo} 已确认收件，运费已锁定为 ${formatYuan(locked.freight)}`
  }, `${item.orderNo} 已确认收件并完成核价`)
}

function depart(item: StationInboxItem) {
  if (!window.confirm('确认发运？')) return
  return run(item.orderNo, () => http.post(`/admin/orders/${item.orderNo}/depart`), `${item.orderNo} 已发运`)
}

function arrive(item: StationInboxItem) {
  return run(item.orderNo, () => http.post(`/admin/orders/${item.orderNo}/arrive`), `${item.orderNo} 已确认到货`)
}

function dispatch(item: StationInboxItem) {
  return run(item.orderNo, () => http.post(`/admin/orders/${item.orderNo}/courier`, {
    postmanId: couriers[item.orderNo]
  }), `${item.orderNo} 已派给快递员`)
}

onMounted(load)
onBeforeUnmount(() => {
  quoteSeq += 1
  window.clearTimeout(quoteTimer)
})
</script>

<template>
  <section class="sf-page">
    <header class="page-head">
      <div>
        <h1>本站待办</h1>
        <p>本站要处理的单：确认收件并核价、登记车次后发运，下一站确认到货，目的站派给快递员。</p>
      </div>
      <div class="head-actions">
        <button class="ghost small" type="button" :disabled="loading" @click="load">
          {{ loading ? '刷新中…' : '刷新' }}
        </button>
      </div>
    </header>

    <p v-if="error" class="error" role="alert">{{ error }}</p>
    <p v-if="message" class="hint">{{ message }}</p>

    <div class="workspace">
      <div class="pane-list">
        <div class="tabs" role="tablist">
          <button type="button" :class="{ 'is-on': tab === 'RECEIVE' }" @click="chooseTab('RECEIVE')">
            待收件（{{ receipts.length }}）
          </button>
          <button type="button" :class="{ 'is-on': tab === 'DEPART' }" @click="chooseTab('DEPART')">
            待发运（{{ departures.length }}）
          </button>
          <button type="button" :class="{ 'is-on': tab === 'ARRIVE' }" @click="chooseTab('ARRIVE')">
            待到货（{{ arrivals.length }}）
          </button>
          <button type="button" :class="{ 'is-on': tab === 'DISPATCH' }" @click="chooseTab('DISPATCH')">
            待派单（{{ dispatches.length }}）
          </button>
        </div>

        <div v-if="loading && activeItems.length === 0" class="pane-empty">
          <p class="hint" style="margin: 0">正在读取本站待办…</p>
        </div>

        <div v-else-if="activeItems.length === 0" class="pane-empty">
          <EmptyState :title="emptyCopy.title" :hint="emptyCopy.hint" />
        </div>

        <div v-else class="list">
          <article
            v-for="item in activeItems"
            :key="keyOf(item)"
            class="card clickable order-row"
            :class="{ 'is-selected': selectedKey === keyOf(item) }"
            role="button"
            tabindex="0"
            @click="open(item)"
            @keydown.enter.prevent="open(item)"
            @keydown.space.prevent="open(item)"
          >
            <div style="min-width: 0">
              <span class="bucket-tag">{{ bucketLabel(item.bucket) }}</span>
              <div class="route-line" style="margin-top: 8px">
                <span>{{ item.fromStation }}</span>
                <span class="arrow">→</span>
                <span>{{ item.nextStation ?? item.toStation }}</span>
              </div>
              <div class="meta">
                <b>{{ item.orderNo }}</b>
                <span>收件人 {{ item.receiverName }}</span>
              </div>
            </div>
            <StatusBadge :state="item.state" />
          </article>
        </div>
      </div>

      <aside class="pane-detail">
        <div v-if="!selected" class="pane-empty">
          <EmptyState title="从左侧选择一单" hint="确认收件、登记车次、发运、确认到货或派给本站快递员，都在右侧完成。" />
        </div>

        <template v-else>
          <div>
            <span class="bucket-tag">{{ bucketLabel(selected.bucket) }}</span>
            <h2 style="margin-top: 12px">{{ selected.fromStation }} → {{ selected.nextStation ?? selected.toStation }}</h2>
            <p class="hint">{{ selected.orderNo }} · {{ selected.goodsDesc ?? '货物未填写' }}</p>
          </div>

          <div class="kv">
            <div>
              <span>状态</span>
              <b><StatusBadge :state="selected.state" /></b>
            </div>
            <div>
              <span>收件人</span>
              <b>{{ selected.receiverName }} {{ selected.receiverPhone }}</b>
            </div>
            <div>
              <span>下单时间</span>
              <b>{{ formatTime(selected.createTime) }}</b>
            </div>
            <div>
              <span>车次</span>
              <b>{{ selected.tripNo ?? '尚未登记' }}</b>
            </div>
            <div v-if="selected.volumeCm3 != null || selected.weight != null">
              <span>申报货物</span>
              <b>{{ selected.weight ?? '—' }} kg · {{ selected.volumeCm3 ?? '—' }} cm³</b>
            </div>
            <div v-if="selected.remark">
              <span>派送备注</span>
              <b>{{ selected.remark }}</b>
            </div>
          </div>

          <div v-if="selected.bucket === 'RECEIVE'" class="detail-block">
            <h2>确认收件并核价</h2>
            <p class="hint">货到始发站后先确认收件；核价使用实测体积和质量，按已固化路线计算，之后目的站不再改价。</p>
            <div class="field">
              <label :for="`recv-vol-${selected.orderNo}`">实测体积（立方厘米）</label>
              <input
                :id="`recv-vol-${selected.orderNo}`"
                v-model="measureOf(selected).volume"
                type="number"
                min="0"
                step="1"
              />
            </div>
            <div class="field">
              <label :for="`recv-wt-${selected.orderNo}`">实测质量（kg）</label>
              <input
                :id="`recv-wt-${selected.orderNo}`"
                v-model="measureOf(selected).weight"
                type="number"
                min="0"
                step="0.01"
              />
            </div>
            <p class="hint">试算，确认收件后锁定</p>
            <p v-if="quoting" class="hint">正在试算运费…</p>
            <p v-if="quoteError" class="error" role="alert">{{ quoteError }}</p>
            <div v-if="quote" class="kv">
              <div>
                <span>运费</span>
                <b>{{ formatYuan(quote.freight) }}</b>
              </div>
              <div>
                <span>计费重量</span>
                <b>{{ quote.chargeableWeightKg }} kg</b>
              </div>
              <div>
                <span>里程</span>
                <b>{{ quote.distanceKm }} km</b>
              </div>
              <div>
                <span>预计时效</span>
                <b>{{ quote.estimatedDays != null ? `${quote.estimatedDays} 天` : '—' }}</b>
              </div>
            </div>
            <div class="compose-actions">
              <button class="small" type="button" :disabled="busyNo !== ''" @click="receive(selected)">
                确认收件并核价
              </button>
            </div>
          </div>

          <div v-else-if="selected.bucket === 'DEPART'" class="detail-block">
            <h2>发运</h2>
            <p v-if="!selected.priceConfirmed" class="hint">运费尚未确认，不能发运。</p>
            <div class="field">
              <label :for="`trip-${selected.orderNo}`">车次</label>
              <input :id="`trip-${selected.orderNo}`" v-model="trips[selected.orderNo]" maxlength="32" placeholder="例如 T001" />
            </div>
            <div class="compose-actions">
              <button class="small" type="button" :disabled="busyNo !== ''" @click="registerTrip(selected)">登记车次</button>
              <button class="small" type="button" :disabled="busyNo !== '' || !selected.tripNo || !selected.priceConfirmed" @click="depart(selected)">发运</button>
            </div>
            <p v-if="!selected.tripNo" class="hint">发运前需要先登记下一段车次。</p>
          </div>

          <div v-else-if="selected.bucket === 'ARRIVE'" class="detail-block">
            <h2>确认到货</h2>
            <p class="hint">车次 {{ selected.tripNo ?? '尚未登记' }}</p>
            <div class="compose-actions">
              <button class="small" type="button" :disabled="busyNo !== '' || !selected.tripNo" @click="arrive(selected)">确认到货</button>
            </div>
            <p v-if="!selected.tripNo" class="hint">出发站还没登记车次，暂时不能确认到货。</p>
          </div>

          <div v-else class="detail-block">
            <h2>派给快递员</h2>
            <div class="field">
              <label :for="`courier-${selected.orderNo}`">本站快递员</label>
              <select :id="`courier-${selected.orderNo}`" v-model="couriers[selected.orderNo]">
                <option value="">选择快递员</option>
                <option v-for="person in postmen" :key="person.id" :value="person.id">
                  {{ person.name }}（{{ person.username }}）
                </option>
              </select>
            </div>
            <div class="compose-actions">
              <button class="small" type="button" :disabled="busyNo !== '' || couriers[selected.orderNo] === '' || couriers[selected.orderNo] == null" @click="dispatch(selected)">
                派单
              </button>
            </div>
          </div>
        </template>
      </aside>
    </div>
  </section>
</template>
