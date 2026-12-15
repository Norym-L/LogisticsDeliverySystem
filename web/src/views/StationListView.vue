<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { http } from '@/api/client'
import type { RouteNode, StationView, TrackPosition } from '@/api/types'
import EmptyState from '@/components/EmptyState.vue'
import TrackMap from '@/components/TrackMap.vue'

const stations = ref<StationView[]>([])
const keyword = ref('')
const selected = ref<StationView | null>(null)
const loading = ref(false)
const error = ref('')

const filtered = computed(() => {
  const key = keyword.value.trim()
  if (!key) return stations.value
  return stations.value.filter((station) =>
    station.name.includes(key)
    || station.code.includes(key)
    || (station.address ?? '').includes(key))
})

const mapNodes = computed<RouteNode[]>(() =>
  stations.value
    .filter((station) => station.latitude != null && station.longitude != null)
    .map((station, index) => ({
      seq: index + 1,
      stationId: station.id,
      stationName: station.name,
      status: 'PENDING',
      departTime: null,
      arriveTime: null,
      tripNo: null,
      latitude: station.latitude,
      longitude: station.longitude
    }))
)

const selectedPosition = computed<TrackPosition | null>(() => {
  if (!selected.value) return null
  const node = mapNodes.value.find((item) => item.stationId === selected.value?.id)
  if (!node) return null
  return {
    mode: 'AT_STATION',
    label: selected.value.name,
    seq: node.seq,
    stationId: selected.value.id,
    stationName: selected.value.name,
    latitude: node.latitude,
    longitude: node.longitude
  }
})

watch(filtered, (list) => {
  if (selected.value && list.some((station) => station.id === selected.value?.id)) return
  selected.value = list[0] ?? null
})

async function load() {
  loading.value = true
  error.value = ''
  try {
    stations.value = await http.get<StationView[]>('/station/list')
    selected.value = stations.value[0] ?? null
  } catch (e) {
    error.value = e instanceof Error ? e.message : '网点加载失败'
  } finally {
    loading.value = false
  }
}

onMounted(load)
</script>

<template>
  <section class="sf-page">
    <header class="page-head">
      <div>
        <h1>网点查询</h1>
        <p>通驿各转运中心的名称与地址。下单时可选择始发站和目的站。</p>
      </div>
      <div class="head-actions">
        <button class="ghost small" type="button" :disabled="loading" @click="load">
          {{ loading ? '刷新中…' : '刷新' }}
        </button>
      </div>
    </header>

    <p v-if="error" class="sf-alert" role="alert">{{ error }}</p>

    <div class="workspace">
      <div class="pane-list station-pane">
        <form class="filters" @submit.prevent>
          <label class="hint" for="station-key">搜索</label>
          <input id="station-key" v-model="keyword" placeholder="站名、编号或地址" />
        </form>

        <div v-if="loading && stations.length === 0" class="pane-empty">
          <p class="hint" style="margin: 0">正在读取网点…</p>
        </div>

        <div v-else-if="filtered.length === 0" class="pane-empty">
          <EmptyState title="没有匹配的网点" hint="换一个关键词试试，或清空搜索查看全部。" />
        </div>

        <div v-else class="list station-list">
          <article
            v-for="station in filtered"
            :key="station.id"
            class="card clickable order-row station-row"
            :class="{ 'is-selected': selected?.id === station.id }"
            role="button"
            tabindex="0"
            @click="selected = station"
            @keydown.enter.prevent="selected = station"
            @keydown.space.prevent="selected = station"
          >
            <span class="station-row__name">{{ station.name }}</span>
            <span class="station-row__code">{{ station.code }}</span>
            <span class="station-row__addr">{{ station.address ?? '地址未维护' }}</span>
          </article>
        </div>
      </div>

      <aside class="pane-detail">
        <TrackMap
          :nodes="mapNodes"
          :position="selectedPosition"
          :connect-route="false"
        />

        <div v-if="!selected" class="pane-empty">
          <EmptyState title="从左侧选择网点" hint="选中网点后可查看地址，并从此站寄件或寄到此站。" />
        </div>

        <template v-else>
          <div>
            <h2>{{ selected.name }}</h2>
            <p class="sf-note">{{ selected.code }}</p>
          </div>

          <div class="kv">
            <div>
              <span>网点名称</span>
              <b>{{ selected.name }}</b>
            </div>
            <div>
              <span>网点编号</span>
              <b>{{ selected.code }}</b>
            </div>
            <div>
              <span>地址</span>
              <b>{{ selected.address ?? '地址未维护' }}</b>
            </div>
          </div>

          <p class="sf-note">下单时在寄件页选择该站作为始发站或目的站即可，无需填写门到门地址。</p>
          <div class="sf-bar">
            <RouterLink :to="{ path: '/user', query: { fromStation: String(selected.id) } }">从此站寄件</RouterLink>
            <RouterLink :to="{ path: '/user', query: { toStation: String(selected.id) } }">寄到此站</RouterLink>
          </div>
        </template>
      </aside>
    </div>
  </section>
</template>
